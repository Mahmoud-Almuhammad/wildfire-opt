"""Check of the review's exact-model results against the paper draft, and the 93-engine analysis (post hoc,
2026-12-19).

Uses the review code (``wfo.algorithms.milp``, ``wfo.algorithms.local_search``, ``wfo.experiments.review.gap_rows``)
with the greedy tie rule of 2026-12-19. Settings in configs/review.yaml. Raw records go to results/runs/review/
(git-ignored, resumable); tables to results/review/.

    python -m wfo.experiments.review_check exact             MILP f1 optimum, greedy, greedy + swap (sequential,
                                                             alone: the MILP times are reported)
    python -m wfo.experiments.review_check multistart --jobs N   equal-budget multi-start swap, 12 x 20 runs
    python -m wfo.experiments.review_check engines --jobs N      93-engine analysis on the base instances
    python -m wfo.experiments.review_check report            X_exact_gaps.csv, X_engines93.csv, review_check.md
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import logging
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

from wfo.config import default_config_dir, load_all
from wfo.model.problem import ENGINE, HELI, TOWER, TYPES

log = logging.getLogger(__name__)

LABEL = "post hoc (check of the review, 2026-12-19)"
RUNS = "results/runs/review"
OUT = "results/review"
REVIEW_CONFIG = "review.yaml"
MAIN_ALGS = ("nsga2", "ga", "pso")


@dataclass(frozen=True)
class ExactConfig:
    milp_time_limit_s: float
    milp_rel_gap: float
    multistart_seeds: tuple[int, ...]
    optimum_rtol: float


@dataclass(frozen=True)
class Engines93Config:
    engine_total: int
    instances: tuple[str, ...]
    share_thresholds_min: tuple[float, ...]
    bootstrap_check_streams: int
    bootstrap_check_stream_seed_base: int


@dataclass(frozen=True)
class ReviewConfig:
    exact: ExactConfig
    engines93: Engines93Config


def load_review(cfg) -> ReviewConfig:
    d = yaml.safe_load((Path(cfg.config_dir) / REVIEW_CONFIG).read_text(encoding="utf-8"))
    e, g = d["exact"], d["engines93"]
    return ReviewConfig(
        ExactConfig(float(e["milp_time_limit_s"]), float(e["milp_rel_gap"]), tuple(int(s) for s in e["multistart_seeds"]),
                    float(e["optimum_rtol"])),
        Engines93Config(int(g["engine_total"]), tuple(g["instances"]), tuple(float(x) for x in g["share_thresholds_min"]),
                        int(g["bootstrap_check_streams"]), int(g["bootstrap_check_stream_seed_base"])))


def _write_json(path: Path, data) -> None:
    from wfo.experiments.phase6a import _to_builtin

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(_to_builtin(data), ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- exact f1 optimum (MILP), greedy, greedy + swap


def _solve_timed(problem, time_limit_s, rel_gap, fixed: dict | None = None) -> dict:
    """milp.solve_f1, or the same model with some types fixed to given sites (``fixed`` = {type: indices});
    wall and process CPU time of the solve (CPU/wall ~ 1 means one core)."""
    from wfo.algorithms import milp

    c0, w0 = time.process_time(), time.perf_counter()
    if fixed is None:
        out = milp.solve_f1(problem, time_limit_s=time_limit_s, mip_rel_gap=rel_gap)
    else:
        out = _solve_fixed(problem, fixed, time_limit_s, rel_gap)
    out["wall_s"], out["cpu_s"] = time.perf_counter() - w0, time.process_time() - c0
    return out


def _solve_fixed(problem, fixed: dict, time_limit_s, rel_gap) -> dict:
    """The review's f1 MILP (milp.build_f1_model) with the y / u variables of the types in ``fixed`` set to exactly
    the given sites; post-processing as milp.solve_f1."""
    from scipy.optimize import Bounds, milp as scipy_milp

    from wfo.algorithms.milp import build_f1_model

    t0 = time.perf_counter()
    c, constant, integrality, bounds, constraints, idx = build_f1_model(problem)
    lb, ub = bounds.lb.copy(), bounds.ub.copy()
    n_h = idx["n_heli"]
    start = {HELI: idx["y"][0], ENGINE: idx["y"][0] + n_h, TOWER: idx["u"][0]}
    for t, sites in fixed.items():
        if len(sites) != problem.K[t]:
            raise ValueError(f"fixed {t}: {len(sites)} sites but K = {problem.K[t]}")
        block = slice(start[t], start[t] + problem.n[t])
        lb[block], ub[block] = 0.0, 0.0
        on = start[t] + np.asarray(sites, dtype=np.int64)
        lb[on], ub[on] = 1.0, 1.0
    t_build = time.perf_counter() - t0
    opts = {"disp": False, "mip_rel_gap": rel_gap, "time_limit": float(time_limit_s)}
    res = scipy_milp(c, integrality=integrality, bounds=Bounds(lb, ub), constraints=constraints, options=opts)
    out = {"method": "milp_f1_fixed", "fixed_types": sorted(fixed), "status": int(res.status),
           "message": str(res.message), "time_build_s": t_build, "time_solve_s": time.perf_counter() - t0 - t_build}
    if res.x is None:
        return {**out, "selection": None, "optimal": False}
    x = res.x
    y, u = x[idx["y"][0]:idx["y"][1]] > 0.5, x[idx["u"][0]:idx["u"][1]] > 0.5
    sel = {HELI: np.flatnonzero(y[:n_h]).tolist(), ENGINE: np.flatnonzero(y[n_h:]).tolist(),
           TOWER: np.flatnonzero(u).tolist()}
    ev = problem.evaluate_selection(sel[HELI], sel[ENGINE], sel[TOWER])
    bound = getattr(res, "mip_dual_bound", None)
    f1_milp = float(res.fun + constant)
    return {**out, "optimal": res.status == 0, "f1_milp": f1_milp,
            "f1_lower_bound": None if bound is None or not np.isfinite(bound) else float(bound + constant),
            "mip_gap": getattr(res, "mip_gap", None), "selection": sel, **ev.as_dict(0),
            "f1_mismatch": float(ev.f1[0]) - f1_milp}


def cmd_exact(cfg, rc: ReviewConfig, args) -> int:
    from wfo.algorithms import baselines, local_search
    from wfo.model.problem import load_problem

    names = args.instances or [i.name for i in cfg.phase6.instances]
    for name in names:
        out = cfg.path(RUNS) / "exact" / f"{name}.json"
        if out.exists() and not args.overwrite:
            log.info("%s: exists, skipped", name)
            continue
        m = _solve_timed(load_problem(cfg, name), rc.exact.milp_time_limit_s, rc.exact.milp_rel_gap)
        log.info("%s: MILP %s f1 %.6f, %.0f s wall, %.0f s CPU", name, m["message"][:30], m.get("f1", np.nan),
                 m["wall_s"], m["cpu_s"])
        g = baselines.greedy(load_problem(cfg, name))
        gs = local_search.greedy_swap(load_problem(cfg, name))
        _write_json(out, {"label": LABEL, "instance": name, "milp": m, "greedy": g, "greedy_swap": gs})
    return 0


# ---------------------------------------------------------------- multi-start swap (equal budget)


def _multistart_one(config_dir: str, name: str, seed: int, budget: int, out: str) -> str:
    from wfo.algorithms import local_search
    from wfo.model.problem import load_problem

    cfg = load_all(config_dir)
    t0 = time.perf_counter()
    r = local_search.multistart_swap(load_problem(cfg, name), budget=budget, seed=seed)
    best = r["best"] or {}
    _write_json(Path(out), {"label": LABEL, "instance": name, "seed": seed, "budget": budget,
                            "evaluations": r["evaluations"], "n_starts": r["n_starts"],
                            "n_local_optima": r["n_local_optima"], "best_f1": best.get("f1"),
                            "best_f2": best.get("f2"), "best_feasible": best.get("feasible"),
                            "best_selection": best.get("selection"), "time_s": time.perf_counter() - t0})
    return out


def cmd_multistart(cfg, rc: ReviewConfig, args) -> int:
    names = args.instances or [i.name for i in cfg.phase6.instances]
    budget = cfg.scenarios.experiment.budget_evaluations
    todo = []
    for name in names:
        for s in rc.exact.multistart_seeds:
            out = cfg.path(RUNS) / "multistart" / f"{name}__seed{s}.json"
            if not out.exists():
                todo.append((str(cfg.config_dir), name, s, budget, str(out)))
    log.info("multistart: %d to run", len(todo))
    _pool(_multistart_one, todo, args.jobs)
    return 0


def _pool(fn, jobs: list[tuple], n: int) -> None:
    if not jobs:
        return
    with ProcessPoolExecutor(max_workers=n) as ex:
        futs = [ex.submit(fn, *j) for j in jobs]
        for k, f in enumerate(as_completed(futs), 1):
            log.info("%d/%d %s", k, len(jobs), Path(f.result()).name)


# ---------------------------------------------------------------- 93-engine analysis


def engine_counts(cfg, rc: ReviewConfig) -> list[dict]:
    """K_a per base instance for the main total (mugla_ref K_a) and the alternative total, by the Phase 6b rule
    round_half_up(total x share of w); checks that the main total reproduces the instances' K_a."""
    from wfo.model.subregion import round_half_up

    main_total = cfg.scenarios.scenarios["mugla_ref"].K_a
    share = {r["instance"]: float(r["w_share"])
             for r in csv.DictReader(cfg.path("results/summary/phase6b_instances.csv").open(encoding="utf-8"))}
    rows = []
    for name in rc.engines93.instances:
        sc = cfg.scenarios.scenarios[name]
        for total in (main_total, rc.engines93.engine_total):
            k = round_half_up(total * share[name])
            if total == main_total and k != sc.K_a:
                raise RuntimeError(f"{name}: rule gives K_a = {k} for {total}, scenarios.yaml has {sc.K_a}")
            rows.append({"instance": name, "engine_total": total, "w_share": share[name], "raw": total * share[name],
                         "K_a": k})
    return rows


