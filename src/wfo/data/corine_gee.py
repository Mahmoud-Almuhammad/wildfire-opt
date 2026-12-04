"""CORINE Land Cover 2018 from Google Earth Engine.

    python -m wfo.data.corine_gee --config-dir configs

Downloads the band ``landcover.gee.band`` of the asset ``landcover.gee.asset``
(COPERNICUS/CORINE/V20/100m/2018) in the asset's native projection and pixel
grid (no resampling) for the area the grid build reads: the grid lattice
(province bounds + buffer_bandwidths x KDE bandwidth, rounded out to whole
cells) plus firms.wildland_radius_m. The window is snapped outwards to native
pixels. Requests that Earth Engine rejects as too large are split into four
tiles (recursively, up to gee.max_split_depth) and mosaicked.

Masked pixels are written as 0, which wfo.data.landcover decodes as no data
(i.e. not land). The result goes to ``landcover.path`` with a ``.source.json``
record (asset, version, URLs, date, sha256).

Authentication: run ``earthengine authenticate`` once; the credentials are
stored in the user profile, never in the repository. The Cloud project comes
from ``landcover.gee.project``.
"""

from __future__ import annotations

import argparse
import io
import logging
import math
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from wfo.config import ProjectConfig, default_config_dir, load_all
from wfo.data.download import sha256_of, write_record

log = logging.getLogger("wfo.data.corine_gee")

MASKED_VALUE = 0  # value written for masked pixels; decoded as no data
_HTTP_TIMEOUT_S = 600
_TOO_LARGE_HINTS = ("too large", "must be less than", "exceeds", "request size", "too many pixels")


@dataclass(frozen=True)
class Window:
    """Pixel window in a native grid: columns col0..col0+ncols-1, rows row0..row0+nrows-1."""

    col0: int
    row0: int
    ncols: int
    nrows: int


def required_bounds(province_m, cfg: ProjectConfig) -> tuple[float, float, float, float]:
    """Bounds (grid CRS) that the grid build reads from CORINE: the padded lattice
    plus the wildland radius, so every buffer point has its full 190 m disc."""
    from wfo.grid.build import make_lattice

    xmin, ymin, xmax, ymax = make_lattice(province_m, cfg).bounds
    r = cfg.risk.firms.wildland_radius_m
    return (xmin - r, ymin - r, xmax + r, ymax + r)


def native_window(bounds, bounds_crs: str, native_crs: str, transform) -> Window:
    """Smallest window of native pixels covering ``bounds`` (given in ``bounds_crs``).

    ``transform`` is Earth Engine's crsTransform [sx, shx, x0, shy, sy, y0], north-up
    (shx = shy = 0, sy < 0). The bounds are transformed with densified edges.
    """
    from pyproj import Transformer

    sx, shx, x0, shy, sy, y0 = transform
    if shx != 0 or shy != 0 or sx <= 0 or sy >= 0:
        raise ValueError(f"expected a north-up crsTransform without shear, got {transform}")
    tr = Transformer.from_crs(bounds_crs, native_crs, always_xy=True)
    xmin, ymin, xmax, ymax = tr.transform_bounds(*bounds, densify_pts=101)
    col0 = math.floor((xmin - x0) / sx)
    col1 = math.ceil((xmax - x0) / sx)
    row0 = math.floor((ymax - y0) / sy)
    row1 = math.ceil((ymin - y0) / sy)
    return Window(col0, row0, col1 - col0, row1 - row0)


def window_transform(transform, w: Window) -> list[float]:
    """crsTransform of the window (same pixel grid, origin at the window's NW corner)."""
    sx, shx, x0, shy, sy, y0 = transform
    return [sx, shx, x0 + w.col0 * sx, shy, sy, y0 + w.row0 * sy]


def split_window(w: Window) -> list[Window]:
    """Four sub-windows that tile ``w`` exactly."""
    hc, hr = w.ncols // 2, w.nrows // 2
    parts = [
        Window(w.col0, w.row0, hc, hr),
        Window(w.col0 + hc, w.row0, w.ncols - hc, hr),
        Window(w.col0, w.row0 + hr, hc, w.nrows - hr),
        Window(w.col0 + hc, w.row0 + hr, w.ncols - hc, w.nrows - hr),
    ]
    return [p for p in parts if p.ncols > 0 and p.nrows > 0]


# --------------------------------------------------------------------------
# Earth Engine I/O
# --------------------------------------------------------------------------


def _is_too_large(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(h in msg for h in _TOO_LARGE_HINTS)


def _read_geotiff(content: bytes) -> tuple[np.ndarray, dict]:
    import rasterio

    if content[:2] == b"PK":  # zipped download
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".tif")]
            if len(names) != 1:
                raise RuntimeError(f"expected one .tif in the Earth Engine zip, got {z.namelist()}")
            content = z.read(names[0])
    with rasterio.MemoryFile(content) as mem, mem.open() as src:
        return src.read(1), {"crs": src.crs, "transform": src.transform, "nodata": src.nodata}


