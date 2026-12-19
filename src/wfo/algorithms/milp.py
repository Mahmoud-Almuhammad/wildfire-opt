"""Exact f1 optimum by mixed-integer programming (review 2026-12-14; docs/review.md, item Y1).

Minimises f1 = sum_i w_i t_i exactly (or up to a time limit with a proven bound) over the same feasible set as
the metaheuristics: exactly K_h helibases, K_a engine points and K_t towers, and tower coverage >= c.
Solved with HiGHS through ``scipy.optimize.milp`` (no extra dependency).

Formulation (p-median assignment plus a detection term):

    y_j in {0,1}   vehicle candidate j open (helibases and engine points together, j = 1..n_h + n_a)
    u_k in {0,1}   tower k selected
    x_ij >= 0      cell i served by vehicle candidate j
    z_i in [0,1]   cell i seen by a selected tower

    min  sum_i w_i sum_j T_ij x_ij  +  sum_i w_i (delta_none - (delta_none - delta_tower) z_i)
    s.t. sum_{j heli} y_j = K_h,  sum_{j engine} y_j = K_a,  sum_k u_k = K_t
         sum_j x_ij = 1                        for every cell i
         x_ij <= y_j                           for every cell i and vehicle candidate j
         z_i <= sum_{k : V_ki} u_k             for every cell i
         sum_i w_i z_i >= c                    (tower constraint)

At an optimum every cell is assigned to its fastest open vehicle (lowest T_ij) and z_i = 1 exactly when a
selected tower sees cell i, so the objective equals Problem's f1 of the selection. The returned selection is
re-evaluated through the Problem (one counted evaluation) and the two values are compared.

f2 is quadratic in t_i and is not handled here; an exact (f1, f2) front would need an epsilon-constraint
extension (t_i takes finitely many values per cell, so it can be linearised). Not part of this module.
"""

from __future__ import annotations

import time

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from wfo.model.problem import COVERAGE_ATOL, ENGINE, HELI, TOWER, Problem


