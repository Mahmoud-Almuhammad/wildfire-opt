"""Phase 6 sub-region instances: district assignment, contiguity, slicing and resource counts.

A sub-region is a group of districts (region.yaml sub_regions). Its instance is cut out of the reference
instance (phase6.yaml construction): the sub-region's demand cells with w renormalised to sum to 1, the
candidates (and existing facilities) inside it, and the matching rows / columns of the travel-time matrices,
the viewsheds and the per-cell slope and vegetation. Nothing is recomputed.
"""

from __future__ import annotations

import math

import numpy as np

from wfo.model.instance import Instance, make_meta
from wfo.model.problem import ENGINE, HELI, TOWER, TYPES

UNASSIGNED = ""


def points_in_districts(xy: np.ndarray, districts) -> np.ndarray:
    """District name of every point (x, y) in the districts' CRS: the polygon containing the point, or
    UNASSIGNED when no polygon contains it. ``districts`` is a GeoDataFrame with a 'name' column."""
    import shapely

    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    out = np.full(len(xy), UNASSIGNED, dtype=object)
    for name, geom in zip(districts["name"], districts.geometry):
        inside = shapely.contains_xy(geom, xy[:, 0], xy[:, 1]) & (out == UNASSIGNED)
        out[inside] = name
    return out


def nearest_district(xy: np.ndarray, districts) -> tuple[np.ndarray, np.ndarray]:
    """Nearest district polygon (name, distance in CRS units) for every point."""
    import shapely

    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    pts = shapely.points(xy)
    D = np.column_stack([shapely.distance(pts, g) for g in districts.geometry])
    k = np.argmin(D, axis=1) if len(xy) else np.zeros(0, dtype=int)
    return np.asarray(districts["name"], dtype=object)[k], D[np.arange(len(xy)), k]


def adjacency(districts, tolerance: float) -> dict[str, set[str]]:
    """Neighbours of every district: polygons within ``tolerance`` (CRS units) of each other."""
    names = list(districts["name"])
    geoms = list(districts.geometry)
    out = {n: set() for n in names}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if geoms[i].distance(geoms[j]) <= tolerance:
                out[names[i]].add(names[j])
                out[names[j]].add(names[i])
    return out


def components(group: list[str], adj: dict[str, set[str]]) -> list[list[str]]:
    """Connected components of ``group`` in the district adjacency graph restricted to the group."""
    left, comps = set(group), []
    while left:
        start = next(n for n in group if n in left)
        comp, stack = [], [start]
        left.discard(start)
        while stack:
            n = stack.pop()
            comp.append(n)
            for m in sorted(adj[n] & left):
                left.discard(m)
                stack.append(m)
        comps.append(sorted(comp))
    return comps


def slice_instance(inst: Instance, cells: np.ndarray, cand: dict[str, np.ndarray], name: str, source: str,
                   **meta_extra) -> Instance:
    """Sub-instance with the cells and candidates given as boolean masks (``cand`` keyed by heli / engine /
    tower). w is renormalised to sum to 1; every other array is sliced, never recomputed."""
    cells = np.asarray(cells, dtype=bool)
    h, a, t = (np.asarray(cand[k], dtype=bool) for k in TYPES)
    w = inst.w[cells]
    if w.sum() <= 0:
        raise ValueError(f"{name}: the selected cells carry no risk weight")
    meta = make_meta(name, inst.meta["crs"], source, None, parent=inst.meta["name"],
                     w_share_of_parent=float(w.sum()), **meta_extra)
    return Instance(
        w=w / w.sum(), cell_xy=inst.cell_xy[cells],
        T_h=inst.T_h[np.ix_(cells, h)], T_a=inst.T_a[np.ix_(cells, a)], V=inst.V[np.ix_(t, cells)],
        heli_xy=inst.heli_xy[h], engine_xy=inst.engine_xy[a], tower_xy=inst.tower_xy[t],
        cell_id=inst.cell_id[cells], heli_id=inst.heli_id[h], engine_id=inst.engine_id[a], tower_id=inst.tower_id[t],
        heli_existing=inst.heli_existing[h], engine_existing=inst.engine_existing[a],
        tower_existing=inst.tower_existing[t],
        cell_slope_deg=None if inst.cell_slope_deg is None else inst.cell_slope_deg[cells],
        cell_veg_score=None if inst.cell_veg_score is None else inst.cell_veg_score[cells],
        meta=meta,
    )


def round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def count_anchors(kinds: dict[str, str], existing: dict[str, int], ref_K: dict[str, int], share: float) -> dict[str, float]:
    """Anchor of each type's count: 'existing' = the sub-region's existing sites, 'reference_share' = the reference
    K x the sub-region's share of total w (unrounded)."""
    out = {}
    for t, kind in kinds.items():
        if kind == "existing":
            out[t] = float(existing[t])
        elif kind == "reference_share":
            out[t] = ref_K[t] * share
        else:
            raise ValueError(f"unknown count anchor {kind!r} for {t}")
    return out


