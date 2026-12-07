"""Normalisation, scalarisation, hypervolume and budget split (roadmap §2 item 3, Phase 5).

Objectives are (f1, f2), both minimised. Per scenario, fixed bounds (ideal, nadir) map them to
f_n = (f - ideal) / (nadir - ideal); HV is measured in that space from the reference point (1.1, 1.1).
"""

from __future__ import annotations

import numpy as np


def normalise(F: np.ndarray, ideal, nadir) -> np.ndarray:
    F = np.asarray(F, dtype=float).reshape(-1, 2)
    ideal, nadir = np.asarray(ideal, dtype=float), np.asarray(nadir, dtype=float)
    return (F - ideal) / (nadir - ideal)


def weight_vectors(M: int) -> np.ndarray:
    """(M, 2) weights (lambda, 1 - lambda), lambda evenly spaced in [0, 1] including both extremes."""
    if M < 2:
        raise ValueError(f"need at least 2 weight vectors, got {M}")
    lam = np.linspace(0.0, 1.0, M)
    return np.column_stack([lam, 1.0 - lam])


def scalarise(Fn: np.ndarray, weights) -> np.ndarray:
    """Weighted sum of normalised objectives: Fn (n, 2) @ weights (2,) or (m, 2) -> (n,) or (n, m)."""
    W = np.asarray(weights, dtype=float)
    return np.asarray(Fn, dtype=float).reshape(-1, 2) @ (W if W.ndim == 1 else W.T)


def split_budget(B: int, M: int) -> list[int]:
    """B evaluations over M sub-runs: B // M each, the first B % M get one more (sums to B)."""
    if B < 0 or M < 1:
        raise ValueError(f"invalid budget split B={B}, M={M}")
    base, extra = divmod(B, M)
    return [base + (1 if m < extra else 0) for m in range(M)]


def hv2d(Fn: np.ndarray, ref=(1.1, 1.1)) -> float:
    """Exact hypervolume (area) dominated by the points Fn (n, 2) and bounded by ``ref`` (minimisation).
    Points not strictly better than ref in both objectives add nothing."""
    P = np.asarray(Fn, dtype=float).reshape(-1, 2)
    r = np.asarray(ref, dtype=float)
    P = P[np.all(P < r, axis=1)]
    if len(P) == 0:
        return 0.0
    P = P[np.lexsort((P[:, 1], P[:, 0]))]
    area, best2 = 0.0, r[1]
    for x, y in P:  # sweep in increasing f1: each point adds the strip below the best f2 so far
        if y < best2:
            area += (r[0] - x) * (best2 - y)
            best2 = y
    return float(area)


def spread(Fn: np.ndarray) -> np.ndarray:
    """Per objective: max - min over the points (normalised units); zeros for fewer than 2 points."""
    P = np.asarray(Fn, dtype=float).reshape(-1, 2)
    if len(P) < 2:
        return np.zeros(2)
    return P.max(axis=0) - P.min(axis=0)