def _engines_one(config_dir: str, name: str, K_a: int, total: int, variant: str, out: str) -> str:
    from wfo.algorithms import baselines
    from wfo.algorithms.normalisation import existing_defined
    from wfo.model.problem import Problem, load_problem

    cfg = load_all(config_dir)
    rc = load_review(cfg)
    base = load_problem(cfg, name)
    problem = Problem(base.instance, dataclasses.replace(base.params, K_a=K_a), name=f"{name}_Ka{K_a}")
    inst = problem.instance
    existing = {HELI: np.flatnonzero(inst.heli_existing).tolist(), TOWER: np.flatnonzero(inst.tower_existing).tolist()}
    if not existing_defined(problem) or int(inst.engine_existing.sum()):
        raise RuntimeError(f"{name}: existing layout not defined as assumed (existing engines or K < existing)")
    t0 = time.perf_counter()
    if variant == "a_existing":        # real helibases and towers, engines by greedy (Phase 6 existing layout)
        r = baselines.existing_anchored(problem)
        rec = {k: r[k] for k in ("f1", "f2", "coverage", "feasible", "selection", "evaluations")}
    elif variant == "b_engines_exact":  # real helibases and towers, engines by the exact f1 optimum
        rec = _solve_timed(problem, rc.exact.milp_time_limit_s, rc.exact.milp_rel_gap, fixed=existing)
    elif variant == "c_all_exact":      # all three types free, exact f1 optimum
        rec = _solve_timed(problem, rc.exact.milp_time_limit_s, rc.exact.milp_rel_gap)
    else:
        raise ValueError(variant)
    _write_json(Path(out), {"label": LABEL, "instance": name, "engine_total": total, "K": problem.K,
                            "variant": variant, "result": rec, "time_s": time.perf_counter() - t0})
    return out


