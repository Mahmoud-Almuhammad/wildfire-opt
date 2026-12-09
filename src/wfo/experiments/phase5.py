"""Phase 5: normalisation, tuning, budget study, final runs and report.

    python -m wfo.experiments.phase5 normalise [--scenario S ...] [--check]
    python -m wfo.experiments.phase5 tune [--jobs N]
    python -m wfo.experiments.phase5 budget [--jobs N]
    python -m wfo.experiments.phase5 run --scenario S --budget B [--jobs N]
    python -m wfo.experiments.phase5 report --budget B

Tuning and the budget study use only the tuning instance (algorithms.yaml tuning.scenario). Every run is
seeded and saved to results/runs/phase5/<stage>/; summaries go to results/summary/phase5_summary.json
(one key per stage) and phase5_tuning.csv; figures to results/figures/phase5_*.png. Runs are independent,
so --jobs only changes the wall time.
"""

from __future__ import annotations

import argparse
import itertools
import json
import logging
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from wfo.config import ALGORITHMS_FILE, default_config_dir, load_all, require

log = logging.getLogger(__name__)

SEARCHERS = ("ga", "nsga2", "pso")
BASELINES_RANDOM = ("random_search",)
DETERMINISTIC = ("greedy", "existing_anchored")
_CACHE: dict = {}


# ---------------------------------------------------------------- jobs


def _context(config_dir: str, scenario: str):
    key = (config_dir, scenario)
    if key not in _CACHE:
        from wfo.model.instance import load_instance

        cfg = load_all(config_dir)
        _CACHE[key] = (cfg, load_instance(cfg.path(cfg.scenarios.scenarios[scenario].instance)))
    return _CACHE[key]


def _job(spec: dict) -> dict:
    from wfo.algorithms.runner import run

    cfg, inst = _context(spec["config_dir"], spec["scenario"])
    rec = run(spec["algorithm"], inst, spec["scenario"], spec["seed"], spec["budget"], cfg,
              overrides=spec.get("overrides"), reference_points=spec.get("reference_points"),
              seed_selection=spec.get("seed_selection"))
    rec["tag"] = spec.get("tag", "")
    out = Path(spec["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return {k: rec[k] for k in ("algorithm", "scenario", "seed", "budget", "evaluations", "hv", "archive_size",
                                "spread", "best_per_weight", "wall_time_s")} | {
        "tag": rec["tag"], "convergence": rec["convergence"], "file": spec["out"]}


