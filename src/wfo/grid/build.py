"""Build the risk grid from raw data:  python -m wfo.grid.build --config-dir configs

Steps: OSM boundary -> aligned lattice -> CORINE (land, forest_frac, veg_score)
-> DEM slope -> FIRMS filters and train/val split -> fire events -> KDE fire
density (events or detections, density.unit) -> risk weights (weights.form) -> outputs
(grid.gpkg, admin.gpkg, firms_filtered.gpkg, firms_events.gpkg, filter, event
and persistence tables, manifest, risk map). Missing OSM, FIRMS and DEM files
are downloaded and cached under data/raw/; CORINE comes from
``python -m wfo.data.corine_gee``.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import platform
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from wfo.config import ProjectConfig, default_config_dir, load_all
from wfo.data import boundary, dem, events, firms, kaggle, landcover
from wfo.data.download import file_record
from wfo.grid.build_grid import Lattice, aggregate_by_centre
from wfo.grid.risk import M2_PER_KM2, density_background_weights, kde_gaussian, risk_weights

log = logging.getLogger("wfo.grid.build")

GRID_LAYER = "grid"
FIRMS_LAYER = "firms"
EVENTS_LAYER = "events"
GRID_COLUMNS = [
    "cell_id", "forest_frac", "veg_score", "slope_mean", "slope_max", "fire_density",
    "fire_count_train", "fire_count_val", "event_count_train", "event_count_val",
    "is_demand", "w", "land_frac",
]  # fmt: skip
W_QUANTILES = (0.0, 0.25, 0.5, 0.75, 0.9, 0.99, 1.0)


@dataclass
class GridResult:
    grid: gpd.GeoDataFrame
    points: pd.DataFrame  # kept detections with split and event_id
    events: pd.DataFrame
    counts: pd.DataFrame
    persistence: pd.DataFrame
    lattice: Lattice


def make_lattice(province_m, cfg: ProjectConfig) -> Lattice:
    """Lattice over the province, padded by the FIRMS buffer so CORINE covers buffer points."""
    pad = cfg.risk.firms.buffer_bandwidths * cfg.risk.density.kde_bandwidth_m
    return Lattice.from_bounds(province_m.bounds, cfg.region.grid.cell_size_m, pad)


def slope_stats(dem_values: np.ndarray, x0: float, y0: float, res: float, lattice: Lattice):
    """Per-cell (slope_mean, slope_max) in degrees from a north-up DEM."""
    slope = dem.slope_horn_chunked(dem_values, res)
    mean, vmax, _ = aggregate_by_centre(slope, x0, y0, res, lattice)
    return mean, vmax


def compute_grid(
    province_m,
    lattice: Lattice,
    clc: landcover.ClassRaster,
    slope_mean: np.ndarray,
    slope_max: np.ndarray,
    points: pd.DataFrame,
    cfg: ProjectConfig,
) -> GridResult:
    """Pure computation of the grid from prepared inputs (no I/O).

    ``points`` are FIRMS detections with projected ``x``, ``y`` and the columns
    ``acq_date``, ``year``, ``type``, ``confidence``. ``slope_*`` are per lattice cell.
    Only training-split points or events enter fire_density and w.
    """
    g, lc, f, risk = cfg.region.grid, cfg.risk.landcover, cfg.risk.firms, cfg.risk
    h = risk.density.kde_bandwidth_m

    land_frac, forest_frac, veg = landcover.cell_stats(clc, lattice, lc)
    cx, cy = lattice.centres()
    in_province = shapely.contains_xy(province_m, cx, cy)
    keep = in_province & (land_frac >= g.min_land_frac)
    ids = np.flatnonzero(keep)
    log.info("lattice %d x %d; centroid in province: %d; kept (land >= %.2f): %d",
             lattice.nrows, lattice.ncols, int(in_province.sum()), g.min_land_frac, ids.size)

    buffer_geom = province_m.buffer(f.buffer_bandwidths * h)

    def wild(x, y):
        return landcover.wildland_fraction_at_points(x, y, clc, lc.forest_classes, f.wildland_radius_m)

    kept, counts = firms.apply_filters(points, buffer_geom, wild, f)
    kept, ev = events.build_events(kept, risk.events)
    train = kept[kept["split"] == firms.TRAIN]
    val = kept[kept["split"] == firms.VAL]
    ev_train = ev[ev["split"] == firms.TRAIN]
    ev_val = ev[ev["split"] == firms.VAL]
    log.info("events: %d train (%d detections), %d val (%d detections)",
             len(ev_train), len(train), len(ev_val), len(val))

    src = ev_train if risk.density.unit == "events" else train
    density = kde_gaussian(src["x"], src["y"], cx[ids], cy[ids], h)
    count_train = lattice.count_points(train["x"], train["y"])[ids]
    count_val = lattice.count_points(val["x"], val["y"])[ids]
    ev_count_train = lattice.count_points(ev_train["x"], ev_train["y"])[ids]
    ev_count_val = lattice.count_points(ev_val["x"], ev_val["y"])[ids]

    pre = firms.prefilter(points, buffer_geom, f)
    static = points[points["type"] == firms.STATIC_LAND_TYPE]
    persistence = firms.persistence_check(pre, pre.index.isin(kept["src_index"]), static, f.persistence_bin_m)

    is_demand = forest_frac[ids] >= g.min_forest_frac
    wc = risk.weights
    if wc.form == "density_background":
        w = density_background_weights(density, is_demand, wc.background_share)
    else:
        slope_for_w = (slope_mean if wc.slope_stat == "mean" else slope_max)[ids]
        w, _ = risk_weights(density, slope_for_w, veg[ids], is_demand, wc.fire_density, wc.slope, wc.vegetation)

    grid = gpd.GeoDataFrame(
        {
            "cell_id": ids.astype(np.int64),
            "forest_frac": forest_frac[ids],
            "veg_score": veg[ids],
            "slope_mean": slope_mean[ids],
            "slope_max": slope_max[ids],
            "fire_density": density,
            "fire_count_train": count_train.astype(np.int64),
            "fire_count_val": count_val.astype(np.int64),
            "event_count_train": ev_count_train.astype(np.int64),
            "event_count_val": ev_count_val.astype(np.int64),
            "is_demand": is_demand,
            "w": w,
            "land_frac": land_frac[ids],
        },
        geometry=lattice.polygons(ids),
        crs=cfg.region.crs,
    )
    return GridResult(grid=grid, points=kept, events=ev, counts=counts, persistence=persistence, lattice=lattice)


def w_summary(grid: gpd.GeoDataFrame) -> dict:
    w = grid.loc[grid["is_demand"], "w"].to_numpy()
    q = np.quantile(w, W_QUANTILES)
    return {
        "n_demand": int(w.size),
        "sum": float(w.sum()),
        "mean": float(w.mean()),
        "quantiles": {str(k): float(v) for k, v in zip(W_QUANTILES, q)},
        "max_over_mean": float(w.max() / w.mean()),
        "n_zero": int((w == 0).sum()),
    }


# --------------------------------------------------------------------------
# I/O
# --------------------------------------------------------------------------


def _setup_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_path, mode="w", encoding="utf-8")):
        handler.setFormatter(fmt)
        root.addHandler(handler)


def _write_gpkg(gdf: gpd.GeoDataFrame, path: Path, layer: str, replace_file: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if replace_file and path.exists():
        path.unlink()
    gdf.to_file(path, layer=layer, driver="GPKG")


def warp_dem(cfg: ProjectConfig, province_ll: gpd.GeoDataFrame, province_m, lattice: Lattice, args):
    """DEM on the region CRS at dem.resolution_m over the province extent (aligned
    to cells) plus one pixel. Returns (values, bounds, info); tiles are cached."""
    d = cfg.risk.dem
    names = dem.tiles_for_bounds(*province_ll.total_bounds)
    paths, records, missing = dem.download_tiles(
        names, d, cfg.path(cfg.paths.raw.dem), cfg.paths.download, refresh=args.refresh, offline=args.no_download
    )
    if not paths:
        raise RuntimeError("no DEM tiles available")
    core = Lattice.from_bounds(province_m.bounds, lattice.cell)  # province extent, aligned to cells
    xmin, ymin, xmax, ymax = core.bounds
    margin = d.resolution_m  # one pixel so Horn has neighbours at the edge
    bounds = (xmin - margin, ymin - margin, xmax + margin, ymax + margin)
    values = dem.warp_to_grid(paths, cfg.region.crs, bounds, d.resolution_m, d.resampling)
    info = {"tiles": [p.name for p in paths], "tiles_missing_sea": missing, "records": records,
            "warped_shape": list(values.shape), "share_nan": float(np.isnan(values).mean())}
    return values, bounds, info


def _prepare_dem(cfg: ProjectConfig, province_ll: gpd.GeoDataFrame, province_m, lattice: Lattice, args):
    values, bounds, info = warp_dem(cfg, province_ll, province_m, lattice, args)
    mean, vmax = slope_stats(values, bounds[0], bounds[3], cfg.risk.dem.resolution_m, lattice)
    return mean, vmax, info


def _prepare_firms(cfg: ProjectConfig, args) -> tuple[pd.DataFrame, dict]:
    from pyproj import Transformer

    f, raw_dir = cfg.risk.firms, cfg.path(cfg.paths.raw.firms)
    if not args.no_download:
        firms.download_country_files(f, raw_dir, cfg.paths.download, refresh=args.refresh)
    files = sorted(raw_dir.glob(f.file_glob))
    df, stats = firms.read_csvs(files, f.satellites)
    tr = Transformer.from_crs("EPSG:4326", cfg.region.crs, always_xy=True)
    x, y = tr.transform(df["longitude"].to_numpy(), df["latitude"].to_numpy())
    df = df.assign(x=x, y=y)
    info = {
        "files": [file_record(p) for p in files],
        "read": stats,
        "rows_by_year_version_type": {
            str(year): {f"version={ver} type={typ}": int(n) for (ver, typ), n in row.items()}
            for year, row in firms.describe_versions(df).to_dict(orient="index").items()
        },
    }
    return df, info


def _with_place(df: pd.DataFrame, districts_m: gpd.GeoDataFrame, crs: str) -> pd.DataFrame:
    """Add latitude, longitude and the OSM district name of each x, y point."""
    if df.empty:
        return df.assign(latitude=[], longitude=[], district=[])
    from pyproj import Transformer

    tr = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    lon, lat = tr.transform(df["x"].to_numpy(), df["y"].to_numpy())
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(df["x"], df["y"]), crs=crs, index=df.index)
    joined = gpd.sjoin(pts, districts_m[["name", "geometry"]], how="left", predicate="within")
    name = joined.loc[~joined.index.duplicated(), "name"].reindex(df.index)
    return df.assign(latitude=lat, longitude=lon, district=name.fillna("(outside districts)").to_numpy())


def _config_snapshot(cfg: ProjectConfig) -> dict:
    def clean(obj):
        if isinstance(obj, dict):
            return {str(k): clean(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [clean(v) for v in obj]
        return obj

    return {name: clean(dataclasses.asdict(getattr(cfg, name))) for name in ("region", "risk", "paths")}


def run(cfg: ProjectConfig, args) -> dict:
    P, crs = cfg.paths.outputs, cfg.region.crs

    province_ll, districts_ll, osm_record = boundary.load_admin(
        cfg.region.boundary, cfg.path(cfg.paths.raw.osm), refresh=args.refresh, offline=args.no_download
    )
    province_m = province_ll.to_crs(crs).geometry.union_all()
    lattice = make_lattice(province_m, cfg)
    factor = round(cfg.region.grid.cell_size_m / cfg.risk.landcover.resolution_m)
    log.info("province %.0f km2 (OSM polygon, incl. sea); lattice %d x %d cells",
             province_m.area / M2_PER_KM2, lattice.nrows, lattice.ncols)

    lc_path = cfg.path(cfg.risk.landcover.path)
    clc, clc_info = landcover.read_clc(cfg.risk.landcover, lc_path, crs, lattice.subdivide(factor))
    log.info("CORINE read: %s, nodata share %.3f", clc_info["file"], clc_info["share_nodata"])

    slope_mean, slope_max, dem_info = _prepare_dem(cfg, province_ll, province_m, lattice, args)
    points, firms_info = _prepare_firms(cfg, args)
    log.info("FIRMS: %d S-NPP detections read", len(points))

    res = compute_grid(province_m, lattice, clc, slope_mean, slope_max, points, cfg)
    grid = res.grid
    n_nan_slope = int(grid.loc[grid["is_demand"], "slope_mean"].isna().sum())
    if n_nan_slope:
        raise RuntimeError(f"{n_nan_slope} demand cells have no slope (DEM gap)")

    # outputs
    out = {k: cfg.path(v) for k, v in dataclasses.asdict(P).items()}
    districts_m = districts_ll.to_crs(crs)
    _write_gpkg(grid[["cell_id", "geometry", *GRID_COLUMNS[1:]]], out["grid"], GRID_LAYER, True)
    _write_gpkg(province_ll.to_crs(crs), out["admin"], boundary.PROVINCE_LAYER, True)
    _write_gpkg(districts_m, out["admin"], boundary.DISTRICTS_LAYER, False)
    pts = res.points
    pts_cols = ["acq_date", "acq_time", "year", "split", "event_id", "latitude", "longitude", "confidence", "frp",
                "daynight", "type", "version", "wildland_frac", "source_file"]
    pts_gdf = gpd.GeoDataFrame(pts[[c for c in pts_cols if c in pts.columns]],
                               geometry=gpd.points_from_xy(pts["x"], pts["y"]), crs=crs)
    pts_gdf["acq_date"] = pts_gdf["acq_date"].dt.strftime("%Y-%m-%d")
    _write_gpkg(pts_gdf, out["firms_filtered"], FIRMS_LAYER, True)

    ev = _with_place(res.events, districts_m, crs)
    ev_gdf = gpd.GeoDataFrame(ev.drop(columns=["x", "y"]), geometry=gpd.points_from_xy(ev["x"], ev["y"]), crs=crs)
    for c in ("start_date", "end_date"):
        ev_gdf[c] = ev_gdf[c].dt.strftime("%Y-%m-%d")
    _write_gpkg(ev_gdf, out["firms_events"], EVENTS_LAYER, True)

    out["firms_filter_counts"].parent.mkdir(parents=True, exist_ok=True)
    res.counts.to_csv(out["firms_filter_counts"])
    by_year = events.events_by_year(pts, res.events)
    by_year.to_csv(out["firms_events_by_year"])
    top_n = cfg.risk.events.report_top_n
    largest = ev.sort_values(["n_detections", "duration_days"], ascending=False).head(top_n)
    largest_cols = ["event_id", "start_date", "end_date", "duration_days", "n_detections", "split", "district",
                    "latitude", "longitude"]
    largest = largest[largest_cols].assign(start_date=largest["start_date"].dt.strftime("%Y-%m-%d"),
                                           end_date=largest["end_date"].dt.strftime("%Y-%m-%d"))
    largest.to_csv(out["firms_largest_events"], index=False)
    persistence = _with_place(res.persistence, districts_m, crs)
    persistence.to_csv(out["firms_persistence"], index=False)
    peak_year = int(pts.loc[pts["split"] == firms.TRAIN, "year"].mode().iloc[0])

    kaggle_info = kaggle.compare_if_present(cfg, points, province_m, out["kaggle_comparison"])

    from wfo.viz.maps import risk_map

    risk_map(grid, pts_gdf, province_ll.to_crs(crs), districts_m, cfg, out["risk_map"])

    # Cross-check of the CORINE land filter: OSM district polygons are land-only.
    districts_union = districts_m.geometry.union_all()
    gcx, gcy = grid.geometry.centroid.x.to_numpy(), grid.geometry.centroid.y.to_numpy()
    in_districts = shapely.contains_xy(districts_union, gcx, gcy)
    lcx, lcy = lattice.centres()
    lattice_in_districts = shapely.contains_xy(districts_union, lcx, lcy)
    cell_km2 = cfg.region.grid.cell_size_m**2 / M2_PER_KM2
    land_check = {
        "province_polygon_km2": float(province_m.area / M2_PER_KM2),
        "districts_km2": float(districts_union.area / M2_PER_KM2),
        "grid_km2": float(len(grid) * cell_km2),
        "n_cells_centroid_in_province_polygon": int(shapely.contains_xy(province_m, lcx, lcy).sum()),
        "n_cells_centroid_in_districts": int(lattice_in_districts.sum()),
        "n_grid_cells": int(len(grid)),
        "n_grid_cells_in_districts": int(in_districts.sum()),
        "n_grid_cells_outside_districts": int((~in_districts).sum()),
        "n_district_cells_dropped_by_land_filter": int(
            np.setdiff1d(np.flatnonzero(lattice_in_districts), grid["cell_id"].to_numpy()).size),
    }
    summary = {
        "n_lattice_cells": lattice.n,
        "n_grid_cells": int(len(grid)),
        "n_demand_cells": int(grid["is_demand"].sum()),
        "land_filter_vs_districts": land_check,
        "w": w_summary(grid),
        "density_unit": cfg.risk.density.unit,
        "points_train": int((pts["split"] == firms.TRAIN).sum()),
        "points_val": int((pts["split"] == firms.VAL).sum()),
        "events_train": int((res.events["split"] == firms.TRAIN).sum()),
        "events_val": int((res.events["split"] == firms.VAL).sum()),
        "peak_train_year_share": events.train_share(pts, res.events, peak_year, firms.TRAIN),
        "events_by_year": json.loads(by_year.to_json(orient="index")),
        "largest_events": largest.to_dict(orient="records"),
        "persistence_distribution": json.loads(firms.persistence_distribution(res.persistence).to_json(orient="index")),
        "persistence_top": persistence.head(cfg.risk.firms.persistence_top_n).to_dict(orient="records"),
    }
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": "python -m wfo.grid.build " + " ".join(sys.argv[1:]),
        "python": platform.python_version(),
        "summary": summary,
        "filter_counts": json.loads(res.counts.to_json(orient="index")),
        "inputs": {
            "osm": osm_record,
            # signed Earth Engine URLs stay in the git-ignored .source.json only
            "corine": {**clc_info, **{k: v for k, v in file_record(lc_path).items() if k != "urls"}},
            "dem": dem_info,
            "firms": firms_info,
            "kaggle": kaggle_info,
        },
        "outputs": {k: str(v.relative_to(cfg.root)) if v.is_relative_to(cfg.root) else str(v) for k, v in out.items()},
        "config": _config_snapshot(cfg),
    }
    out["manifest"].write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")  # Turkish names on non-UTF-8 consoles
    parser = argparse.ArgumentParser(prog="python -m wfo.grid.build", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    parser.add_argument("--no-download", action="store_true", help="use cached raw data only; fail if missing")
    parser.add_argument("--refresh", action="store_true", help="re-download raw data even if cached")
    args = parser.parse_args(argv)
    if args.no_download and args.refresh:
        parser.error("--no-download and --refresh are mutually exclusive")

    cfg = load_all(args.config_dir)
    _setup_logging(cfg.path(cfg.paths.outputs.log))
    try:
        manifest = run(cfg, args)
    except FileNotFoundError as exc:
        log.error("%s", exc)
        return 1
    s = manifest["summary"]
    pd.set_option("display.width", 200)
    print()
    print("FIRMS filter counts (step x year):")
    print(pd.DataFrame(manifest["filter_counts"]).T.to_string())
    print("\nevents by year:")
    print(pd.DataFrame(s["events_by_year"]).T.to_string())
    sh = s["peak_train_year_share"]
    print(f"\n{sh['year']} share of train detections: {sh['detections_share']:.1%} "
          f"({sh['detections']}/{sh['detections_total']}); of train events: {sh['events_share']:.1%} "
          f"({sh['events']}/{sh['events_total']})")
    print("\nlargest events:")
    print(pd.DataFrame(s["largest_events"]).to_string(index=False))
    print("\npersistence check (detections after filters 1-3, binned by firms.persistence_bin_m; "
          "kept = passed the wildland mask too):")
    print(pd.DataFrame(s["persistence_distribution"]).T.to_string())
    print(pd.DataFrame(s["persistence_top"]).to_string(index=False))
    print(f"\ngrid cells: {s['n_grid_cells']}  demand cells: {s['n_demand_cells']}  density unit: {s['density_unit']}")
    print("land filter vs districts:", json.dumps(s["land_filter_vs_districts"], indent=2))
    print("w over demand cells:", json.dumps(s["w"], indent=None))
    print("outputs:", json.dumps(manifest["outputs"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
