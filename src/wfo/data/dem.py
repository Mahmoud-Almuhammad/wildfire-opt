"""Copernicus DEM GLO-30 tiles, reprojection and slope (Horn method).

Tiles are 1 x 1 degree COGs in the public bucket ``copernicus-dem-30m``. A
tile that is entirely sea does not exist (HTTP 404) and is skipped.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np

from wfo.config import DemConfig, DownloadConfig
from wfo.data.download import NotFoundError, fetch

log = logging.getLogger(__name__)

_TILE_FMT = "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM"
_SLOPE_CHUNK_ROWS = 1024  # rows per block when computing slope (memory tuning only)


def tile_name(lat: int, lon: int) -> str:
    """Name of the 1-degree tile whose south-west corner is (lat, lon)."""
    return _TILE_FMT.format(ns="N" if lat >= 0 else "S", lat=abs(lat), ew="E" if lon >= 0 else "W", lon=abs(lon))


def tiles_for_bounds(west: float, south: float, east: float, north: float) -> list[str]:
    """Tiles covering a lon/lat bounding box."""
    lats = range(math.floor(south), math.ceil(north))
    lons = range(math.floor(west), math.ceil(east))
    return [tile_name(lat, lon) for lat in lats for lon in lons]


def download_tiles(
    names: list[str], cfg: DemConfig, raw_dir: Path, dl: DownloadConfig, *, refresh=False, offline=False
) -> tuple[list[Path], list[dict], list[str]]:
    """Fetch tiles; returns (paths, records, names missing on the server)."""
    paths, records, missing = [], [], []
    for name in names:
        dest = Path(raw_dir) / f"{name}.tif"
        try:
            records.append(fetch(cfg.url_template.format(name=name), dest, dl, refresh=refresh, offline=offline))
            paths.append(dest)
        except NotFoundError:
            log.info("DEM tile %s does not exist (sea); skipped", name)
            missing.append(name)
    return paths, records, missing


def warp_to_grid(paths: list[Path], crs: str, bounds: tuple[float, float, float, float], res: float, resampling: str):
    """Mosaic + reproject tiles onto a north-up grid with the given bounds (metres).

    Returns a float32 array (NaN where no tile covers the grid).
    """
    from osgeo import gdal

    gdal.UseExceptions()
    xmin, ymin, xmax, ymax = bounds
    ds = gdal.Warp(
        "",
        [str(p) for p in paths],
        format="MEM",
        dstSRS=crs,
        outputBounds=(xmin, ymin, xmax, ymax),
        xRes=res,
        yRes=res,
        resampleAlg=resampling,
        outputType=gdal.GDT_Float32,
        dstNodata=float("nan"),
        multithread=True,
    )
    arr = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    ds = None
    return arr


def slope_horn(z: np.ndarray, res_x: float, res_y: float) -> np.ndarray:
    """Slope in degrees by Horn's (1981) 3x3 method; edge pixels are NaN.

    Rows run north to south (row 0 = north), as in a north-up raster.
    """
    z = np.asarray(z, dtype=np.float64)
    out = np.full(z.shape, np.nan)
    if z.shape[0] < 3 or z.shape[1] < 3:
        return out
    a, b, c = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    d, f = z[1:-1, :-2], z[1:-1, 2:]
    g, h, i = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * res_x)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * res_y)
    out[1:-1, 1:-1] = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    return out


def slope_horn_chunked(z: np.ndarray, res: float, chunk_rows: int = _SLOPE_CHUNK_ROWS) -> np.ndarray:
    """Same as :func:`slope_horn` but in row blocks with a one-row halo (less memory)."""
    n = z.shape[0]
    out = np.full(z.shape, np.nan, dtype=np.float32)
    for start in range(0, n, chunk_rows):
        lo, hi = max(start - 1, 0), min(start + chunk_rows + 1, n)
        block = slope_horn(z[lo:hi], res, res)
        out[start : min(start + chunk_rows, n)] = block[start - lo : start - lo + min(chunk_rows, n - start)]
    # the global first/last rows have no neighbour above/below
    out[0, :] = np.nan
    out[-1, :] = np.nan
    return out
