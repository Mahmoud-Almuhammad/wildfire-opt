"""Fire density (Gaussian KDE) and risk weights.

w_i = a*density_n + b*slope_n + c*veg_n, where each component is min-max
normalised over demand cells; w = 0 off demand cells and sums to 1 over them.
"""

from __future__ import annotations

import logging
import math

import numpy as np

from wfo.units import M_PER_KM

log = logging.getLogger(__name__)

_TARGET_CHUNK = 512  # targets per block in the KDE sum (memory tuning only)
M2_PER_KM2 = M_PER_KM**2


def kde_gaussian(
    px: np.ndarray, py: np.ndarray, tx: np.ndarray, ty: np.ndarray, bandwidth_m: float
) -> np.ndarray:
    """Gaussian kernel density of points (px, py) at targets (tx, ty).

    density(t) = sum_j exp(-|t - p_j|^2 / (2 h^2)) / (2 pi h^2), in points per km^2.
    Each point's kernel integrates to 1, so the density integrates to the
    number of points (exact sum, no truncation).
    """
    px, py = np.asarray(px, float), np.asarray(py, float)
    tx, ty = np.asarray(tx, float), np.asarray(ty, float)
    out = np.zeros(tx.shape)
    if px.size == 0:
        return out
    h2 = bandwidth_m**2
    norm = M2_PER_KM2 / (2 * math.pi * h2)
    for s in range(0, tx.size, _TARGET_CHUNK):
        dx = tx[s : s + _TARGET_CHUNK, None] - px[None, :]
        dy = ty[s : s + _TARGET_CHUNK, None] - py[None, :]
        out[s : s + _TARGET_CHUNK] = np.exp(-(dx * dx + dy * dy) / (2 * h2)).sum(axis=1) * norm
    return out


def minmax_over(values: np.ndarray, mask: np.ndarray, name: str = "component") -> np.ndarray:
    """Min-max scale ``values`` using only cells in ``mask``; 0 outside the mask.

    A component that is constant over the mask carries no information and becomes 0.
    """
    values = np.asarray(values, float)
    out = np.zeros(values.shape)
    v = values[mask]
    if v.size == 0:
        return out
    if np.isnan(v).any():
        raise ValueError(f"{name}: {int(np.isnan(v).sum())} demand cells have no value (NaN)")
    lo, hi = v.min(), v.max()
    if hi == lo:
        log.warning("%s is constant over demand cells; its normalised value is 0", name)
        return out
    out[mask] = (v - lo) / (hi - lo)
    return out


def risk_weights(
    density: np.ndarray,
    slope: np.ndarray,
    veg: np.ndarray,
    demand: np.ndarray,
    a: float,
    b: float,
    c: float,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Risk weights (sum 1 over demand cells, 0 elsewhere) and the normalised components."""
    demand = np.asarray(demand, bool)
    if not demand.any():
        raise ValueError("no demand cells: cannot build risk weights")
    comps = {
        "density_n": minmax_over(density, demand, "fire_density"),
        "slope_n": minmax_over(slope, demand, "slope"),
        "veg_n": minmax_over(veg, demand, "veg_score"),
    }
    raw = a * comps["density_n"] + b * comps["slope_n"] + c * comps["veg_n"]
    total = raw[demand].sum()
    if total <= 0:
        raise ValueError("risk is zero on every demand cell")
    w = np.where(demand, raw / total, 0.0)
    return w, comps