def scale_counts(anchor: dict[str, float], factors: dict[str, dict[str, float]], n_cand: dict[str, int],
                 minimum: int = 1) -> tuple[dict[str, dict[str, int]], list[dict]]:
    """K per level and type: round_half_up(factor[level][type] x anchor[type]), at least ``minimum``, at most the
    number of candidates. Consecutive levels (in the order given) whose factors differ but whose K end up equal are
    separated by 1: first upwards (the higher level is raised), then, where that exceeds the candidates, downwards
    (the lower level is lowered). Levels with equal factors keep equal K. Returns ({level: {type: K}}, adjustments)
    where every adjustment records the raw and rounded value, the final value and the reason."""
    names = list(factors)
    out = {lv: {} for lv in names}
    notes = []
    for t in TYPES:
        cap = n_cand[t]
        raw = {lv: factors[lv][t] * anchor[t] for lv in names}
        rounded = {lv: round_half_up(raw[lv]) for lv in names}
        K = {lv: min(max(rounded[lv], minimum), cap) for lv in names}
        for lv in names:
            if K[lv] != rounded[lv]:
                notes.append({"type": t, "level": lv, "raw": raw[lv], "rounded": rounded[lv], "set_to": K[lv],
                              "reason": f"minimum {minimum}" if rounded[lv] < minimum else f"only {cap} candidates"})
        clipped = dict(K)
        gap = {(lo, hi): 1 if factors[hi][t] > factors[lo][t] else 0 for lo, hi in zip(names, names[1:])}
        for lo, hi in zip(names, names[1:]):            # upwards
            K[hi] = min(max(K[hi], K[lo] + gap[lo, hi]), cap)
        for lo, hi in reversed(list(zip(names, names[1:]))):  # downwards (pairs from the top)
            K[lo] = min(K[lo], K[hi] - gap[lo, hi])
        if K[names[0]] < minimum:
            raise ValueError(f"{t}: the levels do not fit between {minimum} and {cap} candidates")
        for lv in names:
            if K[lv] != clipped[lv]:
                notes.append({"type": t, "level": lv, "raw": raw[lv], "rounded": rounded[lv], "set_to": K[lv],
                              "reason": "raised by 1 to separate it from the level below" if K[lv] > clipped[lv]
                              else "lowered to separate it from the level above (candidate limit)"})
        for lv in names:
            out[lv][t] = K[lv]
    return out, notes


def max_tower_coverage(inst: Instance, k: int) -> float:
    """Coverage (share of w) reached by the greedy max-coverage choice of k towers: a lower bound on the best
    coverage any k towers can reach (diagnostic for the tower constraint; no objective is evaluated)."""
    V = np.asarray(inst.V, dtype=bool)
    seen = np.zeros(inst.n_cells, dtype=bool)
    chosen = []
    for _ in range(min(k, inst.n_tower)):
        gain = (V & ~seen) @ inst.w
        gain[chosen] = -1.0
        j = int(np.argmax(gain))
        chosen.append(j)
        seen |= V[j]
    return float(inst.w[seen].sum())


def max_tower_coverage_exact(inst: Instance, k: int, max_sets: int) -> float | None:
    """Exact maximum coverage (share of w) of any k towers, by enumerating all k-subsets (cells with the same
    visibility pattern are merged first). None when there are more than ``max_sets`` subsets."""
    from itertools import combinations

    n = inst.n_tower
    k = min(k, n)
    if math.comb(n, k) > max_sets:
        return None
    V = np.asarray(inst.V, dtype=bool)
    seen_any = V.any(axis=0)
    patterns, inv = np.unique(V[:, seen_any].T, axis=0, return_inverse=True)
    w = np.bincount(inv.ravel(), weights=inst.w[seen_any], minlength=len(patterns))
    P = patterns.T  # (n_tower, n_patterns)
    best, chunk = 0.0, []
    for combo in combinations(range(n), k):
        chunk.append(combo)
        if len(chunk) == 20000:
            best = max(best, float((P[np.array(chunk)].any(axis=1) @ w).max()))
            chunk = []
    if chunk:
        best = max(best, float((P[np.array(chunk)].any(axis=1) @ w).max()))
    return best


__all__ = ["max_tower_coverage_exact","UNASSIGNED", "points_in_districts", "nearest_district", "adjacency", "components", "slice_instance",
           "round_half_up", "scale_counts", "max_tower_coverage", "HELI", "ENGINE", "TOWER"]