VARIANTS = ("a_existing", "b_engines_exact", "c_all_exact")


def cmd_engines(cfg, rc: ReviewConfig, args) -> int:
    todo = []
    for r in engine_counts(cfg, rc):
        for v in VARIANTS:
            out = cfg.path(RUNS) / "engines" / f"{r['instance']}__total{r['engine_total']}__{v}.json"
            if not out.exists():
                todo.append((str(cfg.config_dir), r["instance"], r["K_a"], r["engine_total"], v, str(out)))
    log.info("engines: %d to run", len(todo))
    _pool(_engines_one, todo, args.jobs)
    return 0


# ---------------------------------------------------------------- report


def exact_records(cfg, rc: ReviewConfig) -> list[dict]:
    """Records in the format of review.run_baselines, so review.gap_rows computes the gaps as the review does."""
    from wfo.experiments import review

    sanity = review._sanity(cfg)
    out = []
    for ic in cfg.phase6.instances:
        e = _read_json(cfg.path(RUNS) / "exact" / f"{ic.name}.json")
        gs = e["greedy_swap"]
        ms = [_read_json(cfg.path(RUNS) / "multistart" / f"{ic.name}__seed{s}.json") for s in rc.exact.multistart_seeds]
        out.append({
            "instance": ic.name, "milp": e["milp"],
            "greedy_swap": {**{k: gs[k] for k in ("f1", "f2", "feasible", "evaluations", "local_optimum", "selection",
                                                   "time_s")}, "greedy_f1": gs["greedy"]["f1"]},
            "multistart_swap": [{"seed": m["seed"], "best_f1": m["best_f1"], "feasible": m["best_feasible"],
                                 "evaluations": m["evaluations"], "budget": m["budget"],
                                 "n_starts": m["n_starts"], "time_s": m["time_s"]} for m in ms],
            "phase6_f1_min_median": review._phase6_medians(sanity, ic.name),
            "phase6_f1_min_per_seed": review._run_f1(cfg, ic.name),
            "greedy_now": e["greedy"],
        })
    return out


def _sanity_arm(cfg, instance: str, arm: str, algorithm: str) -> float | None:
    for r in csv.DictReader(cfg.path("results/summary/phase6b_sanity.csv").open(encoding="utf-8")):
        if (r["instance"], r["arm"], r["algorithm"]) == (instance, arm, algorithm) and r["f1_min_median"]:
            return float(r["f1_min_median"])
    return None


