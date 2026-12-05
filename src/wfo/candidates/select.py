"""Candidate selection rules and thinning (roadmap Phase 3)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from wfo.config import HelibaseCandidatesConfig

HELIBASE_RULES = ("settlement", "road", "elevation", "slope", "land_cover")


def helibase_rules(cells: pd.DataFrame, cfg: HelibaseCandidatesConfig) -> pd.DataFrame:
    """Boolean table (one column per rule, in HELIBASE_RULES order) for the
    columns ``settlement_dist_m``, ``road_dist_m``, ``elevation_m``,
    ``slope_pct`` and ``allowed_frac``. Missing values fail the rule."""
    return pd.DataFrame(
        {
            "settlement": cells["settlement_dist_m"].le(cfg.max_settlement_distance_m),
            "road": cells["road_dist_m"].le(cfg.max_road_distance_m),
            "elevation": cells["elevation_m"].le(cfg.max_elevation_m),
            "slope": cells["slope_pct"].le(cfg.max_slope_pct),
            "land_cover": cells["allowed_frac"].ge(cfg.min_allowed_frac),
        },
        index=cells.index,
    )


def rule_counts(rules: pd.DataFrame) -> pd.DataFrame:
    """Per rule: cells failing it alone, and cells left after applying the rules in order."""
    rows, left = [], np.ones(len(rules), dtype=bool)
    for name in rules.columns:
        ok = rules[name].to_numpy()
        left &= ok
        rows.append({"rule": name, "fail_alone": int((~ok).sum()), "pass_alone": int(ok.sum()),
                     "remaining_cumulative": int(left.sum())})
    out = pd.DataFrame(rows).set_index("rule")
    out.attrs["n_cells"] = len(rules)
    return out


def block_index(x: np.ndarray, y: np.ndarray, block_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Block (column, row) of points for square blocks aligned to multiples of block_m."""
    return np.floor(np.asarray(x) / block_m).astype(np.int64), np.floor(np.asarray(y) / block_m).astype(np.int64)


def _nearest_in_block(x, y, block_m: float, tx: np.ndarray, ty: np.ndarray) -> np.ndarray:
    bx, by = block_index(x, y, block_m)
    d = np.hypot(np.asarray(x) - tx, np.asarray(y) - ty)
    df = pd.DataFrame({"bx": bx, "by": by, "d": d, "i": np.arange(len(d))})
    # smallest distance per block; ties -> lowest index (stable)
    best = df.sort_values(["bx", "by", "d", "i"]).drop_duplicates(["bx", "by"])
    return np.sort(best["i"].to_numpy())


def thin_by_block(x: np.ndarray, y: np.ndarray, block_m: float) -> np.ndarray:
    """Indices of one point per block: the point nearest to the mean of the block's points."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.size == 0:
        return np.zeros(0, dtype=np.int64)
    bx, by = block_index(x, y, block_m)
    g = pd.DataFrame({"bx": bx, "by": by, "x": x, "y": y}).groupby(["bx", "by"])
    tx = g["x"].transform("mean").to_numpy()
    ty = g["y"].transform("mean").to_numpy()
    return _nearest_in_block(x, y, block_m, tx, ty)


def thin_by_spacing(x: np.ndarray, y: np.ndarray, spacing_m: float) -> np.ndarray:
    """Indices of one point per square block of side spacing_m: the point nearest the block centre."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.size == 0:
        return np.zeros(0, dtype=np.int64)
    bx, by = block_index(x, y, spacing_m)
    return _nearest_in_block(x, y, spacing_m, (bx + 0.5) * spacing_m, (by + 0.5) * spacing_m)


def drop_near(x, y, ref_x, ref_y, radius_m: float) -> np.ndarray:
    """Mask of points farther than radius_m from every reference point."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(ref_x) == 0 or x.size == 0:
        return np.ones(x.size, dtype=bool)
    from scipy.spatial import cKDTree

    d, _ = cKDTree(np.column_stack([ref_x, ref_y])).query(np.column_stack([x, y]))
    return d > radius_m


def rank_by_score(score: np.ndarray, top_n: int) -> np.ndarray:
    """Indices of the top_n highest scores, best first (ties: lower index first)."""
    score = np.asarray(score, dtype=float)
    order = np.lexsort((np.arange(score.size), -score))
    return order[:top_n]


def greedy_coverage(V: np.ndarray, w: np.ndarray, n: int, base: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Greedy maximum coverage: repeatedly pick the row of ``V`` (candidates x cells, bool) that adds
    the most weight ``w`` over cells not yet covered. ``base`` (bool per cell) marks cells counted as
    covered from the start (None = empty start). Ties -> lower index. Stops early when no candidate
    adds positive weight.

    Returns (indices in pick order, marginal weight of each pick)."""
    V = np.asarray(V, dtype=bool)
    w = np.asarray(w, dtype=float)
    uncovered = np.ones(V.shape[1], dtype=bool) if base is None else ~np.asarray(base, dtype=bool)
    available = np.ones(V.shape[0], dtype=bool)
    picks, gains = [], []
    Vf = V.astype(float)
    for _ in range(min(n, V.shape[0])):
        gain = Vf @ (w * uncovered)
        gain[~available] = -np.inf
        k = int(np.argmax(gain))  # first maximum = lowest index
        if not gain[k] > 0:
            break
        picks.append(k)
        gains.append(float(gain[k]))
        available[k] = False
        uncovered &= ~V[k]
    return np.asarray(picks, dtype=np.int64), np.asarray(gains, dtype=float)
