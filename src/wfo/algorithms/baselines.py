"""Reference methods (roadmap Phase 4): random search, greedy, existing-anchored greedy.

Every evaluation goes through the Problem (and its counter). Results are plain
dicts that can be written to JSON.
"""

from __future__ import annotations

import time

import numpy as np

from wfo.model.problem import ENGINE, HELI, TOWER, TYPES, Evaluation, EvaluationCounter, Problem

RANDOM_BATCH = 500  # random-search batch size (memory/speed only; results do not depend on it)
# Greedy tie tolerance (np.isclose semantics): f1 values within GREEDY_TIE_ATOL + GREEDY_TIE_RTOL x |best| of the best
# are ties, so float noise (the same sum in another order differs by ~1e-16) cannot decide a step (2026-12-18).
GREEDY_TIE_RTOL = 1e-12
GREEDY_TIE_ATOL = 1e-12


def nondominated_2d(F: np.ndarray) -> np.ndarray:
    """Indices of the non-dominated rows of an (n, 2) minimisation matrix (duplicates: the first kept),
    sorted by the first objective."""
    F = np.asarray(F, dtype=float)
    if len(F) == 0:
        return np.zeros(0, dtype=np.int64)
    order = np.lexsort((np.arange(len(F)), F[:, 1], F[:, 0]))
    keep, best2 = [], np.inf
    for i in order:
        if F[i, 1] < best2:
            keep.append(i)
            best2 = F[i, 1]
    return np.asarray(keep, dtype=np.int64)


def _selection_record(sel: dict) -> dict:
    return {t: [int(v) for v in sel[t]] for t in TYPES}


def _front(problem: Problem, sel, ev, objectives) -> list[dict]:
    """Feasible non-dominated solutions for ``objectives`` (distinct selections only)."""
    feas = np.flatnonzero(ev.feasible)
    if feas.size == 0:
        return []
    nd = feas[nondominated_2d(ev.F(objectives)[feas])]
    out, seen = [], set()
    for k in nd:
        key = sel.key(k)
        if key in seen:
            continue
        seen.add(key)
        out.append({**ev.as_dict(k), "selection": sel.row(k)})
    return out


def random_search(problem: Problem, budget: int, seed: int) -> dict:
    """Uniform random keys until ``budget`` evaluations are used. Keeps the best feasible solution by f1
    and the feasible non-dominated sets for (f1, f2) and (f1, f2_alt). Replaces ``problem.counter`` with a
    fresh counter holding the budget (mode 'stop'), so exactly ``budget`` evaluations are made."""
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    problem.counter = EvaluationCounter(budget=budget, on_exhausted="stop")
    X_all, evs = [], []
    while not problem.counter.exhausted:
        X = rng.random((min(RANDOM_BATCH, problem.counter.remaining), problem.n_var))
        evs.append(problem.evaluate(X))
        X_all.append(X)
    ev = Evaluation.concat(evs)
    X = np.vstack(X_all)
    sel = problem.decode(X)
    feas = np.flatnonzero(ev.feasible)
    best = None
    if feas.size:
        k = feas[np.lexsort((feas, ev.f1[feas]))[0]]
        best = {**ev.as_dict(k), "selection": sel.row(k)}
    return {
        "method": "random_search", "seed": seed, "budget": budget,
        "evaluations": problem.counter.n_evaluations,
        "n_feasible": int(feas.size), "feasible_share": float(feas.size / len(ev)),
        "best_feasible_f1": best,
        "best_any_f1": {**ev.as_dict(int(np.argmin(ev.f1))), "selection": sel.row(int(np.argmin(ev.f1)))},
        "front_f1_f2": _front(problem, sel, ev, ("f1", "f2")),
        "front_f1_f2_alt": _front(problem, sel, ev, ("f1", "f2_alt")),
        "time_s": time.perf_counter() - t0,
    }


def greedy(problem: Problem, start: dict | None = None, method: str = "greedy") -> dict:
    """Start from ``start`` (index lists per type; default empty) and repeatedly add the candidate, of any
    type with remaining capacity, that gives the lowest f1. Ties (f1 within GREEDY_TIE_ATOL + GREEDY_TIE_RTOL x
    |lowest f1|, np.isclose) -> lowest global index (heli, engine, tower order). The tower constraint is only
    checked at the end (no repair)."""
    t0 = time.perf_counter()
    n0 = problem.counter.n_evaluations
    sel = {t: list(start.get(t, [])) if start else [] for t in TYPES}
    steps = []
    while any(len(sel[t]) < problem.K[t] for t in TYPES):
        scores = problem.addition_f1(sel[HELI], sel[ENGINE], sel[TOWER])
        if not scores:  # budget too small for another step ('stop' mode)
            break
        types = np.concatenate([[t] * len(c) for t, c, _ in scores])
        cand = np.concatenate([c for _, c, _ in scores])
        f1 = np.concatenate([f for _, _, f in scores])
        gidx = np.array([problem.offset[t] for t in types]) + cand
        tied = np.flatnonzero(np.isclose(f1, f1.min(), rtol=GREEDY_TIE_RTOL, atol=GREEDY_TIE_ATOL))
        k = tied[np.argmin(gidx[tied])]
        sel[str(types[k])].append(int(cand[k]))
        steps.append({"type": str(types[k]), "index": int(cand[k]), "f1": float(f1[k])})
    ev = problem.evaluate_selection(sel[HELI], sel[ENGINE], sel[TOWER])
    complete = all(len(sel[t]) == problem.K[t] for t in TYPES)
    return {
        "method": method, "start": _selection_record(start or {t: [] for t in TYPES}),
        "complete": complete, **(ev.as_dict(0) if len(ev) else {}),
        "selection": _selection_record({t: sorted(v) for t, v in sel.items()}),
        "steps": steps, "evaluations": problem.counter.n_evaluations - n0,
        "time_s": time.perf_counter() - t0,
    }


def existing_anchored(problem: Problem) -> dict:
    """Existing helibases and towers fixed (and existing engines, if any), the rest chosen greedily.
    Fails if a type has more existing sites than K."""
    inst = problem.instance
    start = {HELI: np.flatnonzero(inst.heli_existing).tolist(), ENGINE: np.flatnonzero(inst.engine_existing).tolist(),
             TOWER: np.flatnonzero(inst.tower_existing).tolist()}
    for t in TYPES:
        if len(start[t]) > problem.K[t]:
            raise ValueError(f"{len(start[t])} existing {t} sites but K = {problem.K[t]}")
    return greedy(problem, start=start, method="existing_anchored")