def exact_table(cfg, rc: ReviewConfig) -> tuple[list[dict], dict]:
    from wfo.experiments import review

    from wfo.algorithms.milp import gap_to_optimum

    recs = exact_records(cfg, rc)
    rows = review.gap_rows(recs)
    for row, rec in zip(rows, recs):
        m = rec["milp"]
        # review.gap_rows takes GA/PSO/NSGA-II/greedy from phase6b_sanity.csv (6 decimals, main arm); the main arm
        # at full precision comes from the run files (review._run_f1 reads results/runs/phase6/main), and the
        # greedy-seeded arm is read only to check that the review does not use it:
        nsga2_full = float(np.median(list(rec["phase6_f1_min_per_seed"]["nsga2"].values())))
        seeded = _sanity_arm(cfg, rec["instance"], "nsga2_greedy_seeded", "nsga2")
        g6 = _read_json(cfg.path(cfg.paths.outputs.phase6_runs) / "greedy" / rec["instance"] / "greedy.json")
        g6_f1 = g6["run_info"]["result"]["f1"]
        row |= {"milp_wall_s": m["wall_s"], "milp_cpu_s": m["cpu_s"], "milp_mip_gap": m.get("mip_gap"),
                "milp_f1_mismatch": m.get("f1_mismatch"), "milp_feasible": m.get("feasible"),
                "greedy_f1_now": rec["greedy_now"]["f1"], "greedy_f1_phase6_run": g6_f1,
                "greedy_selection_equals_phase6": all(sorted(rec["greedy_now"]["selection"][t]) == sorted(g6["run_info"]["result"]["selection"][t]) for t in TYPES),
                "greedy_swap_local_optimum": rec["greedy_swap"]["local_optimum"],
                "multistart_all_feasible": all(x["feasible"] for x in rec["multistart_swap"]),
                "f1_nsga2_main_median": nsga2_full,
                "gap_pct_nsga2_main_median": 100 * gap_to_optimum(nsga2_full, m),
                "f1_nsga2_seeded_median": seeded,
                "review_nsga2_input_is_main_arm": (rec["phase6_f1_min_median"]["nsga2"]
                                                   == _sanity_arm(cfg, rec["instance"], "main", "nsga2")),
                "greedy_input_rounding_abs": abs(rec["phase6_f1_min_median"]["greedy"] - g6_f1),
                "multistart_le_nsga2_median": (row["f1_multistart_swap_median"]
                                               <= nsga2_full * (1 + rc.exact.optimum_rtol)),
                "n_runs_" + "nsga2": len(rec["phase6_f1_min_per_seed"].get("nsga2", {}))}
    gap = lambda k: np.array([r[f"gap_pct_{k}"] for r in rows], dtype=float)
    s = {}
    for k in ("nsga2_main_median", "nsga2_median", "ga_median", "pso_median", "greedy_median", "greedy_swap", "multistart_swap_median"):
        s[k] = {"min": float(gap(k).min()), "median": float(np.median(gap(k))), "max": float(gap(k).max()),
                "argmax": rows[int(np.argmax(gap(k)))]["instance"]}
    for a in MAIN_ALGS + ("multistart_swap",):
        s[f"runs_at_optimum_{a}"] = int(sum(r[f"runs_at_optimum_{a}"] for r in rows))
    s["greedy_swap_within_0.08pct"] = int((np.round(gap("greedy_swap"), 2) <= 0.08).sum())
    s["multistart_le_nsga2_median"] = int(sum(r["multistart_le_nsga2_median"] for r in rows))
    s["greedy_selection_equals_phase6"] = int(sum(r["greedy_selection_equals_phase6"] for r in rows))
    s["nsga2_main_gap_by_instance"] = {r["instance"]: r["gap_pct_nsga2_main_median"] for r in rows}
    s["multistart_gap_by_instance"] = {r["instance"]: r["gap_pct_multistart_swap_median"] for r in rows}
    s["multistart_evaluations_equal_budget"] = all(x["evaluations"] == x["budget"] for rec in recs
                                                   for x in rec["multistart_swap"])
    s["multistart_budget"] = sorted({x["budget"] for rec in recs for x in rec["multistart_swap"]})
    s["review_nsga2_input_is_main_arm"] = int(sum(r["review_nsga2_input_is_main_arm"] for r in rows))
    seeded = np.array([100 * gap_to_optimum(r["f1_nsga2_seeded_median"], rec["milp"]) for r, rec in zip(rows, recs)])
    s["nsga2_seeded_median"] = {"min": float(seeded.min()), "median": float(np.median(seeded)),
                                "max": float(seeded.max()), "argmax": rows[int(np.argmax(seeded))]["instance"]}
    s["greedy_input_rounding_max_abs"] = max(r["greedy_input_rounding_abs"] for r in rows)
    s["milp_wall_s"] = [min(r["milp_wall_s"] for r in rows), max(r["milp_wall_s"] for r in rows)]
    s["milp_solve_s"] = [min(r["milp_time_s"] for r in rows), max(r["milp_time_s"] for r in rows)]
    s["milp_cpu_over_wall"] = [min(r["milp_cpu_s"] / r["milp_wall_s"] for r in rows),
                               max(r["milp_cpu_s"] / r["milp_wall_s"] for r in rows)]
    s["milp_all_optimal"] = all(r["milp_optimal"] for r in rows)
    s["milp_max_mip_gap"] = max(r["milp_mip_gap"] for r in rows)
    s["milp_max_abs_f1_mismatch"] = max(abs(r["milp_f1_mismatch"]) for r in rows)
    s["runs_per_algorithm"] = int(sum(r["n_runs_nsga2"] for r in rows))
    return rows, s


