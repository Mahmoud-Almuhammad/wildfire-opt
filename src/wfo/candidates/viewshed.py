"""Tower visibility (roadmap Phase 3).

A viewshed is computed with GDAL (``osgeo.gdal.ViewshedGenerate``) on the
30 m DEM for each tower location: observer ``tower.observer_height_m`` above
the ground, target ``tower.target_height_m`` above the ground (smoke column),
range ``tower.max_distance_m``, earth curvature with refraction coefficient
``tower.curvature_coeff``. Pixels beyond the range count as not visible.

Cell visibility: the share of a cell's DEM pixels (pixel centre in the cell,
DEM value present) that are visible; V[k, i] = share >= tower.min_visible_frac.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from wfo.config import TowerConfig
from wfo.grid.build_grid import Lattice

VISIBLE = 255  # value GDAL writes for visible pixels
_CENTRE = 0.5


@dataclass(frozen=True)
class Dem:
    """North-up DEM: pixel (r, c) has its NW corner at (x0 + c*res, y0 - r*res)."""

    values: np.ndarray  # float32, NaN = no data
    x0: float
    y0: float
    res: float
    crs: str

    @property
    def valid(self) -> np.ndarray:
        return ~np.isnan(self.values)

    def pixel_of(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        r = np.floor((self.y0 - np.asarray(y)) / self.res).astype(np.int64)
        c = np.floor((np.asarray(x) - self.x0) / self.res).astype(np.int64)
        return r, c

    def centre_of(self, r, c) -> tuple[np.ndarray, np.ndarray]:
        return self.x0 + (np.asarray(c) + _CENTRE) * self.res, self.y0 - (np.asarray(r) + _CENTRE) * self.res


def pixel_cells(x0: float, y0: float, res: float, shape: tuple[int, int], lattice: Lattice):
    """Lattice cell id of each pixel centre of a north-up raster (-1 outside)."""
    h, w = shape
    col = np.floor((x0 + (np.arange(w) + _CENTRE) * res - lattice.x0) / lattice.cell).astype(np.int64)
    row = np.floor((lattice.y0 - (y0 - (np.arange(h) + _CENTRE) * res)) / lattice.cell).astype(np.int64)
    ok_c = (col >= 0) & (col < lattice.ncols)
    ok_r = (row >= 0) & (row < lattice.nrows)
    ids = row[:, None] * lattice.ncols + col[None, :]
    return np.where(ok_r[:, None] & ok_c[None, :], ids, -1)


def cell_pixel_counts(dem: Dem, lattice: Lattice) -> np.ndarray:
    """Valid DEM pixels per lattice cell (length lattice.n)."""
    counts = np.zeros(lattice.n, dtype=np.int64)
    rows_per_block = 512  # keeps the id array small; I/O tuning only
    for r0 in range(0, dem.values.shape[0], rows_per_block):
        block = dem.values[r0 : r0 + rows_per_block]
        ids = pixel_cells(dem.x0, dem.y0 - r0 * dem.res, dem.res, block.shape, lattice)
        ok = (ids >= 0) & ~np.isnan(block)
        counts += np.bincount(ids[ok], minlength=lattice.n)
    return counts


def visible_fraction(
    visible: np.ndarray, x0: float, y0: float, res: float, lattice: Lattice, total: np.ndarray
) -> np.ndarray:
    """Share of each cell's pixels that are visible (length lattice.n).

    ``visible`` is a boolean window (north-up, NW corner x0, y0) that must
    already exclude no-data pixels; ``total`` is :func:`cell_pixel_counts`.
    """
    r, c = np.nonzero(visible)
    if r.size == 0:
        return np.zeros(lattice.n)
    px = x0 + (c + _CENTRE) * res
    py = y0 - (r + _CENTRE) * res
    ids, inside = lattice.locate(px, py)
    seen = np.bincount(ids[inside], minlength=lattice.n)
    if np.any(seen > total):
        raise ValueError("more visible pixels than valid pixels in a cell; is the window aligned with the DEM?")
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(total > 0, seen / np.maximum(total, 1), 0.0)


class Viewshed:
    """GDAL viewsheds on one in-memory DEM (no data filled with ``fill_value``)."""

    def __init__(self, dem: Dem, cfg: TowerConfig, fill_value: float = 0.0):
        from osgeo import gdal, osr

        gdal.UseExceptions()
        self.dem, self.cfg = dem, cfg
        h, w = dem.values.shape
        drv = gdal.GetDriverByName("MEM")
        self._ds = drv.Create("", w, h, 1, gdal.GDT_Float32)
        self._ds.SetGeoTransform((dem.x0, dem.res, 0.0, dem.y0, 0.0, -dem.res))
        srs = osr.SpatialReference()
        srs.SetFromUserInput(dem.crs)
        self._ds.SetProjection(srs.ExportToWkt())
        self._band = self._ds.GetRasterBand(1)
        self._band.WriteArray(np.where(np.isnan(dem.values), fill_value, dem.values).astype(np.float32))
        self._valid = dem.valid

    def window(self, x: float, y: float) -> tuple[np.ndarray, float, float]:
        """(visible mask without no-data pixels, x0, y0) of the window GDAL returns."""
        from osgeo import gdal

        c = self.cfg
        out = gdal.ViewshedGenerate(
            self._band, "MEM", "", [], float(x), float(y), c.observer_height_m, c.target_height_m,
            VISIBLE, 0, 0, 0, c.curvature_coeff, gdal.GVM_Edge, c.max_distance_m,
        )  # fmt: skip
        gt = out.GetGeoTransform()
        vis = out.GetRasterBand(1).ReadAsArray() == VISIBLE
        out = None
        res = self.dem.res
        if not (np.isclose(gt[1], res) and np.isclose(gt[5], -res)):
            raise RuntimeError(f"viewshed resolution {gt[1]}, {gt[5]} differs from the DEM ({res})")
        c0 = round((gt[0] - self.dem.x0) / res)
        r0 = round((self.dem.y0 - gt[3]) / res)
        h, w = vis.shape
        vis &= self._valid[r0 : r0 + h, c0 : c0 + w]
        return vis, self.dem.x0 + c0 * res, self.dem.y0 - r0 * res

    def cell_fraction(self, x: float, y: float, lattice: Lattice, total: np.ndarray) -> np.ndarray:
        vis, x0, y0 = self.window(x, y)
        return visible_fraction(vis, x0, y0, self.dem.res, lattice, total)


def local_maxima(z: np.ndarray, window_px: int) -> tuple[np.ndarray, np.ndarray]:
    """(rows, cols) of local maxima: the highest value in the square window of
    ``window_px`` pixels around it and higher than the window's lowest value
    (flat areas are not peaks). A flat-topped peak yields one pixel (the first
    of its connected plateau in raster order). NaN is ignored."""
    from scipy import ndimage

    a = np.where(np.isnan(z), -np.inf, z)
    mx = ndimage.maximum_filter(a, size=window_px, mode="constant", cval=-np.inf)
    mn = ndimage.minimum_filter(np.where(np.isnan(z), np.inf, z), size=window_px, mode="nearest")
    peak = (a == mx) & (a > mn) & np.isfinite(a)
    labels, n = ndimage.label(peak, structure=np.ones((3, 3), dtype=bool))
    if n == 0:
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
    r, c = np.nonzero(labels)
    _, first = np.unique(labels[r, c], return_index=True)
    return r[first], c[first]
