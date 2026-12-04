"""Build the risk grid from raw data:  python -m wfo.grid.build --config-dir configs

Steps: OSM boundary -> aligned lattice -> CORINE (land, forest_frac, veg_score)
-> DEM slope -> FIRMS filters and train/val split -> KDE fire density -> risk
weights -> outputs (grid.gpkg, admin.gpkg, firms_filtered.gpkg, filter counts,
manifest, risk map). Missing raw files are downloaded and cached under data/raw/
(except CORINE, which needs a manual download).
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
from wfo.data import boundary, dem, firms, kaggle, landcover
from wfo.data.download import file_record
from wfo.grid.build_grid import Lattice, aggregate_by_centre
from wfo.grid.risk import M2_PER_KM2, kde_gaussian, risk_weights

log = logging.getLogger("wfo.grid.build")

GRID_LAYER = "grid"
FIRMS_LAYER = "firms"
GRID_COLUMNS = [
    "cell_id", "forest_frac", "veg_score", "slope_mean", "slope_max", "fire_density",
    "fire_count_train", "fire_count_val", "is_demand", "w", "land_frac",
]  # fmt: skip
W_QUANTILES = (0.0, 0.25, 0.5, 0.75, 0.9, 0.99, 1.0)


@dataclass
class GridResult:
    grid: gpd.GeoDataFrame
    points: pd.DataFrame
    counts: pd.DataFrame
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
    ``year``, ``type``, ``confidence``. ``slope_*`` are per lattice cell.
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
    train = kept[kept["split"] == firms.TRAIN]
    val = kept[kept["split"] == firms.VAL]

    density = kde_gaussian(train["x"], train["y"], cx[ids], cy[ids], h)
    count_train = lattice.count_points(train["x"], train["y"])[ids]
    count_val = lattice.count_points(val["x"], val["y"])[ids]

    is_demand = forest_frac[ids] >= g.min_forest_frac
    slope_for_w = (slope_mean if risk.weights.slope_stat == "mean" else slope_max)[ids]
    w, _ = risk_weights(
        density, slope_for_w, veg[ids], is_demand,
        risk.weights.fire_density, risk.weights.slope, risk.weights.vegetation,
    )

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
            "is_demand": is_demand,
            "w": w,
            "land_frac": land_frac[ids],
        },
        geometry=lattice.polygons(ids),
        crs=cfg.region.crs,
    )
    return GridResult(grid=grid, points=kept, counts=counts, lattice=lattice)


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


def _prepare_dem(cfg: ProjectConfig, province_ll: gpd.GeoDataFrame, province_m, lattice: Lattice, args):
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
    mean, vmax = slope_stats(values, bounds[0], bounds[3], d.resolution_m, lattice)
    info = {"tiles": [p.name for p in paths], "tiles_missing_sea": missing, "records": records,
            "warped_shape": list(values.shape), "share_nan": float(np.isnan(values).mean())}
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
            str(k): v for k, v in firms.describe_versions(df).to_dict(orient="index").items()
        },
    }
    return df, info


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
    _write_gpkg(grid[["cell_id", "geometry", *GRID_COLUMNS[1:]]], out["grid"], GRID_LAYER, True)
    _write_gpkg(province_ll.to_crs(crs), out["admin"], boundary.PROVINCE_LAYER, True)
    _write_gpkg(districts_ll.to_crs(crs), out["admin"], boundary.DISTRICTS_LAYER, False)
    pts = res.points
    pts_cols = ["acq_date", "acq_time", "year", "split", "latitude", "longitude", "confidence", "frp",
                "daynight", "type", "version", "wildland_frac", "source_file"]
    pts_gdf = gpd.GeoDataFrame(pts[[c for c in pts_cols if c in pts.columns]],
                               geometry=gpd.points_from_xy(pts["x"], pts["y"]), crs=crs)
    pts_gdf["acq_date"] = pts_gdf["acq_date"].dt.strftime("%Y-%m-%d")
    _write_gpkg(pts_gdf, out["firms_filtered"], FIRMS_LAYER, True)
    out["firms_filter_counts"].parent.mkdir(parents=True, exist_ok=True)
    res.counts.to_csv(out["firms_filter_counts"])

    kaggle_info = kaggle.compare_if_present(cfg, points, province_m, out["kaggle_comparison"])

    from wfo.viz.maps import risk_map

    risk_map(grid, pts_gdf, province_ll.to_crs(crs), districts_ll.to_crs(crs), cfg, out["risk_map"])

    # Cross-check of the CORINE land filter: OSM district polygons are land-only.
    gcx, gcy = grid.geometry.centroid.x.to_numpy(), grid.geometry.centroid.y.to_numpy()
    districts_m = districts_ll.to_crs(crs).geometry.union_all()
    in_districts = shapely.contains_xy(districts_m, gcx, gcy)
    lcx, lcy = lattice.centres()
    summary = {
        "n_lattice_cells": lattice.n,
        "n_cells_centroid_in_province_polygon": int(shapely.contains_xy(province_m, lcx, lcy).sum()),
        "n_cells_centroid_in_districts": int(shapely.contains_xy(districts_m, lcx, lcy).sum()),
        "n_grid_cells_outside_districts": int((~in_districts).sum()),
        "province_polygon_km2": float(province_m.area / M2_PER_KM2),
        "districts_km2": float(districts_m.area / M2_PER_KM2),
        "n_grid_cells": int(len(grid)),
        "n_demand_cells": int(grid["is_demand"].sum()),
        "w": w_summary(grid),
        "points_train": int((pts["split"] == firms.TRAIN).sum()),
        "points_val": int((pts["split"] == firms.VAL).sum()),
    }
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": "python -m wfo.grid.build " + " ".join(sys.argv[1:]),
        "python": platform.python_version(),
        "summary": summary,
        "filter_counts": json.loads(res.counts.to_json(orient="index")),
        "inputs": {
            "osm": osm_record,
            "corine": {**clc_info, **file_record(lc_path)},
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
    print()
    print("FIRMS filter counts (step x year):")
    print(pd.DataFrame(manifest["filter_counts"]).T.to_string())
    print(f"\ngrid cells: {s['n_grid_cells']}  demand cells: {s['n_demand_cells']}  "
          f"train points: {s['points_train']}  val points: {s['points_val']}")
    print("w over demand cells:", json.dumps(s["w"], indent=None))
    print("outputs:", json.dumps(manifest["outputs"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