def run_jobs(specs: list[dict], jobs: int) -> list[dict]:
    t0 = time.perf_counter()
    if jobs <= 1:
        results = []
        for i, s in enumerate(specs, 1):
            results.append(_job(s))
            log.info("%d/%d %s %s seed %s (%.0f s)", i, len(specs), s["algorithm"], s.get("tag", ""), s["seed"],
                     time.perf_counter() - t0)
        return results
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        results = []
        for i, r in enumerate(ex.map(_job, specs), 1):
            results.append(r)
            if i % max(1, len(specs) // 20) == 0 or i == len(specs):
                log.info("%d/%d done (%.0f s)", i, len(specs), time.perf_counter() - t0)
        return results


# ---------------------------------------------------------------- summary file


def _update_summary(cfg, key: str, value, path=None) -> None:
    path = cfg.path(path or cfg.paths.outputs.phase5_summary)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[key] = value
    data["updated_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def _read_summary(cfg) -> dict:
    path = cfg.path(cfg.paths.outputs.phase5_summary)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _stats(values) -> dict:
    v = np.asarray(values, dtype=float)
    q25, q50, q75 = np.quantile(v, [0.25, 0.5, 0.75])
    return {"median": float(q50), "iqr": float(q75 - q25), "min": float(v.min()), "max": float(v.max()), "n": len(v)}


# ---------------------------------------------------------------- stages


def cmd_normalise(cfg, args) -> int:
    from wfo.algorithms.normalisation import reference_bounds

    scenarios = args.scenario or list(cfg.algorithms.final_runs.scenarios)
    out, bad = {}, []
    for sc in scenarios:
        _, inst = _context(str(cfg.config_dir), sc)
        b = reference_bounds(cfg, sc, inst)
        out[sc] = b
        print(f"{sc}:  # {b['n_feasible']} feasible reference solutions "
              f"({b['sources']['random_feasible']}/{b['sources']['random_total']} random + greedy + existing-anchored)")
        print(f"    normalisation: {{ideal: [{b['ideal'][0]!r}, {b['ideal'][1]!r}], "
              f"nadir: [{b['nadir'][0]!r}, {b['nadir'][1]!r}]}}")
        stored = cfg.scenarios.scenarios[sc].normalisation
        if args.check:
            ok = stored is not None and np.allclose(stored.ideal, b["ideal"], rtol=1e-12) and \
                np.allclose(stored.nadir, b["nadir"], rtol=1e-12)
            print(f"    stored values {'match' if ok else 'DO NOT match'}")
            bad += [] if ok else [sc]
    _update_summary(cfg, "normalisation", out)
    return 1 if bad else 0


def tuning_specs(cfg, runs_dir: Path) -> list[dict]:
    tc = cfg.algorithms.tuning
    specs = []
    for alg in SEARCHERS:
        grid = getattr(tc.grid, alg)
        keys = sorted(grid)
        for values in itertools.product(*(grid[k] for k in keys)):
            ov = {k: (int(v) if k in ("pop_size", "swarm_size") else float(v)) for k, v in zip(keys, values)}
            tag = "_".join(f"{k}={ov[k]:g}" for k in keys)
            for seed in tc.seeds:
                specs.append({"algorithm": alg, "scenario": tc.scenario, "seed": seed, "budget": tc.budget,
                              "overrides": ov, "tag": tag, "config_dir": str(cfg.config_dir),
                              "out": str(runs_dir / "tuning" / f"{alg}__{tc.scenario}__{tag}__seed{seed}.json")})
    return specs


def cmd_tune(cfg, args) -> int:
    import csv

    runs_dir = cfg.path(cfg.paths.outputs.phase5_runs)
    specs = tuning_specs(cfg, runs_dir)
    log.info("tuning: %d runs on %s", len(specs), cfg.algorithms.tuning.scenario)
    results = run_jobs(specs, args.jobs)
    rows, chosen = [], {}
    for alg in SEARCHERS:
        by_tag: dict = {}
        for r, s in zip(results, specs):
            if r["algorithm"] == alg:
                by_tag.setdefault(r["tag"], {"overrides": s["overrides"], "hv": [], "size": []})
                by_tag[r["tag"]]["hv"].append(r["hv"])
                by_tag[r["tag"]]["size"].append(r["archive_size"])
        ranked = []
        for tag, d in by_tag.items():
            st = _stats(d["hv"])
            row = {"algorithm": alg, "config": tag, **{f"hv_{k}": v for k, v in st.items()},
                   "archive_size_median": float(np.median(d["size"])), **d["overrides"]}
            rows.append(row)
            ranked.append((-st["median"], st["iqr"], tag, d["overrides"], row))
        ranked.sort(key=lambda x: (x[0], x[1]))
        chosen[alg] = {"config": ranked[0][2], "values": ranked[0][3], "hv_median": -ranked[0][0],
                       "hv_iqr": ranked[0][1]}
        for rank, item in enumerate(ranked, 1):
            item[4]["rank"] = rank
    out = cfg.path(cfg.paths.outputs.phase5_tuning)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["algorithm", "rank", "config", "hv_median", "hv_iqr", "hv_min", "hv_max", "hv_n", "archive_size_median",
              "pop_size", "mutation_prob_var_per_n", "swarm_size", "velocity_clamp"]
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in sorted(rows, key=lambda r: (SEARCHERS.index(r["algorithm"]), r["rank"])):
            w.writerow(row)
    tc = cfg.algorithms.tuning
    _update_summary(cfg, "tuning", {"scenario": tc.scenario, "budget": tc.budget, "seeds": list(tc.seeds),
                                    "rule": "max median archive HV, ties -> lower IQR", "chosen": chosen,
                                    "table": cfg.rel(out)})
    for alg, c in chosen.items():
        print(f"{alg}: {c['values']}  (median HV {c['hv_median']:.5f}, IQR {c['hv_iqr']:.5f})")
    return 0


def _check_tuned(cfg) -> None:
    for alg, keys in (("ga", ("pop_size", "mutation_prob_var_per_n")), ("nsga2", ("pop_size", "mutation_prob_var_per_n")),
                      ("pso", ("swarm_size", "velocity_clamp"))):
        for k in keys:
            require(getattr(getattr(cfg.algorithms, alg), k), ALGORITHMS_FILE, f"{alg}.{k}")


def propose_budget(curves: dict[str, np.ndarray], checkpoints: np.ndarray, tolerance: float, round_to: int) -> dict:
    """curves: algorithm -> (n_seeds, n_checkpoints) HV. Per algorithm the smallest checkpoint where the median
    HV >= (1 - tolerance) * median HV at the last checkpoint; B = max over algorithms, rounded up."""
    per = {}
    for alg, H in curves.items():
        med = np.median(H, axis=0)
        target = (1.0 - tolerance) * med[-1]
        per[alg] = int(checkpoints[np.flatnonzero(med >= target)[0]])
    raw = max(per.values())
    return {"per_algorithm": per, "raw": raw, "proposed_B": int(math.ceil(raw / round_to) * round_to)}


def cmd_budget(cfg, args) -> int:
    _check_tuned(cfg)
    bs, sc = cfg.algorithms.budget_study, cfg.algorithms.tuning.scenario
    runs_dir = cfg.path(cfg.paths.outputs.phase5_runs) / "budget"
    specs = [{"algorithm": alg, "scenario": sc, "seed": seed, "budget": bs.max_evaluations, "tag": "budget",
              "config_dir": str(cfg.config_dir), "out": str(runs_dir / f"{alg}__{sc}__seed{seed}.json")}
             for alg in SEARCHERS + BASELINES_RANDOM for seed in bs.seeds]
    log.info("budget study: %d runs x %d evaluations on %s", len(specs), bs.max_evaluations, sc)
    results = run_jobs(specs, args.jobs)
    every = cfg.algorithms.common.log_every_evaluations
    checkpoints = np.arange(every, bs.max_evaluations + 1, every)
    curves = {}
    for alg in SEARCHERS + BASELINES_RANDOM:
        rows = []
        for r in results:
            if r["algorithm"] == alg:
                d = {c["evaluations"]: c["hv"] for c in r["convergence"]}
                rows.append([d[c] for c in checkpoints])
        curves[alg] = np.asarray(rows)
    prop = propose_budget({a: curves[a] for a in SEARCHERS}, checkpoints, bs.tolerance, bs.round_to)
    from wfo.viz.phase5 import convergence_figure

    fig = cfg.path(cfg.paths.outputs.phase5_convergence)
    convergence_figure(curves, checkpoints, prop | {"tolerance": bs.tolerance}, sc, fig)
    med = {a: np.median(c, axis=0) for a, c in curves.items()}
    summary = {"scenario": sc, "max_evaluations": bs.max_evaluations, "seeds": list(bs.seeds),
               "tolerance": bs.tolerance, "round_to": bs.round_to, **prop, "figure": cfg.rel(fig),
               "median_hv_at": {a: {str(int(c)): float(m[list(checkpoints).index(c)])
                                    for c in checkpoints if c % 5000 == 0} for a, m in med.items()},
               "final_hv": {a: _stats(c[:, -1]) for a, c in curves.items()}}
    _update_summary(cfg, "budget_study", summary)
    print(json.dumps({k: summary[k] for k in ("per_algorithm", "raw", "proposed_B")}))
    for a in curves:
        print(f"{a}: median HV at 100k {summary['final_hv'][a]['median']:.5f}")
    return 0


def cmd_run(cfg, args) -> int:
    _check_tuned(cfg)
    runs_dir = cfg.path(cfg.paths.outputs.phase5_runs) / "final"
    fr = cfg.algorithms.final_runs
    allsum = _read_summary(cfg).get("final_runs", {})
    for sc in args.scenario or list(fr.scenarios):
        specs = [{"algorithm": alg, "scenario": sc, "seed": seed, "budget": args.budget, "tag": "final",
                  "config_dir": str(cfg.config_dir), "out": str(runs_dir / f"{alg}__{sc}__seed{seed}.json")}
                 for alg in SEARCHERS + BASELINES_RANDOM for seed in fr.seeds]
        specs += [{"algorithm": alg, "scenario": sc, "seed": 0, "budget": None, "tag": "final",
                   "config_dir": str(cfg.config_dir), "out": str(runs_dir / f"{alg}__{sc}.json")}
                  for alg in DETERMINISTIC]
        log.info("final runs on %s: %d runs, budget %d", sc, len(specs), args.budget)
        results = run_jobs(specs, args.jobs)
        block = {"budget": args.budget, "seeds": list(fr.seeds), "algorithms": {}}
        for alg in SEARCHERS + BASELINES_RANDOM + DETERMINISTIC:
            rs = [r for r in results if r["algorithm"] == alg]
            block["algorithms"][alg] = {
                "hv": _stats([r["hv"] for r in rs]), "archive_size": _stats([r["archive_size"] for r in rs]),
                "spread_f1": _stats([r["spread"]["f1"] for r in rs]), "spread_f2": _stats([r["spread"]["f2"] for r in rs]),
                "evaluations": sorted({r["evaluations"] for r in rs}),
                "wall_time_s": _stats([r["wall_time_s"] for r in rs]),
                "best_per_weight_median": [
                    float(np.median([r["best_per_weight"][m]["value"] for r in rs
                                     if r["best_per_weight"][m]["value"] is not None]))
                    if any(r["best_per_weight"][m]["value"] is not None for r in rs) else None
                    for m in range(len(rs[0]["best_per_weight"]))],
                "files": [cfg.rel(r["file"]) for r in rs]}
        allsum[sc] = block
        _update_summary(cfg, "final_runs", allsum)
        for alg, b in block["algorithms"].items():
            print(f"{sc} {alg:<18} HV median {b['hv']['median']:.5f} (IQR {b['hv']['iqr']:.5f}); archive "
                  f"{b['archive_size']['median']:.0f}; spreads {b['spread_f1']['median']:.3f} / "
                  f"{b['spread_f2']['median']:.3f}; evaluations {b['evaluations']}")
    return 0


def cmd_report(cfg, args) -> int:
    summary = _read_summary(cfg)
    final = summary.get("final_runs", {})
    tuning_sc = cfg.algorithms.tuning.scenario
    check = {"rule": "pre-registered (decisions.md 2026-12-07): revisit f2 if the tuned NSGA-II on the tuning "
                     "instance at the proposed B has < 5 distinct non-dominated solutions or a normalised spread "
                     "< 5 % in either objective (median over the final-run seeds)", "budget": args.budget}
    for sc, blk in final.items():
        if blk["budget"] != args.budget:
            raise SystemExit(f"final runs for {sc} used budget {blk['budget']}, not {args.budget}")
        n = blk["algorithms"]["nsga2"]
        res = {"archive_size_median": n["archive_size"]["median"], "spread_f1_median": n["spread_f1"]["median"],
               "spread_f2_median": n["spread_f2"]["median"]}
        res["revisit_f2"] = bool(res["archive_size_median"] < 5 or res["spread_f1_median"] < 0.05
                                 or res["spread_f2_median"] < 0.05)
        check[sc] = {**res, "role": "pre-registered check" if sc == tuning_sc else "information only"}
    _update_summary(cfg, "f2_check", check)
    from wfo.viz.phase5 import fronts_figure

    fig = cfg.path(cfg.paths.outputs.phase5_fronts)
    fronts_figure(cfg, final, fig)
    print(json.dumps(check, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase5", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("normalise")
    p.add_argument("--scenario", action="append")
    p.add_argument("--check", action="store_true", help="compare with the values stored in scenarios.yaml")
    for name in ("tune", "budget"):
        sub.add_parser(name).add_argument("--jobs", type=int, default=1)
    p = sub.add_parser("run")
    p.add_argument("--scenario", action="append")
    p.add_argument("--budget", type=int, required=True)
    p.add_argument("--jobs", type=int, default=1)
    p = sub.add_parser("report")
    p.add_argument("--budget", type=int, required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"normalise": cmd_normalise, "tune": cmd_tune, "budget": cmd_budget, "run": cmd_run,
            "report": cmd_report}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