def build_f1_model(problem: Problem):
    """Sparse MILP data for the f1 model. Returns (c, constant, integrality, bounds, constraints, index)."""
    inst, p = problem.instance, problem.params
    n_c, n_h, n_a, n_t = inst.n_cells, inst.n_heli, inst.n_engine, inst.n_tower
    n_v = n_h + n_a
    T = np.hstack([np.asarray(inst.T_h, dtype=float), np.asarray(inst.T_a, dtype=float)])  # (n_c, n_v)
    w = np.asarray(problem.w, dtype=float)
    # variable layout: [y (n_v) | u (n_t) | x (n_c * n_v, row-major by cell) | z (n_c)]
    iy, iu, ix, iz = 0, n_v, n_v + n_t, n_v + n_t + n_c * n_v
    n_var = iz + n_c
    c = np.zeros(n_var)
    c[ix:iz] = (w[:, None] * T).ravel()
    c[iz:] = -(p.delta_none - p.delta_tower) * w
    constant = float(p.delta_none * w.sum())

    integrality = np.zeros(n_var)
    integrality[iy:ix] = 1
    lb, ub = np.zeros(n_var), np.ones(n_var)
    ub[ix:iz] = np.inf  # x_ij <= y_j <= 1 and sum_j x_ij = 1 bound it anyway

    rows, cols, vals, lo, hi = [], [], [], [], []
    r = 0

    def add(cols_r, vals_r, l, h):
        nonlocal r
        rows.append(np.full(len(cols_r), r))
        cols.append(np.asarray(cols_r))
        vals.append(np.asarray(vals_r, dtype=float))
        lo.append(l)
        hi.append(h)
        r += 1

    # counts
    add(np.arange(iy, iy + n_h), np.ones(n_h), p.K_h, p.K_h)
    add(np.arange(iy + n_h, iy + n_v), np.ones(n_a), p.K_a, p.K_a)
    add(np.arange(iu, iu + n_t), np.ones(n_t), p.K_t, p.K_t)
    # assignment: sum_j x_ij = 1 (vectorised block)
    xr = r + np.repeat(np.arange(n_c), n_v)
    xc = ix + np.arange(n_c * n_v)
    rows.append(xr)
    cols.append(xc)
    vals.append(np.ones(n_c * n_v))
    lo.extend([1.0] * n_c)
    hi.extend([1.0] * n_c)
    r += n_c
    # linking: x_ij - y_j <= 0
    link_r = r + np.arange(n_c * n_v)
    rows += [link_r, link_r]
    cols += [ix + np.arange(n_c * n_v), iy + np.tile(np.arange(n_v), n_c)]
    vals += [np.ones(n_c * n_v), -np.ones(n_c * n_v)]
    lo.extend([-np.inf] * (n_c * n_v))
    hi.extend([0.0] * (n_c * n_v))
    r += n_c * n_v
    # detection: z_i - sum_{k sees i} u_k <= 0
    V = np.asarray(inst.V, dtype=bool)  # (n_t, n_c)
    kk, ii = np.nonzero(V)
    det_r = r + np.arange(n_c)
    rows += [det_r, r + ii]
    cols += [iz + np.arange(n_c), iu + kk]
    vals += [np.ones(n_c), -np.ones(ii.size)]
    lo.extend([-np.inf] * n_c)
    hi.extend([0.0] * n_c)
    r += n_c
    # tower constraint (same float tolerance as Problem)
    add(np.arange(iz, iz + n_c), w, problem.coverage_min - COVERAGE_ATOL, np.inf)

    A = sparse.csr_array((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(r, n_var))
    constraints = LinearConstraint(A, np.asarray(lo, dtype=float), np.asarray(hi, dtype=float))
    index = {"y": (iy, iu), "u": (iu, ix), "x": (ix, iz), "z": (iz, n_var), "n_heli": n_h, "n_engine": n_a}
    return c, constant, integrality, Bounds(lb, ub), constraints, index


def solve_f1(problem: Problem, time_limit_s: float | None = None, mip_rel_gap: float = 1e-6) -> dict:
    """Solve the f1 MILP. Returns the selection, the MILP objective and bound, the relative gap and the
    Problem's own evaluation of the selection (one counted evaluation)."""
    t0 = time.perf_counter()
    c, constant, integrality, bounds, constraints, idx = build_f1_model(problem)
    t_build = time.perf_counter() - t0
    options = {"disp": False, "mip_rel_gap": mip_rel_gap}
    if time_limit_s is not None:
        options["time_limit"] = float(time_limit_s)
    res = milp(c, integrality=integrality, bounds=bounds, constraints=constraints, options=options)
    t_solve = time.perf_counter() - t0 - t_build
    out = {
        "method": "milp_f1", "status": int(res.status), "message": str(res.message),
        "n_variables": int(c.size), "n_constraints": int(constraints.A.shape[0]),
        "n_nonzeros": int(constraints.A.nnz), "time_build_s": t_build, "time_solve_s": t_solve,
        "time_limit_s": time_limit_s, "mip_rel_gap_target": mip_rel_gap,
    }
    if res.x is None:
        return {**out, "selection": None}
    x = res.x
    y = x[idx["y"][0]:idx["y"][1]] > 0.5
    u = x[idx["u"][0]:idx["u"][1]] > 0.5
    n_h = idx["n_heli"]
    sel = {HELI: np.flatnonzero(y[:n_h]).tolist(), ENGINE: np.flatnonzero(y[n_h:]).tolist(),
           TOWER: np.flatnonzero(u).tolist()}
    ev = problem.evaluate_selection(sel[HELI], sel[ENGINE], sel[TOWER])
    f1_milp = float(res.fun + constant)
    bound = getattr(res, "mip_dual_bound", None)
    bound = None if bound is None or not np.isfinite(bound) else float(bound + constant)
    gap = getattr(res, "mip_gap", None)
    return {
        **out, "optimal": res.status == 0, "f1_milp": f1_milp, "f1_lower_bound": bound,
        "mip_gap": None if gap is None or not np.isfinite(gap) else float(gap),
        "selection": sel, **(ev.as_dict(0) if len(ev) else {}),
        "f1_mismatch": (float(ev.f1[0]) - f1_milp) if len(ev) else None,
    }


def gap_to_optimum(f1: float, milp_result: dict) -> float | None:
    """Relative gap (f1 - LB) / LB of a heuristic's f1 against the MILP lower bound (optimum if solved)."""
    lb = milp_result.get("f1_lower_bound")
    if lb is None and milp_result.get("optimal"):
        lb = milp_result.get("f1_milp")
    return None if lb is None or lb <= 0 else (f1 - lb) / lb
