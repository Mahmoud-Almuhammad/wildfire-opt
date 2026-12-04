"""Square grid lattice aligned to multiples of the cell size, and raster aggregation.

Conventions (north-up, as in GeoTIFFs):

* ``x0`` is the west edge and ``y0`` the north edge of the lattice; both are
  multiples of the cell size.
* row 0 is the northern-most row; ``cell_id = row * ncols + col``.
* a point on a cell edge belongs to the cell east of / south of that edge.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import shapely

_CENTRE = 0.5  # pixel/cell centre offset in index units


@dataclass(frozen=True)
class Lattice:
    x0: float
    y0: float
    cell: float
    nrows: int
    ncols: int

    @classmethod
    def from_bounds(cls, bounds: tuple[float, float, float, float], cell: float, pad: float = 0.0) -> "Lattice":
        """Smallest aligned lattice covering ``bounds`` (minx, miny, maxx, maxy) grown by ``pad``."""
        minx, miny, maxx, maxy = bounds
        x0 = math.floor((minx - pad) / cell) * cell
        y_min = math.floor((miny - pad) / cell) * cell
        x1 = math.ceil((maxx + pad) / cell) * cell
        y0 = math.ceil((maxy + pad) / cell) * cell
        return cls(x0=x0, y0=y0, cell=cell, nrows=round((y0 - y_min) / cell), ncols=round((x1 - x0) / cell))

    @property
    def n(self) -> int:
        return self.nrows * self.ncols

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return (self.x0, self.y0 - self.nrows * self.cell, self.x0 + self.ncols * self.cell, self.y0)

    def subdivide(self, factor: int) -> "Lattice":
        """Finer lattice with the same extent (e.g. 100 m pixels inside 1 km cells)."""
        return Lattice(self.x0, self.y0, self.cell / factor, self.nrows * factor, self.ncols * factor)

    def rows_cols(self, ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        ids = np.asarray(ids)
        return ids // self.ncols, ids % self.ncols

    def centres(self, ids: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Cell-centre coordinates for ``ids`` (all cells, row-major, if None)."""
        ids = np.arange(self.n) if ids is None else np.asarray(ids)
        r, c = self.rows_cols(ids)
        return self.x0 + (c + _CENTRE) * self.cell, self.y0 - (r + _CENTRE) * self.cell

    def polygons(self, ids: np.ndarray) -> np.ndarray:
        r, c = self.rows_cols(ids)
        xmin = self.x0 + c * self.cell
        ymax = self.y0 - r * self.cell
        return shapely.box(xmin, ymax - self.cell, xmin + self.cell, ymax)

    def locate(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(cell id, inside mask) for points; ids of outside points are -1."""
        col = np.floor((np.asarray(x) - self.x0) / self.cell).astype(np.int64)
        row = np.floor((self.y0 - np.asarray(y)) / self.cell).astype(np.int64)
        inside = (col >= 0) & (col < self.ncols) & (row >= 0) & (row < self.nrows)
        return np.where(inside, row * self.ncols + col, -1), inside

    def count_points(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Number of points per cell (length n)."""
        ids, inside = self.locate(x, y)
        return np.bincount(ids[inside], minlength=self.n)


def blocks(data: np.ndarray, lattice: Lattice) -> np.ndarray:
    """View a raster aligned to ``lattice`` (an integer number of pixels per cell)
    as (n_cells, pixels_per_cell)."""
    h, w = data.shape
    fy, fx = h // lattice.nrows, w // lattice.ncols
    if fy * lattice.nrows != h or fx * lattice.ncols != w:
        raise ValueError(f"raster {data.shape} is not an integer subdivision of the lattice ({lattice.nrows}, {lattice.ncols})")
    b = data.reshape(lattice.nrows, fy, lattice.ncols, fx).swapaxes(1, 2)
    return b.reshape(lattice.n, fy * fx)


def aggregate_by_centre(
    values: np.ndarray, x0: float, y0: float, res: float, lattice: Lattice
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per-cell (mean, max, valid count) of a north-up raster, assigning each
    pixel to the cell that contains its centre. NaN pixels are ignored; cells
    without valid pixels get NaN."""
    h, w = values.shape
    col_cell = np.floor((x0 + (np.arange(w) + _CENTRE) * res - lattice.x0) / lattice.cell).astype(np.int64)
    row_cell = np.floor((lattice.y0 - (y0 - (np.arange(h) + _CENTRE) * res)) / lattice.cell).astype(np.int64)
    ok_c = (col_cell >= 0) & (col_cell < lattice.ncols)
    total = np.zeros(lattice.n)
    count = np.zeros(lattice.n, dtype=np.int64)
    vmax = np.full(lattice.n, -np.inf)
    for i in range(h):  # row by row keeps memory flat for large rasters
        rc = row_cell[i]
        if rc < 0 or rc >= lattice.nrows:
            continue
        v = values[i]
        ok = ok_c & ~np.isnan(v)
        ids = rc * lattice.ncols + col_cell[ok]
        vals = v[ok].astype(np.float64)
        total += np.bincount(ids, weights=vals, minlength=lattice.n)
        count += np.bincount(ids, minlength=lattice.n)
        np.maximum.at(vmax, ids, vals)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(count > 0, total / count, np.nan)
    vmax = np.where(count > 0, vmax, np.nan)
    return mean, vmax, count