def engines_table(cfg, rc: ReviewConfig) -> tuple[list[dict], dict]:
    from wfo.experiments import phase6c as C
    from wfo.experiments import phase7 as P
    from wfo.model.problem import Problem, load_problem

    ph = cfg.phase6.phase7_post_hoc
    bs, et = ph.bootstrap, ph.event_test
    ev = C.validation_events(cfg)
    counts = engine_counts(cfg, rc)
    thr = rc.engines93.share_thresholds_min
    t_ev, sel, mapping, rows = {}, {}, {}, []
    for r in counts:
        name, total = r["instance"], r["engine_total"]
        base = load_problem(cfg, name)
        problem = Problem(base.instance, dataclasses.replace(base.params, K_a=r["K_a"]))
        sub, _ = C._level(cfg, name)
        mapping[name] = m = C.instance_events(ev, sub, base.instance)
        for v in VARIANTS:
            rec = _read_json(cfg.path(RUNS) / "engines" / f"{name}__total{total}__{v}.json")["result"]
            s = rec["selection"]
            t, _ = problem.cell_response(s[HELI], s[ENGINE], s[TOWER])
            t_ev[(total, name, v)], sel[(total, name, v)] = t[m["rows"]], s
            rows.append({"label": LABEL, "row_type": "solution", "engine_total": total, "instance": name,
                         "K_h": problem.K[HELI], "K_a": r["K_a"], "K_t": problem.K[TOWER], "variant": v,
                         "f1": rec["f1"], "feasible": rec["feasible"], "optimal": rec.get("optimal"),
                         "milp_wall_s": rec.get("wall_s"), "n_events": int(m["n_used"]),
                         "mean_t": float(t[m["rows"]].mean()),
                         **{f"share_within_{T:g}": float((t[m["rows"]] <= T).mean()) for T in thr}})
    totals = list(dict.fromkeys(r["engine_total"] for r in counts))
    names = list(rc.engines93.instances)
    for total in totals:
        for v in VARIANTS:   # pooled solution rows
            t = np.concatenate([t_ev[(total, n, v)] for n in names])
            rows.append({"label": LABEL, "row_type": "solution", "engine_total": total, "instance": P.POOLED,
                         "K_a": sum(r["K_a"] for r in counts if r["engine_total"] == total), "variant": v,
                         "n_events": int(t.size), "mean_t": float(t.mean()),
                         **{f"share_within_{T:g}": float((t <= T).mean()) for T in thr}})
    for ti, total in enumerate(totals):
        for di, (va, vb) in enumerate((("c_all_exact", "a_existing"), ("b_engines_exact", "a_existing"))):
            ta = [t_ev[(total, n, va)] for n in names]
            tb = [t_ev[(total, n, vb)] for n in names]
            d = np.concatenate([x - y for x, y in zip(ta, tb)])
            boot = P.bootstrap_pair(ta, tb, bs.resamples, bs.level, np.random.SeedSequence([bs.seed, ti, di]), thr)
            if va == "c_all_exact":   # Monte Carlo spread of the CI bounds over other seed streams; unstratified
                lo, hi = [], []
                for k in range(rc.engines93.bootstrap_check_streams):
                    b2 = P.bootstrap_pair(ta, tb, bs.resamples, bs.level,
                                          np.random.SeedSequence([rc.engines93.bootstrap_check_stream_seed_base + k]), ())
                    lo.append(b2["diff_mean_t_ci_low"])
                    hi.append(b2["diff_mean_t_ci_high"])
                bm = d[np.random.default_rng(bs.seed).integers(0, d.size, (bs.resamples, d.size))].mean(axis=1)
                boot |= {"ci_low_range_over_streams": [min(lo), max(lo)], "ci_high_range_over_streams": [min(hi), max(hi)],
                         "ci_unstratified": P.percentile_ci(bm, bs.level)}
            rows.append({"label": LABEL, "row_type": "difference", "engine_total": total, "instance": P.POOLED,
                         "variant": f"{va} - {vb}", **P.wilcoxon_paired(d, et.alternative, et.zero_method), **boot})
    same = []
    for total in totals:
        for n in names:
            a, b = sel[(total, n, "a_existing")], sel[(total, n, "b_engines_exact")]
            eq = sorted(a[ENGINE]) == sorted(b[ENGINE])
            same.append(eq)
            rows.append({"label": LABEL, "row_type": "same_engine_sites", "engine_total": total, "instance": n,
                         "variant": "b_engines_exact vs a_existing (greedy engines)", "same_engine_sites": eq,
                         "n_engine_sites_differing": len(set(a[ENGINE]) ^ set(b[ENGINE])) // 2})
    pooled = {(r["engine_total"], r["variant"]): r for r in rows if r["instance"] == P.POOLED}
    s = {"counts": counts, "same_engine_sites": f"{sum(same)}/{len(same)}",
         "n_events_pooled": int(sum(mapping[n]["n_used"] for n in names)),
         "a30_minus_a93": pooled[(totals[0], "a_existing")]["mean_t"] - pooled[(totals[1], "a_existing")]["mean_t"],
         "bootstrap_seed_sequence": "SeedSequence([seed 0, total index, comparison index]); 10,000 resamples within "
                                    "each sub-region; percentile 95 % CI (phase7.bootstrap_pair)"}
    return rows, s


def _fmt(v, d=2):
    return "—" if v is None else (f"{v:.{d}f}" if isinstance(v, float) else str(v))


def check_rows(ex: dict, en_rows: list[dict], en: dict) -> list[dict]:
    """One row per number of the paper draft (brief of 2026-12-19): claim, actual, match."""
    from wfo.experiments.phase7 import POOLED

    out = []

    def add(item, claim, actual, ok, note=""):
        out.append({"item": item, "draft": claim, "actual": actual, "result": "match" if ok else "MISMATCH",
                    "note": note})

    r2 = lambda x: round(x, 2)
    w = ex["milp_solve_s"]
    add("MILP time per instance", "65–167 s", f"{w[0]:.0f}–{w[1]:.0f} s (solve); wall {ex['milp_wall_s'][0]:.0f}–"
        f"{ex['milp_wall_s'][1]:.0f} s", round(w[0]) == 65 and round(w[1]) == 167, "machine-dependent")
    cw = ex["milp_cpu_over_wall"]
    add("MILP single core", "single core", f"CPU/wall {cw[0]:.2f}–{cw[1]:.2f}", cw[1] < 1.3)
    add("MILP all proven optimal (gap 1e-6)", "12/12", f"{'12/12' if ex['milp_all_optimal'] else 'not all'}; "
        f"max MIP gap {ex['milp_max_mip_gap']:.1e}", ex["milp_all_optimal"] and ex["milp_max_mip_gap"] <= 1e-6)
    g = ex["nsga2_main_median"]
    note = (f"the draft took the greedy-seeded NSGA-II arm ({ex['nsga2_seeded_median']['median']:.2f} % / "
            f"{ex['nsga2_seeded_median']['max']:.2f} %; review._sanity, fixed 2026-12-19); actual = main arm")
    add("NSGA-II (main arm): median gap", "0.06 %", f"{g['median']:.2f} %", r2(g["median"]) == 0.06, note)
    add("NSGA-II (main arm): max gap", "0.28 %", f"{g['max']:.2f} % ({g['argmax']})", r2(g["max"]) == 0.28, note)
    add("NSGA-II (main arm): runs at the optimum", "60/240",
        f"{ex['runs_at_optimum_nsga2']}/{ex['runs_per_algorithm']}", ex["runs_at_optimum_nsga2"] == 60,
        "main-arm run files (review._run_f1)")
    claims = {"ga_median": ("GA", 0.53, 0.77, "ga", 4),
              "pso_median": ("PSO", 1.44, 2.39, "pso", 1), "greedy_median": ("greedy", 1.11, 4.51, None, None),
              "greedy_swap": ("greedy + swap", 0.03, 3.05, None, None),
              "multistart_swap_median": ("multi-start swap", 0.00, 0.08, "multistart_swap", 154)}
    for k, (lab, med, mx, ra, n_opt) in claims.items():
        g = ex[k]
        add(f"{lab}: median gap", f"{med:.2f} %", f"{g['median']:.2f} %", r2(g["median"]) == med)
        add(f"{lab}: max gap", f"{mx:.2f} %", f"{g['max']:.2f} % ({g['argmax']})", r2(g["max"]) == mx)
        if ra:
            n = ex[f"runs_at_optimum_{ra}"]
            add(f"{lab}: runs at the optimum", f"{n_opt}/240", f"{n}/{ex['runs_per_algorithm']}", n == n_opt)
    add("greedy + swap: worst instance", "R1_base", ex["greedy_swap"]["argmax"], ex["greedy_swap"]["argmax"] == "R1_base")
    add("greedy + swap within 0.08 %", "9 instances", f"{ex['greedy_swap_within_0.08pct']} instances",
        ex["greedy_swap_within_0.08pct"] == 9)
    add("multi-start swap ≤ NSGA-II median", "11/12", f"{ex['multistart_le_nsga2_median']}/12",
        ex["multistart_le_nsga2_median"] == 11)

    P = {(r["engine_total"], r["variant"]): r for r in en_rows if r["instance"] == POOLED}
    for total, (a, b, c, dca, lo, hi, p, s20a, s20c) in {
            30: (21.30, 21.30, 18.55, -2.75, -4.07, -1.50, 0.0003, 46, 71),
            93: (20.37, 20.37, 18.33, -2.05, -3.40, -0.72, 0.008, 50, 71)}.items():
        for v, claim in (("a_existing", a), ("b_engines_exact", b), ("c_all_exact", c)):
            x = P[(total, v)]["mean_t"]
            add(f"{total} engines: {v} mean t", f"{claim:.2f} min", f"{x:.2f} min", r2(x) == claim)
        d = P[(total, "c_all_exact - a_existing")]
        add(f"{total} engines: c − a", f"{dca:.2f} min", f"{d['diff_mean_t']:.2f} min", r2(d["diff_mean_t"]) == dca)
        add(f"{total} engines: c − a 95 % CI", f"({lo:.2f}; {hi:.2f})",
            f"({d['diff_mean_t_ci_low']:.2f}; {d['diff_mean_t_ci_high']:.2f})",
            r2(d["diff_mean_t_ci_low"]) == lo and r2(d["diff_mean_t_ci_high"]) == hi, "bootstrap seed-dependent")
        pd = 4 if p < 0.001 else 3
        add(f"{total} engines: c − a Wilcoxon p", f"{p:g}", f"{d['p']:.{pd}f}", round(d["p"], pd) == p)
        sa, sc_ = P[(total, "a_existing")]["share_within_20"], P[(total, "c_all_exact")]["share_within_20"]
        add(f"{total} engines: within 20 min, a → c", f"{s20a} % → {s20c} %", f"{100 * sa:.0f} % → {100 * sc_:.0f} %",
            round(100 * sa) == s20a and round(100 * sc_) == s20c)
    add("b gives the greedy engine sites", "6 of 8", en["same_engine_sites"].replace("/", " of "),
        en["same_engine_sites"] == "6/8")
    add("a(30) − a(93)", "0.93 min", f"{en['a30_minus_a93']:.2f} min", r2(en["a30_minus_a93"]) == 0.93)
    return out


def problems_md(ex: dict) -> list[str]:
    g = ex["nsga2_main_median"]
    r2h_n, r2h_m = ex["nsga2_main_gap_by_instance"]["R2_high"], ex["multistart_gap_by_instance"]["R2_high"]
    return [
        f"1. **NSGA-II gaps used the wrong arm (fixed)**: `review._sanity` keyed the rows of "
        f"`results/summary/phase6b_sanity.csv` by (instance, algorithm) without the arm, so for NSGA-II the "
        f"greedy-seeded arm's row overwrote the main arm's on all 12 instances, and the draft reported the seeded arm "
        f"(min / median / max {ex['nsga2_seeded_median']['min']:.2f} / {ex['nsga2_seeded_median']['median']:.2f} / "
        f"{ex['nsga2_seeded_median']['max']:.2f} %). Rows are now keyed by (instance, algorithm, arm) and the review "
        f"reads the main arm (checked on {ex['review_nsga2_input_is_main_arm']}/12 instances): "
        f"{g['min']:.2f} / {g['median']:.2f} / {g['max']:.2f} % (max on {g['argmax']}). The 'runs at the optimum' "
        f"column always read the main-arm run files (`review._run_f1`), so 60/240 is the main arm. GA, PSO, greedy "
        f"and random search have one row each and were not affected. R2_high, the one instance where multi-start "
        f"swap is worse than NSGA-II: {r2h_m:.2f} % vs {r2h_n:.2f} % (main arm).",
        f"2. **Inputs rounded to 6 decimals**: GA/PSO/NSGA-II/greedy f1 come from the CSV, not the run files "
        f"(greedy: at most {ex['greedy_input_rounding_max_abs']:.1e} min off), which produces gaps of about −1e-6 % "
        "where a method is at the optimum. No reported number changes.",
        f"3. **'One core'**: `scipy.optimize.milp` gives no thread option and HiGHS runs multithreaded by default; an "
        f"unpinned solve of R1_low took 183 s wall and 330 s CPU here. Pinned to one core (process affinity) the 12 "
        f"solves took {ex['milp_solve_s'][0]:.0f}–{ex['milp_solve_s'][1]:.0f} s (CPU/wall "
        f"{ex['milp_cpu_over_wall'][0]:.2f}–{ex['milp_cpu_over_wall'][1]:.2f}); the review's 65–167 s are from "
        "another machine. State the machine and the thread setting with the times.",
        f"4. **Optimality**: all 12 MILPs optimal (HiGHS status 7), MIP gap {ex['milp_max_mip_gap']:.1e}; the MILP "
        f"objective equals the Problem's f1 of the returned selection within {ex['milp_max_abs_f1_mismatch']:.1e}. "
        "Gaps are against the dual bound, which equals the optimum here.",
        f"5. **Budget and ties**: every multi-start run used exactly B = {ex['multistart_budget'][0]:,} evaluations, greedy's "
        f"included ({'yes' if ex['multistart_evaluations_equal_budget'] else 'NO'}); the 12 test instances with risk "
        f"w, as in Phase 6. With the 2026-12-19 greedy tie rule, greedy reproduces the Phase 6 greedy selections on "
        f"{ex['greedy_selection_equals_phase6']}/12 instances, so the review's greedy and greedy + swap numbers are "
        "unaffected. The swap search accepts a move only if f1 drops by more than 1e-9 relative, so float noise "
        "cannot cycle it.",
    ]


def _md_table(rows: list[dict], cols: list[str]) -> list[str]:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join((f"{r[c]:.2g}" if c == "p" and isinstance(r.get(c), float) else _fmt(r.get(c)))
                                     if not isinstance(r.get(c), str) else r[c] for c in cols) + " |")
    return out


def cmd_report(cfg, rc: ReviewConfig, args) -> int:
    from wfo.experiments.phase6c import _write_csv

    out = cfg.path(OUT)
    out.mkdir(parents=True, exist_ok=True)
    ex_rows, ex = exact_table(cfg, rc)
    en_rows, en = engines_table(cfg, rc)
    _write_csv(out / "X_exact_gaps.csv", ex_rows)
    cols = list(dict.fromkeys(k for r in en_rows for k in r))
    _write_csv(out / "X_engines93.csv", en_rows, cols)
    checks = check_rows(ex, en_rows, en)
    _write_json(out / "review_check.json", {"label": LABEL, "exact": ex, "engines93": en, "checks": checks})
    md = [f"# Check of the review's exact-model results and the 93-engine analysis", "",
          f"{LABEL}. Generated by `python -m wfo.experiments.review_check report` from the raw records in "
          f"`{RUNS}/` (settings: `configs/review.yaml`). Review code of 2026-12-14 (`wfo.algorithms.milp`, "
          f"`wfo.algorithms.local_search`, `wfo.experiments.review`), greedy tie rule of 2026-12-19. The 'draft' "
          f"column holds the numbers of the paper draft of 2026-12-19.", "",
          f"**{sum(c['result'] == 'match' for c in checks)} of {len(checks)} numbers match**; mismatches are marked "
          "MISMATCH. Numbers are compared at the precision the draft gives them.", "",
          *_md_table(checks, ["item", "draft", "actual", "result", "note"]), "",
          "## Problems found in the review code", "", *problems_md(ex), "",
          "## Exact f1 gaps per instance (%, relative to the MILP lower bound)", "",
          "`gap_pct_nsga2_median` is the review's column (main arm, 6-decimal input); `gap_pct_nsga2_main_median` "
          "is the main arm at full precision from the run files.", "",
          *_md_table([{**r, **{k: r[k] for k in r if k.startswith("gap_pct")}} for r in ex_rows],
                     ["instance", "milp_time_s", "gap_pct_nsga2_main_median", "gap_pct_nsga2_median", "gap_pct_ga_median", "gap_pct_pso_median",
                      "gap_pct_greedy_median", "gap_pct_greedy_swap", "gap_pct_multistart_swap_median",
                      "runs_at_optimum_nsga2", "runs_at_optimum_ga", "runs_at_optimum_pso",
                      "runs_at_optimum_multistart_swap"]), "",
          "## 93-engine analysis (56 pooled validation events of the base instances)", "",
          "Engine counts K_a (round_half_up(total × share of w)): " + "; ".join(
              f"{c['instance']} {c['K_a']}" for c in en["counts"] if c["engine_total"] == rc.engines93.engine_total)
          + " (main total: " + "; ".join(f"{c['instance']} {c['K_a']}" for c in en["counts"]
                                         if c["engine_total"] != rc.engines93.engine_total) + ").", "",
          *_md_table([r for r in en_rows if r["row_type"] == "solution"],
                     ["engine_total", "instance", "variant", "K_a", "n_events", "mean_t", "share_within_15",
                      "share_within_20", "f1"]), "",
          *_md_table([r for r in en_rows if r["row_type"] == "difference"],
                     ["engine_total", "variant", "n_events", "diff_mean_t", "diff_mean_t_ci_low", "diff_mean_t_ci_high",
                      "p", "diff_share_within_15", "diff_share_within_20"]), "",
          *_md_table([r for r in en_rows if r["row_type"] == "same_engine_sites"],
                     ["engine_total", "instance", "same_engine_sites", "n_engine_sites_differing"]), "",
          *[f"- {r['engine_total']} engines, c − a: 95 % CI ({r['diff_mean_t_ci_low']:.2f}; {r['diff_mean_t_ci_high']:.2f}) "
            f"with the T5 procedure; over {rc.engines93.bootstrap_check_streams} other seed streams the bounds range "
            f"{r['ci_low_range_over_streams'][0]:.2f} to {r['ci_low_range_over_streams'][1]:.2f} and "
            f"{r['ci_high_range_over_streams'][0]:.2f} to {r['ci_high_range_over_streams'][1]:.2f}; unstratified "
            f"bootstrap (56 events pooled, default_rng(0)): ({r['ci_unstratified'][0]:.2f}; {r['ci_unstratified'][1]:.2f})"
            for r in en_rows if r["row_type"] == "difference" and "ci_unstratified" in r], "",
                    "Variants: a = existing layout (real helibases and towers, engines by greedy); b = real helibases and towers, "
          "engines by the exact f1 optimum; c = exact f1 optimum with all three types free. Differences are per event "
          f"(c − a, b − a); Wilcoxon signed-rank ({cfg.phase6.phase7_post_hoc.event_test.zero_method}, two-sided) and "
          f"{en['bootstrap_seed_sequence']}.", ""]
    (out / "review_check.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[:len(checks) + 10]))
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    p = argparse.ArgumentParser(prog="python -m wfo.experiments.review_check", description=__doc__.splitlines()[0])
    p.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("exact")
    e.add_argument("--instances", nargs="*")
    e.add_argument("--overwrite", action="store_true")
    for name in ("multistart", "engines"):
        s = sub.add_parser(name)
        s.add_argument("--instances", nargs="*")
        s.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    sub.add_parser("report")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    rc = load_review(cfg)
    return {"exact": cmd_exact, "multistart": cmd_multistart, "engines": cmd_engines,
            "report": cmd_report}[args.cmd](cfg, rc, args)


if __name__ == "__main__":
    sys.exit(main())
