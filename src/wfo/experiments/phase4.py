"""Phase 4: f1-f2 conflict test, pilot NSGA-II and baselines (report only; no decision).

    python -m wfo.experiments.phase4 --config-dir configs [--scenario mugla_ref]

For each scenario in scenarios.yaml ``phase4.scenarios``:

* evaluation speed (single solutions and batches of 100)
* conflict: n_random uniform random keys -> Spearman rho(f1, f2), rho(f1, f2_alt), on all solutions and on
  the best top_frac by f1; pilot NSGA-II (pymoo defaults, untuned) for (f1, f2) and (f1, f2_alt), one run
  per pilot seed, pilot_evaluations evaluations each: distinct feasible non-dominated selections in the
  final population and the normalised spread of each objective on that front
  ((front max - front min) / (max - min over the random solutions))
* baselines: random search, greedy, existing-anchored greedy

Writes results/summary/phase4_conflict.json, results/summary/phase4_baselines.json, one figure per scenario
and one run log per method x scenario x seed under results/runs/phase4/.
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from wfo.algorithms import baselines
from wfo.config import ProjectConfig, default_config_dir, load_all
from wfo.model.problem import EvaluationCounter, Problem, load_problem

log = logging.getLogger(__name__)

PAIRS = (("f1", "f2"), ("f1", "f2_alt"))
SPEED_SINGLE = 200     # single evaluations timed
SPEED_BATCH = 100      # batch size timed
SPEED_REPEATS = 10


def evaluation_speed(problem: Problem, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    X = rng.random((SPEED_SINGLE, problem.n_var))
    saved = problem.counter
    problem.counter = EvaluationCounter()
    t0 = time.perf_counter()
    for x in X:
        problem.evaluate(x)
    single = (time.perf_counter() - t0) / SPEED_SINGLE
    Xb = rng.random((SPEED_BATCH, problem.n_var))
    t0 = time.perf_counter()
    for _ in range(SPEED_REPEATS):
        problem.evaluate(Xb)
    batch = (time.perf_counter() - t0) / (SPEED_REPEATS * SPEED_BATCH)
    n = problem.counter.n_evaluations
    problem.counter = saved
    return {"single_ms": single * 1e3, "single_per_s": 1.0 / single, f"batch{SPEED_BATCH}_ms_per_solution": batch * 1e3,
            f"batch{SPEED_BATCH}_per_s": 1.0 / batch, "evaluations_timed": n}


def spearman(a: np.ndarray, b: np.ndarray) -> float | None:
    from scipy.stats import spearmanr

    if np.ptp(a) == 0 or np.ptp(b) == 0:
        return None  # undefined for a constant series
    return float(spearmanr(a, b).statistic)


def random_sample(problem: Problem, n: int, seed: int):
    problem.counter = EvaluationCounter(budget=n, on_exhausted="raise")
    X = np.random.default_rng(seed).random((n, problem.n_var))
    return X, problem.evaluate(X)


def correlations(ev, top_frac: float) -> dict:
    n_top = max(2, int(round(top_frac * len(ev))))
    top = np.argsort(ev.f1, kind="stable")[:n_top]
    out = {"n": len(ev), "n_top": n_top, "feasible_share": float(ev.feasible.mean())}
    for name in ("f2", "f2_alt"):
        out[f"rho_f1_{name}"] = spearman(ev.f1, getattr(ev, name))
        out[f"rho_f1_{name}_top"] = spearman(ev.f1[top], getattr(ev, name)[top])
    feas = np.flatnonzero(ev.feasible)
    if feas.size >= 3:
        for name in ("f2", "f2_alt"):
            out[f"rho_f1_{name}_feasible"] = spearman(ev.f1[feas], getattr(ev, name)[feas])
    out["ranges"] = {name: [float(getattr(ev, name).min()), float(getattr(ev, name).max())]
                     for name in ("f1", "f2", "f2_alt", "coverage")}
    return out


def _lookup(pp, X: np.ndarray):
    """Evaluations of rows of X recorded in the PymooProblem archive (exact key match)."""
    from wfo.model.problem import Evaluation

    keys = np.vstack([x for x, _ in pp.archive])
    allev = Evaluation.concat([e for _, e in pp.archive])
    index = {k.tobytes(): i for i, k in enumerate(keys)}
    try:
        rows = [index[x.tobytes()] for x in X]
    except KeyError:
        raise RuntimeError("a final-population solution was never evaluated through the counter") from None
    return allev.take(np.asarray(rows))


def pilot_nsga2(problem: Problem, objectives: tuple[str, str], budget: int, seed: int, ranges: dict) -> dict:
    """pymoo NSGA-II with its default operators and population size (untuned pilot)."""
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.optimize import minimize

    from wfo.model.pymoo_problem import PymooProblem

    t0 = time.perf_counter()
    problem.counter = EvaluationCounter(budget=budget, on_exhausted="stop")
    pp = PymooProblem(problem, objectives)
    algorithm = NSGA2()
    res = minimize(pp, algorithm, termination=("n_evals", budget), seed=seed, verbose=False)
    X = np.clip(res.pop.get("X"), 0.0, 1.0)
    ev = _lookup(pp, X)  # values of the final population from the evaluation archive (no re-evaluation)
    sel = problem.decode(X)
    front = baselines._front(problem, sel, ev, objectives)
    spread = {}
    for name in objectives:
        lo, hi = ranges[name]
        vals = [f[name] for f in front]
        spread[name] = (float((max(vals) - min(vals)) / (hi - lo)) if vals and hi > lo else None)
    return {
        "method": f"nsga2_pilot_{'_'.join(objectives)}", "seed": seed, "objectives": list(objectives),
        "pop_size": int(algorithm.pop_size), "operators": "pymoo NSGA2 defaults (FloatRandomSampling, SBX, PM)",
        "budget": budget, "evaluations": problem.counter.n_evaluations,
        "n_feasible_final_pop": int(ev.feasible.sum()), "n_distinct_nd": len(front),
        "normalised_spread": spread, "front": front, "time_s": time.perf_counter() - t0,
    }


def _write_run(runs_dir: Path, name: str, record: dict) -> None:
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / f"{name}.json").write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")


def run_scenario(cfg: ProjectConfig, scenario: str) -> tuple[dict, dict, dict]:
    p4, P = cfg.scenarios.phase4, cfg.paths.outputs
    runs_dir = cfg.path(P.phase4_runs)
    problem = load_problem(cfg, scenario)
    inst = problem.instance
    info = {"instance": cfg.rel(cfg.path(cfg.scenarios.scenarios[scenario].instance)), "n_cells": inst.n_cells,
            "n_candidates": problem.n, "K": problem.K, "coverage_min": problem.coverage_min,
            "existing_tower_coverage": problem.existing_coverage,
            "existing": {"heli": int(inst.heli_existing.sum()), "engine": int(inst.engine_existing.sum()),
                         "tower": int(inst.tower_existing.sum())},
            "growth_factor": {"min": float(problem.growth.min()), "max": float(problem.growth.max()),
                              "share_slope_above_cap": float(np.mean(inst.cell_slope_deg > problem.params.slope_cap_deg))
                              if problem.params.slope_cap_deg is not None else None}}
    log.info("%s: %s", scenario, info)
    speed = evaluation_speed(problem, p4.seed)
    log.info("%s speed: %s", scenario, speed)

    X, ev = random_sample(problem, p4.n_random, p4.seed)
    corr = correlations(ev, p4.top_frac)
    log.info("%s correlations: %s", scenario, {k: v for k, v in corr.items() if k.startswith("rho")})
    pilots = {}
    for objectives in PAIRS:
        key = "_".join(objectives)
        pilots[key] = []
        for seed in p4.pilot_seeds:
            r = pilot_nsga2(problem, objectives, p4.pilot_evaluations, seed, corr["ranges"])
            _write_run(runs_dir, f"{r['method']}__{scenario}__seed{seed}", {"scenario": scenario, **r})
            pilots[key].append(r)
            log.info("%s NSGA-II %s seed %d: %d distinct ND, spread %s, %d evaluations", scenario, key, seed,
                     r["n_distinct_nd"], r["normalised_spread"], r["evaluations"])
    conflict = {"info": info, "random": corr, "random_points": {n: getattr(ev, n).tolist() for n in
                                                                 ("f1", "f2", "f2_alt", "coverage", "g")},
                "pilot_nsga2": pilots}

    rs = baselines.random_search(problem, p4.random_search_evaluations, p4.seed)
    _write_run(runs_dir, f"random_search__{scenario}__seed{p4.seed}", {"scenario": scenario, **rs})
    problem.counter = EvaluationCounter()
    gr = baselines.greedy(problem)
    _write_run(runs_dir, f"greedy__{scenario}", {"scenario": scenario, **gr})
    problem.counter = EvaluationCounter()
    ea = baselines.existing_anchored(problem)
    _write_run(runs_dir, f"existing_anchored__{scenario}", {"scenario": scenario, **ea})
    base = {"info": info, "evaluation_speed": speed, "random_search": rs, "greedy": gr, "existing_anchored": ea}
    return conflict, base, {"scenario": scenario}


def _summary_line(name: str, r: dict) -> str:
    if r is None:
        return f"  {name:<22} none feasible"
    return (f"  {name:<22} f1 {r['f1']:8.3f}  f2 {r['f2']:10.2f}  f2_alt {r['f2_alt']:.4f}  coverage {r['coverage']:.4f}"
            f"  violation {r['violation']:.4f}")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase4", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    parser.add_argument("--scenario", action="append", help="limit to these scenarios (default: phase4.scenarios)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    scenarios = args.scenario or list(cfg.scenarios.phase4.scenarios)
    P = cfg.paths.outputs
    header = {"created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "command": "python -m wfo.experiments.phase4 " + " ".join(sys.argv[1:] if argv is None else argv),
              "python": platform.python_version(), "phase4_config": cfg.scenarios.phase4.__dict__,
              "model": {"delta_tower": cfg.scenarios.model.detection_delay_min.with_tower,
                        "delta_none": cfg.scenarios.model.detection_delay_min.without_tower,
                        "threshold_min": cfg.scenarios.model.coverage_threshold_min,
                        "burned_area": cfg.scenarios.model.burned_area.__dict__,
                        "tower_constraint": cfg.scenarios.model.tower_constraint.reference}}
    conflict, base = {**header, "scenarios": {}}, {**header, "scenarios": {}}
    from wfo.viz.conflict import conflict_figure

    for sc in scenarios:
        c, b, _ = run_scenario(cfg, sc)
        conflict["scenarios"][sc], base["scenarios"][sc] = c, b
        fig = cfg.path(P.conflict_figure.format(scenario=sc))
        conflict_figure(c, b, sc, fig)
        c["figure"] = cfg.rel(fig)
    for key, path in (("conflict", P.phase4_conflict), ("baselines", P.phase4_baselines)):
        out = cfg.path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"conflict": conflict, "baselines": base}[key], indent=1, ensure_ascii=False),
                       encoding="utf-8")

    for sc in scenarios:
        c, b = conflict["scenarios"][sc], base["scenarios"][sc]
        r = c["random"]
        print(f"\n== {sc}: {b['info']['n_cells']} cells, K = {b['info']['K']}, c = {b['info']['coverage_min']:.4f}")
        print("speed:", {k: round(v, 3) for k, v in b["evaluation_speed"].items()})
        print(f"random {r['n']}: feasible {r['feasible_share']:.1%}; rho(f1,f2) {r['rho_f1_f2']:.3f} "
              f"(top {r['n_top']}: {r['rho_f1_f2_top']}); rho(f1,f2_alt) {r['rho_f1_f2_alt']:.3f} "
              f"(top: {r['rho_f1_f2_alt_top']})")
        for key, runs in c["pilot_nsga2"].items():
            print(f"NSGA-II pilot {key}: distinct ND " + ", ".join(str(x["n_distinct_nd"]) for x in runs)
                  + "; spread " + "; ".join(json.dumps({k: (round(v, 3) if v is not None else None)
                                                       for k, v in x["normalised_spread"].items()}) for x in runs))
        rs = b["random_search"]
        print(f"baselines (random search: {rs['evaluations']} evaluations, {rs['n_feasible']} feasible; "
              f"greedy {b['greedy']['evaluations']}; existing-anchored {b['existing_anchored']['evaluations']}):")
        print(_summary_line("random best feasible", rs["best_feasible_f1"]))
        print(_summary_line("greedy", b["greedy"]))
        print(_summary_line("existing-anchored", b["existing_anchored"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
