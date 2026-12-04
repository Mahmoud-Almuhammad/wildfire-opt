"""CORINE Land Cover: read onto the grid, per-cell statistics, point mask.

The CORINE raster comes from wfo.data.corine_gee (Earth Engine) or a manual
download, and its path from ``landcover.path`` in configs/risk.yaml. It is read through a WarpedVRT onto a
north-up raster aligned with the grid lattice (nearest neighbour), so only the
window around the region is read (also from the Europe-wide file). Pixels are decoded
to 3-digit CLC codes; 0 means no data.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from wfo.config import LandcoverConfig
from wfo.data.clc_legend import CLC_CODES, GRID_CODE_NODATA, GRID_CODE_TO_CLC, NODATA
from wfo.grid.build_grid import Lattice, blocks

log = logging.getLogger(__name__)

_CENTRE = 0.5
# GDAL warp: maximum error (input pixels) of the approximate transformer. GDAL's default
# (0.125 px) made ~0.1 % of the nearest-neighbour pixels depend on the output extent;
# 1e-6 px gives pixels independent of the extent (rasterio rejects 0). Numerical setting only.
_WARP_TOLERANCE_PX = 1e-6

MISSING_MESSAGE = """CORINE Land Cover raster not found: {path}

Get it from Google Earth Engine (asset COPERNICUS/CORINE/V20/100m/2018):
  1. Authenticate once:  earthengine authenticate
  2. Download the region:  python -m wfo.data.corine_gee --config-dir configs
     (writes landcover.path from configs/risk.yaml, with a .source.json record)
Alternatively use the official GeoTIFF (EU Login required):
  https://land.copernicus.eu/en/products/corine-land-cover/clc2018 -> raster 100 m,
  U2018_CLC2018_V2020_20u1.tif; set landcover.path to it and pixel_values: grid_code.
Record the download in docs/data_log.md (date, version, file name)."""


class LandcoverError(RuntimeError):
    pass


@dataclass(frozen=True)
class ClassRaster:
    """CLC codes on a north-up raster: pixel (r, c) has its NW corner at (x0 + c*res, y0 - r*res)."""

    codes: np.ndarray  # uint16, 0 = no data
    x0: float
    y0: float
    res: float


def decode(values: np.ndarray, pixel_values: str, nodata: float | None = None) -> np.ndarray:
    """Raw raster values -> CLC codes (uint16, 0 = no data)."""
    v = np.asarray(values)
    out = np.zeros(v.shape, dtype=np.uint16)
    if pixel_values == "grid_code":
        known = set(GRID_CODE_TO_CLC) | set(GRID_CODE_NODATA) | ({int(nodata)} if nodata is not None else set())
        seen = set(np.unique(v).tolist())
        unexpected = sorted(x for x in seen - known if x != NODATA)
        if unexpected:
            raise LandcoverError(
                f"unexpected pixel values {unexpected[:10]} for pixel_values=grid_code "
                "(expected 1..44, 48 = nodata). Does the file store CLC codes? Then set "
                "landcover.pixel_values: clc_code in configs/risk.yaml."
            )
        for grid_code, clc in GRID_CODE_TO_CLC.items():
            out[v == grid_code] = clc
    else:
        mask = np.isin(v, list(CLC_CODES))
        out[mask] = v[mask]
    return out


def read_clc(cfg: LandcoverConfig, path: Path, crs: str, pixels: Lattice) -> tuple[ClassRaster, dict]:
    """Read the CORINE raster onto the pixel lattice (nearest neighbour)."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(MISSING_MESSAGE.format(path=path))
    transform = from_origin(pixels.x0, pixels.y0, pixels.cell, pixels.cell)
    with rasterio.open(path) as src:
        info = {
            "file": path.name,
            "crs": str(src.crs),
            "dtype": src.dtypes[0],
            "nodata": src.nodata,
            "res": src.res,
            "size": [src.width, src.height],
        }
        with WarpedVRT(
            src,
            crs=crs,
            transform=transform,
            width=pixels.ncols,
            height=pixels.nrows,
            resampling=Resampling.nearest,
            tolerance=_WARP_TOLERANCE_PX,
            src_nodata=src.nodata,
            nodata=src.nodata if src.nodata is not None else NODATA,
        ) as vrt:
            raw = vrt.read(1)
    codes = decode(raw, cfg.pixel_values, info["nodata"])
    info["share_nodata"] = float((codes == NODATA).mean())
    return ClassRaster(codes, pixels.x0, pixels.y0, pixels.cell), info


def cell_stats(
    clc: ClassRaster, lattice: Lattice, cfg: LandcoverConfig
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per-cell (land_frac, forest_frac, veg_score) from an aligned class raster.

    land_frac = share of all pixels that are land (not sea, not no data).
    forest_frac and veg_score are computed over pixels with data (sea included,
    no data excluded); cells without data get 0.
    """
    b = blocks(clc.codes, lattice)
    has_data = b != NODATA
    n_data = has_data.sum(axis=1)
    land = has_data & ~np.isin(b, cfg.sea_classes)
    land_frac = land.mean(axis=1)

    wild = np.isin(b, cfg.forest_classes)
    lut = np.zeros(max(CLC_CODES) + 1)
    for code, score in cfg.class_scores.items():
        lut[code] = score
    score = lut[b]
    with np.errstate(invalid="ignore", divide="ignore"):
        forest_frac = np.where(n_data > 0, wild.sum(axis=1) / n_data, 0.0)
        veg_score = np.where(n_data > 0, score.sum(axis=1) / n_data, 0.0)
    return land_frac, forest_frac, veg_score


def wildland_fraction_at_points(
    x: np.ndarray, y: np.ndarray, clc: ClassRaster, classes: tuple[int, ...], radius: float
) -> np.ndarray:
    """Share of wildland pixels among the pixels (with data) whose centre is within
    ``radius`` of each point. Points with no such pixel get 0."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.size == 0:
        return np.zeros(0)
    k = math.ceil(radius / clc.res)
    off = np.arange(-k, k + 1)
    dr, dc = np.meshgrid(off, off, indexing="ij")
    dr, dc = dr.ravel(), dc.ravel()
    r0 = np.floor((clc.y0 - y) / clc.res).astype(np.int64)
    c0 = np.floor((x - clc.x0) / clc.res).astype(np.int64)
    rr = r0[:, None] + dr[None, :]
    cc = c0[:, None] + dc[None, :]
    px = clc.x0 + (cc + _CENTRE) * clc.res
    py = clc.y0 - (rr + _CENTRE) * clc.res
    within = np.hypot(px - x[:, None], py - y[:, None]) <= radius
    h, w = clc.codes.shape
    inside = (rr >= 0) & (rr < h) & (cc >= 0) & (cc < w)
    vals = np.zeros(rr.shape, dtype=clc.codes.dtype)
    vals[inside] = clc.codes[rr[inside], cc[inside]]
    valid = within & (vals != NODATA)
    wild = valid & np.isin(vals, classes)
    n_valid = valid.sum(axis=1)
    return np.where(n_valid > 0, wild.sum(axis=1) / np.maximum(n_valid, 1), 0.0)
