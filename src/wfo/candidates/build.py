"""Build the real problem instance:  python -m wfo.candidates.build --config-dir configs

Inputs: grid.gpkg and admin.gpkg (Phase 2), CORINE and DEM (cached), the OSM
road graph, OSM facilities and OurAirports (downloaded once and cached).

Steps: candidate sets (helibases by the Maraş et al. rules thinned per block;
engine standby road nodes thinned by spacing; towers = DEM peaks near roads
ranked by visible demand weight; existing facilities forced in) -> T_h
(Euclidean), T_a (directed road network + off-road leg), V (GDAL viewshed) ->
data/processed/mugla_instance.npz (all demand cells x all candidates),
candidates.gpkg, results/summary/phase3_summary.json and the candidate map.
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from wfo.candidates import existing, roads, select, travel
from wfo.candidates.viewshed import Dem, Viewshed, cell_pixel_counts, local_maxima
from wfo.config import ProjectConfig, default_config_dir, load_all
from wfo.data import boundary, dem, landcover
from wfo.data.clc_legend import NODATA
from wfo.grid.build import GRID_LAYER, make_lattice, warp_dem
from wfo.grid.build_grid import Lattice, aggregate_by_centre, blocks
from wfo.model.instance import Instance, make_meta, save_instance
from wfo.units import M_PER_KM, MIN_PER_HOUR, PERCENT

log = logging.getLogger("wfo.candidates.build")

HELI, ENGINE, TOWER = "heli", "engine", "tower"
HELI_RULES_LAYER = "heli_rules"
CAND_COLUMNS = ["id", "existing", "source", "name", "source_ids", "x", "y"]
QUANTILES = (0.0, 0.5, 0.9, 1.0)
QUANTILE_NAMES = ("min", "median", "p90", "max")
OFFROAD_QUANTILES = (0.5, 0.9, 0.99, 1.0)
ALIGN_ATOL_M = 1e-6  # cell-centre match tolerance (floating point only)


# --------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------


def check_grid_alignment(grid: gpd.GeoDataFrame, lattice: Lattice) -> None:
    """grid.gpkg cell polygons must sit on the lattice rebuilt from the configs."""
    cx, cy = lattice.centres(grid["cell_id"].to_numpy())
    c = grid.geometry.centroid
    if not (np.allclose(c.x, cx, atol=ALIGN_ATOL_M) and np.allclose(c.y, cy, atol=ALIGN_ATOL_M)):
        raise RuntimeError("grid.gpkg does not match the lattice from the configs; rebuild the grid "
                           "(python -m wfo.grid.build) after changing region/risk settings")


def cell_terrain(d: Dem, lattice: Lattice) -> tuple[np.ndarray, np.ndarray]:
    """Per lattice cell: mean elevation (m) and mean slope (percent, Horn 3x3)."""
    elev, _, _ = aggregate_by_centre(d.values, d.x0, d.y0, d.res, lattice)
    s = dem.slope_horn_chunked(d.values, d.res)  # degrees, float32; in place -> percent (wfo.units.slope_percent)
    np.radians(s, out=s)
    np.tan(s, out=s)
    s *= PERCENT
    slope_pct, _, _ = aggregate_by_centre(s, d.x0, d.y0, d.res, lattice)
    return elev, slope_pct


def allowed_fraction(clc: landcover.ClassRaster, lattice: Lattice, excluded: tuple[int, ...]) -> np.ndarray:
    """Per lattice cell: share of pixels with data that are not in ``excluded``."""
    b = blocks(clc.codes, lattice)
    has = b != NODATA
    ok = has & ~np.isin(b, excluded)
    n = has.sum(axis=1)
    return np.where(n > 0, ok.sum(axis=1) / np.maximum(n, 1), 0.0)


def class_pixel_xy(clc: landcover.ClassRaster, classes: tuple[int, ...]) -> np.ndarray:
    r, c = np.nonzero(np.isin(clc.codes, classes))
    return np.column_stack([clc.x0 + (c + 0.5) * clc.res, clc.y0 - (r + 0.5) * clc.res])


def distance_to_points(xy: np.ndarray, ref_xy: np.ndarray) -> np.ndarray:
    if len(ref_xy) == 0:
        return np.full(len(xy), np.inf)
    from scipy.spatial import cKDTree

    d, _ = cKDTree(ref_xy).query(xy)
    return d


def distance_to_lines(xy: np.ndarray, lines) -> np.ndarray:
    """Distance (m) from each point to the nearest line geometry."""
    lines = np.asarray(lines)
    if len(xy) == 0:
        return np.zeros(0)
    if lines.size == 0:
        return np.full(len(xy), np.inf)
    tree = shapely.STRtree(lines)
    pts = shapely.points(np.asarray(xy, dtype=float))
    idx, dist = tree.query_nearest(pts, return_distance=True, all_matches=False)
    out = np.full(len(xy), np.inf)
    out[idx[0]] = dist
    return out


def candidate_table(existing_sites: pd.DataFrame, gen_xy: np.ndarray, gen_source: str,
                    gen_attrs: pd.DataFrame | None = None, ex_attrs: pd.DataFrame | None = None):
    """Existing sites first (ids 0..), then generated candidates; optional attribute
    columns for each part (missing ones become NaN)."""
    ex = pd.DataFrame({
        "existing": True,
        "source": existing_sites["source"].astype(str).to_numpy(),
        "name": existing_sites["name"].astype(str).to_numpy(),
        "source_ids": existing_sites["source_ids"].astype(str).to_numpy(),
        "x": existing_sites["x"].astype(float).to_numpy(),
        "y": existing_sites["y"].astype(float).to_numpy(),
    })
    gen = pd.DataFrame({"existing": False, "source": gen_source, "name": "", "source_ids": "",
                        "x": gen_xy[:, 0] if len(gen_xy) else [], "y": gen_xy[:, 1] if len(gen_xy) else []})
    if gen_attrs is not None:
        gen = pd.concat([gen.reset_index(drop=True), gen_attrs.reset_index(drop=True)], axis=1)
    if ex_attrs is not None:
        ex = pd.concat([ex.reset_index(drop=True), ex_attrs.reset_index(drop=True)], axis=1)
    out = pd.concat([ex, gen], ignore_index=True)
    out.insert(0, "id", np.arange(len(out), dtype=np.int64))
    out["existing"] = out["existing"].astype(bool)
    return out


def assemble_instance(demand: pd.DataFrame, heli: pd.DataFrame, engine: pd.DataFrame, tower: pd.DataFrame,
                      T_h: np.ndarray, T_a: np.ndarray, V: np.ndarray, meta: dict) -> Instance:
    """Instance rows = ``demand`` rows (cell_id order as given), columns = candidate tables."""
    return Instance(
        w=demand["w"].to_numpy(float),
        cell_xy=demand[["x", "y"]].to_numpy(float),
        T_h=T_h, T_a=T_a, V=V,
        heli_xy=heli[["x", "y"]].to_numpy(float).reshape(-1, 2),
        engine_xy=engine[["x", "y"]].to_numpy(float).reshape(-1, 2),
        tower_xy=tower[["x", "y"]].to_numpy(float).reshape(-1, 2),
        cell_id=demand["cell_id"].to_numpy(np.int64),
        heli_id=heli["id"].to_numpy(np.int64),
        engine_id=engine["id"].to_numpy(np.int64),
        tower_id=tower["id"].to_numpy(np.int64),
        heli_existing=heli["existing"].to_numpy(bool),
        engine_existing=engine["existing"].to_numpy(bool),
        tower_existing=tower["existing"].to_numpy(bool),
        meta=meta,
        **cell_attributes(demand),
    )


def cell_attributes(demand: pd.DataFrame) -> dict:
    """Per-cell f2 inputs (format v3) from grid.gpkg columns, when present: slope_mean (degrees) and
    veg_score. A demand cell without them is an error (f2 would be undefined there)."""
    if not {"slope_mean", "veg_score"} <= set(demand.columns):
        return {}
    out = {"cell_slope_deg": demand["slope_mean"].to_numpy(float), "cell_veg_score": demand["veg_score"].to_numpy(float)}
    for k, v in out.items():
        if not np.all(np.isfinite(v)):
            raise ValueError(f"{k}: {int((~np.isfinite(v)).sum())} demand cells without a value")
    return out


def tower_selection_comparison(V_ex: np.ndarray, V_pk: np.ndarray, w: np.ndarray, chosen: np.ndarray,
                               ranked: np.ndarray) -> dict:
    """Visible demand weight of the generated tower set under the chosen rule vs individual ranking."""
    any_ex = V_ex.any(axis=0) if len(V_ex) else np.zeros(V_pk.shape[1], dtype=bool)

    def stats(idx):
        gen = V_pk[idx].any(axis=0) if idx.size else np.zeros(V_pk.shape[1], dtype=bool)
        return {"weight_visible_generated": float(w[gen].sum()),
                "weight_visible_all_candidates": float(w[gen | any_ex].sum()),
                "cells_visible_generated": int(gen.sum()),
                "mean_cells_per_generated_tower": float(V_pk[idx].sum(axis=1).mean()) if idx.size else 0.0}

    return {"chosen": stats(np.asarray(chosen)), "top_score": stats(np.asarray(ranked)),
            "all_eligible_peaks": stats(np.arange(len(V_pk))),
            "n_common": int(np.intersect1d(chosen, ranked).size)}


def demand_table(grid: gpd.GeoDataFrame, lattice: Lattice) -> pd.DataFrame:
    d = grid.loc[grid["is_demand"], ["cell_id", "w", "slope_mean", "veg_score"]].sort_values("cell_id").reset_index(drop=True)
    x, y = lattice.centres(d["cell_id"].to_numpy())
    return d.assign(x=x, y=y)


def quantile_summary(a: np.ndarray) -> dict:
    a = np.asarray(a, dtype=float).ravel()
    if a.size == 0:
        return {}
    return {n: float(v) for n, v in zip(QUANTILE_NAMES, np.quantile(a, QUANTILES))}


def coverage_shares(t_min: np.ndarray, w: np.ndarray, thresholds: tuple[float, ...]) -> dict:
    """Share of cells and of weight whose time from the nearest candidate is <= each threshold."""
    if t_min.size == 0:
        return {}
    return {f"<= {t:g} min": {"cells": float((t_min <= t).mean()), "weight": float(w[t_min <= t].sum())}
            for t in thresholds}


# --------------------------------------------------------------------------
# Candidate sets
# --------------------------------------------------------------------------


@dataclass
class HelibaseResult:
    cells: pd.DataFrame  # every grid cell with attributes and rule columns
    selected: np.ndarray  # row indices into cells
    counts: pd.DataFrame


def helibase_candidates(grid, lattice, clc, elev, slope_pct, edges, cfg: ProjectConfig) -> HelibaseResult:
    hc = cfg.resources.candidates.helibase
    ids = grid["cell_id"].to_numpy()
    x, y = lattice.centres(ids)
    xy = np.column_stack([x, y])
    truck = edges[edges["road_class"].isin(hc.road_classes)]
    cells = pd.DataFrame({
        "cell_id": ids, "x": x, "y": y,
        "settlement_dist_m": distance_to_points(xy, class_pixel_xy(clc, hc.settlement_classes)),
        "road_dist_m": distance_to_lines(xy, truck.geometry.to_numpy()),
        "elevation_m": elev[ids],
        "slope_pct": slope_pct[ids],
        "allowed_frac": allowed_fraction(clc, lattice, hc.excluded_classes)[ids],
    })
    rules = select.helibase_rules(cells, hc)
    cells = pd.concat([cells, rules.add_prefix("ok_")], axis=1)
    cells["eligible"] = rules.all(axis=1).to_numpy()
    elig = np.flatnonzero(cells["eligible"].to_numpy())
    pick = select.thin_by_block(x[elig], y[elig], hc.block_m)
    return HelibaseResult(cells, elig[pick], select.rule_counts(rules))


def engine_candidates(graph: roads.RoutingGraph, edges: pd.DataFrame, province_m, cfg: ProjectConfig):
    """Graph-node indices of the engine candidates and the eligible-node count."""
    ec = cfg.resources.candidates.engine
    drivable = edges[edges["road_class"].isin(ec.road_classes)]
    ok_ids = np.union1d(drivable["u"].to_numpy(np.int64), drivable["v"].to_numpy(np.int64))
    is_ok = np.isin(graph.node_id, ok_ids) & shapely.contains_xy(province_m, graph.xy[:, 0], graph.xy[:, 1])
    elig = np.flatnonzero(is_ok)
    pick = select.thin_by_spacing(graph.xy[elig, 0], graph.xy[elig, 1], ec.spacing_m)
    return elig[pick], int(elig.size)


def tower_peaks(d: Dem, edges: pd.DataFrame, province_m, cfg: ProjectConfig) -> tuple[pd.DataFrame, dict]:
    tc = cfg.resources.candidates.tower
    window = max(3, int(round(tc.peak_window_m / d.res)))
    window += 1 - window % 2  # odd, centred on the pixel
    r, c = local_maxima(d.values, window)
    x, y = d.centre_of(r, c)
    inside = shapely.contains_xy(province_m, x, y)
    road_d = np.full(x.size, np.inf)
    road_d[inside] = distance_to_lines(np.column_stack([x[inside], y[inside]]), edges.geometry.to_numpy())
    keep = inside & (road_d <= tc.max_road_distance_m)
    peaks = pd.DataFrame({"x": x[keep], "y": y[keep], "elevation_m": d.values[r[keep], c[keep]].astype(float),
                          "road_dist_m": road_d[keep]})
    info = {"window_px": window, "local_maxima": int(r.size), "in_province": int(inside.sum()),
            "near_road": int(keep.sum())}
    return peaks, info


def visibility(vs: Viewshed, xy: np.ndarray, lattice: Lattice, total: np.ndarray, cell_ids: np.ndarray,
               min_frac: float) -> tuple[np.ndarray, np.ndarray]:
    """(V bool (n_points, n_cells), visible share (float32)) for demand cells ``cell_ids``."""
    V = np.zeros((len(xy), cell_ids.size), dtype=bool)
    frac = np.zeros((len(xy), cell_ids.size), dtype=np.float32)
    t0 = time.perf_counter()
    for k, (x, y) in enumerate(xy):
        f = vs.cell_fraction(x, y, lattice, total)[cell_ids]
        frac[k] = f
        V[k] = f >= min_frac
        if (k + 1) % 500 == 0:
            log.info("viewshed %d/%d (%.0f s)", k + 1, len(xy), time.perf_counter() - t0)
    return V, frac


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------


def _setup_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_path, mode="w", encoding="utf-8")):
        handler.setFormatter(fmt)
        root.addHandler(handler)


class _Timer:
    def __init__(self):
        self.t0 = time.perf_counter()
        self.last = self.t0
        self.steps: dict[str, float] = {}

    def lap(self, name: str) -> None:
        now = time.perf_counter()
        self.steps[name] = round(now - self.last, 1)
        log.info("step %s: %.1f s", name, now - self.last)
        self.last = now

    @property
    def total(self) -> float:
        return round(time.perf_counter() - self.t0, 1)


def _hand_checks(demand, engine, cand_nodes, snap: travel.Snap, T_a, graph, cfg) -> list[dict]:
    """Route of the fastest engine candidate for a few random demand cells, rebuilt
    step by step: setup + route to the entry node + along-edge share + off-road leg."""
    ch, ec = cfg.resources.checks, cfg.resources.engine
    rng = np.random.default_rng(ch.hand_check_seed)
    rows = []
    for i in rng.choice(len(demand), size=min(ch.hand_check_cells, len(demand)), replace=False):
        j = int(np.argmin(T_a[i]))
        node, along = travel.best_entry(graph.minutes, int(cand_nodes[j]), snap, int(i))
        r = travel.route(graph.minutes, graph.length_m, int(cand_nodes[j]), node)
        a, b = graph.xy[int(cand_nodes[j])], graph.xy[node]
        straight = float(np.hypot(*(b - a)))
        off_min = float(travel.offroad_minutes(snap.dist_m[i], ec.offroad_speed_kmh))
        rows.append({
            "cell_id": int(demand.at[i, "cell_id"]), "engine_id": int(engine.at[j, "id"]),
            "straight_km": straight / M_PER_KM, "network_km": r["length_m"] / M_PER_KM,
            "detour_factor": r["length_m"] / straight if straight > 0 else None,
            "network_min": r["minutes"],
            "network_avg_kmh": r["length_m"] / M_PER_KM / (r["minutes"] / MIN_PER_HOUR) if r["minutes"] > 0 else None,
            "along_edge_min": along,
            "offroad_m": float(snap.dist_m[i]), "offroad_min": off_min, "setup_min": ec.setup_min,
            "sum_min": ec.setup_min + r["minutes"] + along + off_min, "T_a": float(T_a[i, j]),
            "path_nodes": len(r["nodes"]),
        })
    return rows


def run(cfg: ProjectConfig, args) -> dict:
    timer = _Timer()
    P, R, crs = cfg.paths.outputs, cfg.resources, cfg.region.crs
    province_ll, districts_ll, _ = boundary.load_admin(
        cfg.region.boundary, cfg.path(cfg.paths.raw.osm), refresh=False, offline=args.no_download)
    province_m = province_ll.to_crs(crs).geometry.union_all()
    lattice = make_lattice(province_m, cfg)
    grid = gpd.read_file(cfg.path(P.grid), layer=GRID_LAYER)
    check_grid_alignment(grid, lattice)
    demand = demand_table(grid, lattice)
    w = demand["w"].to_numpy()
    log.info("grid: %d cells, %d demand cells (sum w = %.12f)", len(grid), len(demand), w.sum())

    factor = round(cfg.region.grid.cell_size_m / cfg.risk.landcover.resolution_m)
    clc, _ = landcover.read_clc(cfg.risk.landcover, cfg.path(cfg.risk.landcover.path), crs, lattice.subdivide(factor))
    values, bounds, dem_info = warp_dem(cfg, province_ll, province_m, lattice, args)
    d = Dem(values, bounds[0], bounds[3], cfg.risk.dem.resolution_m, crs)
    elev, slope_pct = cell_terrain(d, lattice)
    timer.lap("terrain_landcover")

    nodes, edges, road_record = roads.load_graph(cfg, province_m, refresh=args.refresh, offline=args.no_download)
    edges = roads.classify_edges(edges, R.engine)
    edges["minutes"] = roads.edge_minutes(edges["length"], edges["speed_kmh"])
    graph = roads.routing_graph(nodes, edges)
    km = roads.class_km(edges)
    mapping = roads.tag_mapping(edges)
    timer.lap("roads")

    heli_sites, tower_sites, ex_info = existing.existing_sites(
        cfg, province_m, refresh=args.refresh, offline=args.no_download)
    log.info("existing sites: %d heli, %d tower; reported bases: %s", len(heli_sites), len(tower_sites),
             ex_info["reported_bases_found"])
    timer.lap("existing")

    # helibases
    merge_r = R.existing.site_merge_radius_m
    hb = helibase_candidates(grid, lattice, clc, elev, slope_pct, edges, cfg)
    sel = hb.cells.iloc[hb.selected]
    far = select.drop_near(sel["x"], sel["y"], heli_sites["x"], heli_sites["y"], merge_r)
    sel = sel[far]
    heli = candidate_table(heli_sites, sel[["x", "y"]].to_numpy(), "rules",
                           sel[["cell_id", "settlement_dist_m", "road_dist_m", "elevation_m", "slope_pct",
                                "allowed_frac"]])
    # engines
    eng_nodes, n_eng_eligible = engine_candidates(graph, edges, province_m, cfg)
    engine = candidate_table(pd.DataFrame(columns=existing.SITE_COLUMNS), graph.xy[eng_nodes], "road_node",
                             pd.DataFrame({"node": graph.node_id[eng_nodes]}))
    timer.lap("heli_engine_candidates")

    # matrices: helicopter
    cell_xy = demand[["x", "y"]].to_numpy()
    T_h = travel.heli_minutes(cell_xy, heli[["x", "y"]].to_numpy(), R.helicopter.setup_min, R.helicopter.speed_kmh)
    # engines
    ge = roads.graph_edges(graph, edges)
    rv = travel.road_vertices(graph.xy, ge["start"].to_numpy(), ge["minutes"].to_numpy(), ge.geometry.to_numpy())
    snap = travel.snap_cells(cell_xy, rv)
    offroad_m = snap.dist_m
    log.info("%d road vertices; %d snap entries for %d cells", len(rv.xy), len(snap.cell), len(cell_xy))
    T_a = travel.engine_minutes(graph.minutes, eng_nodes, snap, R.engine.offroad_speed_kmh, R.engine.setup_min)
    timer.lap("travel_times")

    # towers
    peaks, peak_info = tower_peaks(d, edges, province_m, cfg)
    far = select.drop_near(peaks["x"], peaks["y"], tower_sites["x"], tower_sites["y"], merge_r)
    peaks = peaks[far].reset_index(drop=True)
    peak_info["not_near_existing"] = int(len(peaks))
    log.info("tower peaks: %s", peak_info)
    total = cell_pixel_counts(d, lattice)
    vs = Viewshed(d, R.tower)
    cell_ids = demand["cell_id"].to_numpy()
    ex_xy = tower_sites[["x", "y"]].to_numpy(float).reshape(-1, 2)
    V_ex, f_ex = visibility(vs, ex_xy, lattice, total, cell_ids, R.tower.min_visible_frac)
    V_pk, f_pk = visibility(vs, peaks[["x", "y"]].to_numpy(), lattice, total, cell_ids, R.tower.min_visible_frac)
    score_pk = V_pk.astype(float) @ w
    tc = R.candidates.tower
    if tc.selection == "greedy_marginal":
        top, marginal = select.greedy_coverage(V_pk, w, tc.top_n)
    else:
        top = select.rank_by_score(score_pk, tc.top_n)
        marginal = np.full(top.size, np.nan)
    ranked = select.rank_by_score(score_pk, tc.top_n)  # the alternative rule, for the before/after report
    n_ex = len(tower_sites)
    gen_attrs = peaks.iloc[top][["elevation_m", "road_dist_m"]].assign(
        visible_weight=score_pk[top], visible_cells=V_pk[top].sum(axis=1),
        selection_rank=np.arange(1, top.size + 1), marginal_weight=marginal)
    ex_r, ex_c = d.pixel_of(ex_xy[:, 0], ex_xy[:, 1])
    ex_attrs = pd.DataFrame({
        "elevation_m": d.values[ex_r, ex_c].astype(float),
        "road_dist_m": distance_to_lines(ex_xy, edges.geometry.to_numpy()),
        "visible_weight": V_ex.astype(float) @ w, "visible_cells": V_ex.sum(axis=1)})
    tower = candidate_table(tower_sites, peaks.iloc[top][["x", "y"]].to_numpy(), "dem_peak", gen_attrs, ex_attrs)
    V = np.vstack([V_ex, V_pk[top]])
    timer.lap("viewsheds")

    meta = make_meta(
        cfg.region.name, crs, "python -m wfo.candidates.build (Phase 3, real data)", None,
        grid=str(P.grid), w_form=cfg.risk.weights.form, background_share=cfg.risk.weights.background_share,
        kde_bandwidth_m=cfg.risk.density.kde_bandwidth_m,
        helicopter={"speed_kmh": R.helicopter.speed_kmh, "setup_min": R.helicopter.setup_min},
        engine={"setup_min": R.engine.setup_min, "offroad_speed_kmh": R.engine.offroad_speed_kmh,
                "speed_condition": R.engine.speed_condition,
                "speeds_kmh": {c: R.engine.speed(c) for c in R.engine.speeds_kmh}},
        tower={k: getattr(R.tower, k) for k in ("observer_height_m", "target_height_m", "max_distance_m",
                                                 "curvature_coeff", "min_visible_frac")},
        candidates_gpkg=str(P.candidates),
    )
    inst = assemble_instance(demand, heli, engine, tower, T_h, T_a, V, meta)
    out = {k: cfg.path(getattr(P, k))
           for k in ("candidates", "instance", "phase3_summary", "candidates_map", "time_distributions")}
    save_instance(out["instance"], inst)

    # candidates.gpkg
    out["candidates"].parent.mkdir(parents=True, exist_ok=True)
    if out["candidates"].exists():
        out["candidates"].unlink()
    for layer, tab in ((HELI, heli), (ENGINE, engine), (TOWER, tower)):
        g = gpd.GeoDataFrame(tab.assign(type=layer), geometry=gpd.points_from_xy(tab["x"], tab["y"]), crs=crs)
        g.to_file(out["candidates"], layer=layer, driver="GPKG")
    rules_gdf = gpd.GeoDataFrame(hb.cells, geometry=lattice.polygons(hb.cells["cell_id"].to_numpy()), crs=crs)
    rules_gdf.to_file(out["candidates"], layer=HELI_RULES_LAYER, driver="GPKG")

    from wfo.viz.maps import candidates_map, time_ecdf, tower_selection_map

    th = R.checks.time_thresholds_min
    t_eng = T_a.min(axis=1)
    t_heli = T_h.min(axis=1)
    candidates_map(grid, heli, engine, tower, province_ll.to_crs(crs), districts_ll.to_crs(crs), cfg,
                   out["candidates_map"])
    out["tower_selection_map"] = cfg.path(P.tower_selection_map)
    pk_xy = peaks[["x", "y"]].to_numpy()
    panels = []
    for name, idx in (("top_score", ranked), ("greedy_marginal", top)):
        gen_vis = V_pk[idx].any(axis=0) if idx.size else np.zeros(len(cell_ids), dtype=bool)
        all_vis = gen_vis | (V_ex.any(axis=0) if n_ex else False)
        panels.append({
            "label": {"top_score": f"Before: top {idx.size} peaks by individual visible weight",
                      "greedy_marginal": f"After: {idx.size} peaks by greedy marginal coverage"}[name],
            "xy": pk_xy[idx], "visible_ids": cell_ids[gen_vis],
            "note": (f"w visible from generated towers {w[gen_vis].sum():.1%}; "
                     f"from all candidates (with {n_ex} existing) {w[all_vis].sum():.1%}")})
    tower_selection_map(grid, panels, ex_xy, province_ll.to_crs(crs), districts_ll.to_crs(crs),
                        out["tower_selection_map"],
                        f"Muğla generated tower candidates from {len(peaks):,} eligible DEM peaks "
                        f"(viewshed {R.tower.max_distance_m / 1000:g} km, observer {R.tower.observer_height_m:g} m, "
                        f"target {R.tower.target_height_m:g} m)")
    time_ecdf({f"helicopter ({len(heli)} candidates)": t_heli, f"engine ({len(engine)} candidates)": t_eng},
              th, out["time_distributions"],
              f"Muğla: time from the nearest candidate, {len(demand):,} demand cells (all candidates open)")
    timer.lap("outputs")

    # checks
    any_tower = V.any(axis=0)
    hand = _hand_checks(demand, engine, eng_nodes, snap, T_a, graph, cfg)
    summary = {
        "n_demand_cells": inst.n_cells,
        "candidates": {
            k: {"total": int(len(t)), "existing": int(t["existing"].sum()), "generated": int((~t["existing"]).sum())}
            for k, t in ((HELI, heli), (ENGINE, engine), (TOWER, tower))
        },
        "helibase_rules": {
            "n_grid_cells": int(len(hb.cells)),
            "per_rule": json.loads(hb.counts.to_json(orient="index")),
            "eligible": int(hb.cells["eligible"].sum()),
            "after_block_thinning": int(hb.selected.size),
            "dropped_near_existing": int(hb.selected.size - len(sel)),
            "block_m": R.candidates.helibase.block_m,
        },
        "engine": {"eligible_nodes": n_eng_eligible, "spacing_m": R.candidates.engine.spacing_m},
        "towers": {**peak_info, "top_n": tc.top_n, "selection": tc.selection, "n_generated": int(top.size),
                   "kept_score_min": float(score_pk[top].min()) if top.size else None,
                   "kept_score_max": float(score_pk[top].max()) if top.size else None,
                   "selection_comparison": tower_selection_comparison(V_ex, V_pk, w, top, ranked)},
        "T_h": quantile_summary(T_h),
        "T_a": quantile_summary(T_a),
        "nearest_heli_min": quantile_summary(t_heli),
        "nearest_engine_min": quantile_summary(t_eng),
        "engine_coverage": coverage_shares(t_eng, w, th),
        "heli_coverage": coverage_shares(t_heli, w, th),
        "tower_visibility": {
            "weight_visible_any_candidate": float(w[any_tower].sum()),
            "cells_visible_any_candidate": float(any_tower.mean()),
            "weight_visible_existing": float(w[V_ex.any(axis=0)].sum()) if n_ex else 0.0,
            "weight_visible_generated": float(w[V_pk[top].any(axis=0)].sum()) if top.size else 0.0,
            "mean_cells_per_tower": float(V.sum(axis=1).mean()) if len(V) else 0.0,
        },
        "existing": {k: v for k, v in ex_info.items() if k not in ("osm", "ourairports")},
        "existing_heli_sites": heli_sites.to_dict(orient="records"),
        "existing_tower_sites": tower_sites.to_dict(orient="records"),
        "roads": {
            "km_by_class_and_tag": json.loads(km.to_json(orient="index")),
            "tag_mapping": mapping.to_dict(orient="records"),
            "graph_nodes": graph.n_nodes_total, "graph_edges": graph.n_edges_total,
            "scc_nodes": graph.n, "scc_edges": int(graph.minutes.nnz),
        },
        "offroad_m": {f"q{q:g}": float(v) for q, v in zip(OFFROAD_QUANTILES, np.quantile(offroad_m, OFFROAD_QUANTILES))},
        "matrices": {
            name: {"shape": list(a.shape), "dtype": str(a.dtype),
                   "n_nan": int(np.isnan(a).sum()) if a.dtype.kind == "f" else 0,
                   "n_inf": int(np.isinf(a).sum()) if a.dtype.kind == "f" else 0}
            for name, a in (("T_h", inst.T_h), ("T_a", inst.T_a), ("V", inst.V))
        },
        "hand_checks": hand,
        "timings_s": {**timer.steps, "total": timer.total},
    }
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": "python -m wfo.candidates.build " + " ".join(sys.argv[1:]),
        "python": platform.python_version(),
        "summary": summary,
        "inputs": {"roads": road_record, "facilities_osm": ex_info["osm"], "ourairports": ex_info["ourairports"],
                   "dem": {k: v for k, v in dem_info.items() if k != "records"}},
        "outputs": {k: cfg.rel(v) for k, v in out.items()},
    }
    out["phase3_summary"].parent.mkdir(parents=True, exist_ok=True)
    out["phase3_summary"].write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.candidates.build", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    parser.add_argument("--no-download", action="store_true", help="use cached raw data only; fail if missing")
    parser.add_argument("--refresh", action="store_true", help="re-download roads and facilities")
    args = parser.parse_args(argv)
    if args.no_download and args.refresh:
        parser.error("--no-download and --refresh are mutually exclusive")
    cfg = load_all(args.config_dir)
    _setup_logging(cfg.path(cfg.paths.outputs.candidates_log))
    try:
        manifest = run(cfg, args)
    except FileNotFoundError as exc:
        log.error("%s", exc)
        return 1
    s = manifest["summary"]
    pd.set_option("display.width", 200)
    print("\ncandidates:", json.dumps(s["candidates"]))
    print("helibase rules (fail alone / remaining after rules in order):")
    print(pd.DataFrame(s["helibase_rules"]["per_rule"]).T.to_string())
    print({k: v for k, v in s["helibase_rules"].items() if k != "per_rule"})
    print("engine:", s["engine"], " towers:", s["towers"])
    for k in ("T_h", "T_a", "nearest_heli_min", "nearest_engine_min"):
        print(f"{k}: " + ", ".join(f"{n} {v:.1f}" for n, v in s[k].items()))
    print("engine coverage:", json.dumps(s["engine_coverage"]))
    print("heli coverage:", json.dumps(s["heli_coverage"]))
    print("tower visibility:", json.dumps(s["tower_visibility"]))
    print("existing:", json.dumps(s["existing"], ensure_ascii=False))
    print("road km:")
    print(pd.DataFrame(s["roads"]["km_by_class_and_tag"]).T.round(1).to_string())
    print("off-road distance (m):", json.dumps(s["offroad_m"]))
    print("matrices:", json.dumps(s["matrices"]))
    print("hand checks:")
    print(pd.DataFrame(s["hand_checks"]).round(2).to_string(index=False))
    print("timings (s):", json.dumps(s["timings_s"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