def _download_tile(image, crs: str, transform, w: Window, band: str, depth: int, max_depth: int, urls: list):
    """Download one window; split into four on 'too large' errors. Yields (window, array)."""
    import ee
    import requests

    params = {
        "bands": [band],
        "crs": crs,
        "crs_transform": window_transform(transform, w),
        "dimensions": f"{w.ncols}x{w.nrows}",
        "format": "GEO_TIFF",
    }
    try:
        url = image.getDownloadURL(params)
        r = requests.get(url, timeout=_HTTP_TIMEOUT_S)
        if r.status_code != 200:
            raise ee.EEException(f"HTTP {r.status_code}: {r.text[:300]}")
    except ee.EEException as exc:
        if _is_too_large(exc) and depth < max_depth:
            log.info("window %s too large (%s); splitting in four", w, str(exc)[:120])
            for part in split_window(w):
                yield from _download_tile(image, crs, transform, part, band, depth + 1, max_depth, urls)
            return
        raise
    arr, meta = _read_geotiff(r.content)
    expected = window_transform(transform, w)
    got = meta["transform"]
    if arr.shape != (w.nrows, w.ncols) or not np.allclose(
        [got.a, got.b, got.c, got.d, got.e, got.f], expected, atol=1e-6
    ):
        raise RuntimeError(f"tile {w}: got shape {arr.shape} and transform {got}, expected {expected}")
    urls.append(url)
    log.info("tile %s: %d x %d px", w, w.ncols, w.nrows)
    yield w, arr


def download(cfg: ProjectConfig, province_m) -> dict:
    import ee
    import rasterio
    from rasterio.transform import Affine

    g = cfg.risk.landcover.gee
    dest = cfg.path(cfg.risk.landcover.path)
    ee.Initialize(project=g.project)
    image = ee.Image(g.asset).select(g.band)
    proj = image.projection().getInfo()
    native_crs, transform = proj["crs"], list(proj["transform"])
    band_types = image.bandTypes().getInfo()
    log.info("asset %s band %s: %s, crsTransform %s, type %s", g.asset, g.band, native_crs, transform, band_types)
    image = image.unmask(MASKED_VALUE).toUint16()

    bounds = required_bounds(province_m, cfg)
    win = native_window(bounds, cfg.region.crs, native_crs, transform)
    log.info("window %s (%d x %d px of %.0f m)", win, win.ncols, win.nrows, transform[0])

    mosaic = np.full((win.nrows, win.ncols), MASKED_VALUE, dtype=np.uint16)
    urls: list[str] = []
    n_tiles = 0
    for w, arr in _download_tile(image, native_crs, transform, win, g.band, 0, g.max_split_depth, urls):
        r0, c0 = w.row0 - win.row0, w.col0 - win.col0
        mosaic[r0 : r0 + w.nrows, c0 : c0 + w.ncols] = arr
        n_tiles += 1

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    wt = window_transform(transform, win)
    with rasterio.open(
        tmp, "w", driver="GTiff", height=win.nrows, width=win.ncols, count=1, dtype="uint16",
        crs=native_crs, transform=Affine(*wt), nodata=MASKED_VALUE, compress="deflate", tiled=True,
    ) as dst:  # fmt: skip
        dst.write(mosaic, 1)
    tmp.replace(dest)

    values, counts = np.unique(mosaic, return_counts=True)
    record = {
        "source": "Google Earth Engine",
        "asset": g.asset,
        "version": g.version,
        "band": g.band,
        "cloud_project": g.project,
        "native_crs": native_crs,
        "native_crs_transform": transform,
        "band_types": band_types,
        "window": {"col0": win.col0, "row0": win.row0, "ncols": win.ncols, "nrows": win.nrows},
        "file_crs_transform": wt,
        "required_bounds_grid_crs": {"crs": cfg.region.crs, "bounds": list(bounds)},
        "masked_value": MASKED_VALUE,
        "n_tiles": n_tiles,
        "urls": urls,
        "url_note": "temporary signed Earth Engine download URLs; they expire",
        "pixel_value_counts": {str(int(v)): int(c) for v, c in zip(values, counts)},
        "file": dest.name,
        "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": dest.stat().st_size,
        "sha256": sha256_of(dest),
        "licence": "Copernicus Land Monitoring Service data policy (free, full and open access)",
    }
    write_record(dest, record)
    return record


def main(argv: list[str] | None = None) -> int:
    from wfo.data import boundary

    sys.stdout.reconfigure(errors="backslashreplace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="python -m wfo.data.corine_gee", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    args = parser.parse_args(argv)
    cfg = load_all(args.config_dir)
    province_ll, _, _ = boundary.load_admin(cfg.region.boundary, cfg.path(cfg.paths.raw.osm))
    province_m = province_ll.to_crs(cfg.region.crs).geometry.union_all()
    record = download(cfg, province_m)
    print(f"wrote {cfg.path(cfg.risk.landcover.path)} ({record['bytes']} bytes, {record['n_tiles']} tile(s), "
          f"window {record['window']['ncols']} x {record['window']['nrows']} px)")
    print("pixel values:", record["pixel_value_counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
