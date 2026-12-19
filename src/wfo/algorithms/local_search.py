"""Swap-based local search for the f1 objective (review 2026-12-14; docs/review.md, item Y2).

The problem is close to a p-median problem with a coverage-dependent detection delay. For p-median the
standard strong heuristic is greedy construction followed by vertex substitution (Teitz & Bart 1968,
Oper. Res. 16(5):955-961): replace one selected site by one unselected site of the same type while this
improves the objective. Here a move swaps one selected candidate of a type for one unselected candidate of
the same type, so the counts K_h, K_a, K_t always hold.

Moves are compared with Deb's feasibility rules on (f1, violation), as in GA, PSO and NSGA-II, so an
infeasible start (tower coverage below c) is first driven towards feasibility.

Every neighbour is evaluated through ``Problem.evaluate`` and therefore counted (and seen by the problem's
observers, e.g. an external archive). Nothing here changes the model or the pre-registered Phase 6 runs; the
functions are new reference methods for a review comparison.

* ``swap_local_search``  best-improvement swaps from a given selection until no move improves f1 or the
  counter's budget is used up.
* ``greedy_swap``        greedy (baselines.greedy) followed by swap_local_search.
* ``multistart_swap``    equal-budget variant: greedy + swaps first, then random starts + swaps until
  ``budget`` evaluations are used; the best solution by Deb's rules is kept.
"""

from __future__ import annotations

import time

import numpy as np

from wfo.algorithms import baselines
from wfo.algorithms.deb import deb_better
from wfo.model.problem import ENGINE, HELI, TOWER, TYPES, EvaluationCounter, Problem

# Relative tolerance for "strictly better": the same selection evaluated in different batch sizes can differ in
# the last bits (decisions.md 2026-12-09, DOMINANCE_RTOL), so a move must improve f1 by more than this.
IMPROVE_RTOL = 1e-9


def _selection_dict(sel: dict) -> dict:
    return {t: sorted(int(v) for v in sel[t]) for t in TYPES}


def _neighbours(problem: Problem, sel: dict) -> tuple[np.ndarray, list[tuple[str, int, int]]]:
    """All same-type swap neighbours of a complete selection as random keys, with (type, out, in) per row."""
    base = problem.encode(sel[HELI], sel[ENGINE], sel[TOWER])
    rows, moves = [], []
    for t in TYPES:
        chosen = np.asarray(sel[t], dtype=np.int64)
        if chosen.size == 0 or chosen.size == problem.n[t]:
            continue
        free = np.setdiff1d(np.arange(problem.n[t]), chosen)
        off = problem.offset[t]
        for out in chosen:
            for inn in free:
                x = base.copy()
                x[off + out] = 0.0
                x[off + inn] = 1.0
                rows.append(x)
                moves.append((t, int(out), int(inn)))
    if not rows:
        return np.zeros((0, problem.n_var)), moves
    return np.vstack(rows), moves


def swap_local_search(problem: Problem, start: dict, method: str = "swap") -> dict:
    """Best-improvement same-type swaps from the complete selection ``start`` (index lists per type).

    Stops at a local optimum (no swap is better by Deb's rules) or when the problem's counter has no budget
    left (``local_optimum`` is then False). Uses the problem's counter as it is."""
    t0 = time.perf_counter()
    n0 = problem.counter.n_evaluations
    sel = _selection_dict(start)
    for t in TYPES:
        if len(sel[t]) != problem.K[t]:
            raise ValueError(f"start must be complete: {t} has {len(sel[t])} of K = {problem.K[t]}")
    ev = problem.evaluate_selection(sel[HELI], sel[ENGINE], sel[TOWER])
    if len(ev) == 0:
        raise ValueError("no budget left to evaluate the start")
    cur_f1, cur_v = float(ev.f1[0]), float(ev.violation[0])
    cur_rec = ev.as_dict(0)
    start_record = {"f1": cur_f1, "violation": cur_v}
    moves_done, passes, local_optimum = [], 0, False
    while True:
        X, moves = _neighbours(problem, sel)
        if len(moves) == 0:
            local_optimum = True
            break
        nev = problem.evaluate(X)  # 'stop' mode may return fewer rows than asked
        passes += 1
        n = len(nev)
        if n == 0:
            break
        f1, v = nev.f1, nev.violation
        # strictly better than the current point by Deb's rules; while feasible, f1 must drop by a relative margin
        margin = IMPROVE_RTOL * abs(cur_f1) if cur_v <= 0 else 0.0
        better = deb_better(f1, v, np.full(n, cur_f1 - margin), np.full(n, cur_v))
        if not better.any():
            local_optimum = n == len(moves)  # all neighbours seen and none better
            break
        cand = np.flatnonzero(better)
        # best neighbour by Deb's rules: feasible before infeasible, then lower f1 (or violation), then move order
        key_feas = (v[cand] > 0).astype(int)
        key_obj = np.where(v[cand] > 0, v[cand], f1[cand])
        k = int(cand[np.lexsort((cand, key_obj, key_feas))[0]])
        t, out, inn = moves[k]
        sel[t] = sorted([c for c in sel[t] if c != out] + [inn])
        cur_f1, cur_v = float(f1[k]), float(v[k])
        cur_rec = nev.as_dict(k)
        moves_done.append({"type": t, "out": out, "in": inn, "f1": cur_f1, "violation": cur_v})
        if n < len(moves):  # budget ran out inside this pass
            break
    return {
        "method": method, "start": _selection_dict(start), "start_eval": start_record, **cur_rec,
        "selection": _selection_dict(sel), "moves": moves_done, "passes": passes,
        "local_optimum": bool(local_optimum), "evaluations": problem.counter.n_evaluations - n0,
        "time_s": time.perf_counter() - t0,
    }


def greedy_swap(problem: Problem) -> dict:
    """Greedy construction (baselines.greedy) followed by swap_local_search. Evaluations of both are counted."""
    t0 = time.perf_counter()
    n0 = problem.counter.n_evaluations
    g = baselines.greedy(problem)
    if not g["complete"]:
        return {**g, "method": "greedy_swap", "greedy": None, "time_s": time.perf_counter() - t0}
    ls = swap_local_search(problem, g["selection"], method="greedy_swap")
    ls["greedy"] = {k: g[k] for k in ("f1", "f2", "violation", "feasible", "evaluations", "selection")}
    ls["evaluations"] = problem.counter.n_evaluations - n0
    ls["time_s"] = time.perf_counter() - t0
    return ls


def _random_selection(problem: Problem, rng: np.random.Generator) -> dict:
    return {t: sorted(rng.choice(problem.n[t], size=problem.K[t], replace=False).tolist()) for t in TYPES}


def multistart_swap(problem: Problem, budget: int, seed: int) -> dict:
    """Equal-budget multi-start local search: greedy + swaps, then random starts + swaps until exactly
    ``budget`` evaluations are used (fresh counter, mode 'stop'). Keeps the best final solution by Deb's
    rules on (f1, violation)."""
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    problem.counter = EvaluationCounter(budget=budget, on_exhausted="stop")
    best, starts = None, []

    def consider(rec):
        nonlocal best
        if "f1" not in rec:
            return
        if best is None or bool(deb_better(rec["f1"], rec.get("violation", 0.0), best["f1"],
                                           best.get("violation", 0.0))):
            best = rec

    first = greedy_swap(problem)
    starts.append({"kind": "greedy", "f1": first.get("f1"), "local_optimum": first.get("local_optimum"),
                   "evaluations": first.get("evaluations")})
    consider(first)
    while not problem.counter.exhausted:
        rec = swap_local_search(problem, _random_selection(problem, rng), method="multistart_swap")
        starts.append({"kind": "random", "f1": rec.get("f1"), "local_optimum": rec["local_optimum"],
                       "evaluations": rec["evaluations"]})
        consider(rec)
    return {
        "method": "multistart_swap", "seed": seed, "budget": budget,
        "evaluations": problem.counter.n_evaluations, "n_starts": len(starts),
        "n_local_optima": int(sum(bool(s["local_optimum"]) for s in starts)),
        "best": best, "starts": starts, "time_s": time.perf_counter() - t0,
    }
