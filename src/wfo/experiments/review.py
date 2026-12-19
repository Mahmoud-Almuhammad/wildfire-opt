"""Review analyses (2026-12-14; docs/review.md). Labelled **post hoc (review)**: decided after every Phase 6-7
result was known; they add context and do not replace any pre-registered result.

    python -m wfo.experiments.review friedman
        Friedman and Nemenyi with the 4 sub-regions as blocks (the 12 instances share data within a sub-region),
        from results/tables/S3_hv_descriptive.csv; exact Friedman p by enumeration. No run files needed.
        -> results/review/X1_friedman_subregion_blocks.{csv,md}

    python -m wfo.experiments.review baselines [--instances R1_base ...] [--time-limit 1800] [--seeds 100 101 ...]
        Exact f1 optimum (MILP, HiGHS via scipy), greedy + swap local search and an equal-budget multi-start swap
        search on the Phase 6 test instances; gap of every method's best f1 to the optimum, with GA / PSO / NSGA-II
        taken from results/summary/phase6b_sanity.csv (main arm; median over 20 seeds of each run's best f1).
        Needs the instance files under data/processed (git-ignored).
        -> results/review/X2_f1_optimality_gap.{csv,md}, results/review/review_baselines.json

    python -m wfo.experiments.review synthetic [--seeds ...]
        The same f1 gap comparison on synthetic_medium (generated on the fly, no data files needed); GA, PSO and
        NSGA-II are rerun with the tuned settings. Illustration only, not a result about Muğla.
        -> results/review/X3_synthetic_medium_f1_gap.{csv,md}

    python -m wfo.experiments.review report
        Rebuilds X1, X2 and X3 from results/tables/S3_hv_descriptive.csv, results/review/review_baselines.json and
        results/review/review_summary.json without solving anything again.

Every computing command records its output in results/review/review_summary.json.
"""

from __future__ import annotations

import argparse
import itertools
import json
import logging
import math
import sys
import time
from pathlib import Path

import numpy as np

from wfo.config import default_config_dir, load_all

log = logging.getLogger(__name__)

LABEL = "post hoc (review 2026-12-14)"
MAIN_ALGS = ("nsga2", "ga", "pso")
OUT_DIR = "results/review"
SUMMARY = f"{OUT_DIR}/review_summary.json"
BASELINES_JSON = f"{OUT_DIR}/review_baselines.json"
# arm of results/summary/phase6b_sanity.csv that each method is read from (the NSGA-II greedy-seeded arm has its
# own rows with algorithm = nsga2 and is never used here)
SANITY_ARM = {"nsga2": "main", "ga": "main", "pso": "main", "greedy": "greedy", "random_search": "random"}


# ---------------------------------------------------------------- Friedman with sub-region blocks


def exact_friedman_p(ranks: np.ndarray) -> float:
    """Exact p of the Friedman statistic for an (n blocks x k) rank table without ties: share of the (k!)^n
    equally likely rank configurations under H0 whose statistic is >= the observed one."""
    ranks = np.asarray(ranks, float)
    n, k = ranks.shape
    if n * math.log(math.factorial(k)) > math.log(5e6):
        raise ValueError(f"exact enumeration too large for n = {n}, k = {k}")
    obs = _stat_from_sums(ranks.sum(axis=0), n, k)
    perms = [tuple(p) for p in itertools.permutations(range(1, k + 1))]
    # distribution of the column rank sums under H0: add one block at a time
    dist = {tuple([0] * k): 1}
    for _ in range(n):
        new: dict = {}
        for s, c in dist.items():
            for p in perms:
                key = tuple(a + b for a, b in zip(s, p))
                new[key] = new.get(key, 0) + c
        dist = new
    total = len(perms) ** n
    hits = sum(c for s, c in dist.items() if _stat_from_sums(np.asarray(s, float), n, k) >= obs - 1e-9)
    return hits / total


def _stat_from_sums(s: np.ndarray, n: int, k: int) -> float:
    return 12.0 / (n * k * (k + 1)) * float((s ** 2).sum()) - 3.0 * n * (k + 1)


def friedman_subregion_rows(cfg) -> tuple[list[dict], dict]:
    """Friedman + Nemenyi on median HV with the sub-regions as blocks: one analysis per resource level (N = 4)
    and one on ranks averaged over the three levels of each sub-region (N = 4)."""
    import csv

    from scipy.stats import chi2, rankdata

    from wfo.experiments.phase7 import friedman_nemenyi, nemenyi_cd

    alpha = cfg.phase6.statistics.alpha
    path = cfg.path(cfg.paths.outputs.tables_dir) / "S3_hv_descriptive.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    med = {(r["instance"], r["algorithm"]): float(r["hv_median"]) for r in rows if r["arm"] == "main"}
    inst = {i.name: (i.sub_region, i.level) for i in cfg.phase6.instances}
    regions = sorted({s for s, _ in inst.values()})
    levels = list(dict.fromkeys(lv for _, lv in inst.values()))
    out, summary = [], {"label": LABEL, "source": cfg.rel(path), "alpha": alpha, "analyses": {}}

    def emit(name, table, blocks):
        fn = friedman_nemenyi(table, list(MAIN_ALGS), alpha)
        ranks = np.asarray(fn["ranks"])
        exact = exact_friedman_p(ranks) if not np.any(ranks % 1) else None
        summary["analyses"][name] = {**{k: fn[k] for k in ("n_blocks", "k", "chi2", "p", "cd", "mean_rank")},
                                     "exact_p": exact, "blocks": blocks}
        out.append({"label": LABEL, "analysis": name, "test": "Friedman", "n_blocks": fn["n_blocks"], "k": fn["k"],
                    "chi2": fn["chi2"], "p_asymptotic": fn["p"], "p_exact": exact, "a": None, "b": None,
                    "rank_difference": None, "cd": None, "significant": (exact if exact is not None else fn["p"]) < alpha})
        for pr in fn["pairs"]:
            out.append({"label": LABEL, "analysis": name, "test": "Nemenyi", "n_blocks": fn["n_blocks"], "k": fn["k"],
                        "chi2": None, "p_asymptotic": None, "p_exact": None, "a": pr["a"], "b": pr["b"],
                        "rank_difference": pr["rank_difference"], "cd": pr["cd"], "significant": pr["significant"]})

    for lv in levels:
        names = [n for n, (s, l) in inst.items() if l == lv]
        table = np.array([[med[(n, a)] for a in MAIN_ALGS] for n in names])
        emit(f"level_{lv}", table, names)
    # ranks averaged over the levels of each sub-region, then one Friedman over 4 blocks on those mean ranks
    avg = []
    for s in regions:
        names = [n for n, (r, _) in inst.items() if r == s]
        rk = np.mean([rankdata([-med[(n, a)] for a in MAIN_ALGS]) for n in names], axis=0)
        avg.append(-rk)  # friedman_nemenyi ranks "higher is better"; negated mean ranks keep the order
    emit("subregion_mean_rank", np.array(avg), regions)
    # reference: the pre-registered analysis treats the 12 instances as independent blocks
    all_names = list(inst)
    full = friedman_nemenyi(np.array([[med[(n, a)] for a in MAIN_ALGS] for n in all_names]), list(MAIN_ALGS), alpha)
    summary["reference_12_blocks"] = {k: full[k] for k in ("n_blocks", "chi2", "p", "cd")}
    k = len(MAIN_ALGS)
    summary["notes"] = {
        "cd_n4": nemenyi_cd(k, 4, alpha),
        "min_two_sided_p_wilcoxon_or_sign_n4": 2 * 0.5 ** 4,
        "chi2_max_n4": 4 * (k - 1), "p_asymptotic_at_max_n4": float(chi2.sf(4 * (k - 1), k - 1)),
    }
    return out, summary


def cmd_friedman(cfg, args) -> int:
    from wfo.experiments.phase7 import write_table

    rows, summary = friedman_subregion_rows(cfg)
    notes = [LABEL + "; decided after all Phase 6-7 results were known; does not replace T4 (pre-registered)",
             "blocks = the 4 sub-regions (R1-R4); the 3 resource levels of a sub-region share demand cells, "
             "candidates, travel times and validation events, so they are not independent blocks",
             "statistic = median final-archive HV over 20 seeds (main arm), source results/tables/S3_hv_descriptive.csv",
             "level_*: one Friedman per resource level (N = 4); subregion_mean_rank: ranks averaged over the 3 levels "
             "of each sub-region (N = 4)",
             "p_exact: exact Friedman p by enumeration of the (k!)^N rank configurations (only for untied ranks)",
             f"Nemenyi CD at N = 4: {summary['notes']['cd_n4']:.3f}; with N = 4 a Wilcoxon or sign test cannot reach "
             f"p < {summary['notes']['min_two_sided_p_wilcoxon_or_sign_n4']:.3f} (two-sided)"]
    info = write_table(cfg, "X1_friedman_subregion_blocks", rows,
                       "Friedman and Nemenyi with the 4 sub-regions as blocks (review)", notes, directory=OUT_DIR)
    _update(cfg, "friedman_subregion_blocks", {**summary, "table": info})
    print(json.dumps(summary, indent=1))
    return 0


# ---------------------------------------------------------------- f1 optimality gap


def _sanity(cfg) -> dict:
    """Median best f1 per (instance, algorithm, arm) from results/summary/phase6b_sanity.csv."""
    import csv

    path = cfg.path("results/summary/phase6b_sanity.csv")
    out = {}
    for r in csv.DictReader(path.open(encoding="utf-8")):
        if r["f1_min_median"]:
            out[(r["instance"], r["algorithm"], r["arm"])] = float(r["f1_min_median"])
    return out


def _phase6_medians(sanity: dict, name: str) -> dict:
    return {a: sanity.get((name, a, SANITY_ARM[a])) for a in MAIN_ALGS + ("greedy", "random_search")}


def _run_f1(cfg, name: str) -> dict:
    """Best f1 of each Phase 6 main-arm run (metrics.final.f1_min), if the run files are present
    (results/runs is git-ignored); {} otherwise."""
    out = {}
    d = cfg.path(cfg.paths.outputs.phase6_runs) / "main" / name
    for a in MAIN_ALGS:
        vals = {}
        for f in sorted(d.glob(f"{a}__seed*.json")) if d.exists() else []:
            rec = json.loads(f.read_text(encoding="utf-8"))
            vals[int(rec["seed"])] = float(rec["metrics"]["final"]["f1_min"])
        if vals:
            out[a] = vals
    return out


def run_baselines(cfg, instances, time_limit_s, seeds, budget) -> list[dict]:
    from wfo.algorithms import local_search, milp
    from wfo.model.problem import load_problem

    sanity = _sanity(cfg)
    results = []
    for name in instances:
        log.info("instance %s", name)
        rec = {"instance": name}
        m = milp.solve_f1(load_problem(cfg, name), time_limit_s=time_limit_s)
        rec["milp"] = {k: v for k, v in m.items()}
        gs = local_search.greedy_swap(load_problem(cfg, name))
        rec["greedy_swap"] = {k: gs[k] for k in ("f1", "f2", "feasible", "evaluations", "local_optimum", "selection",
                                                 "time_s")}
        rec["greedy_swap"]["greedy_f1"] = gs["greedy"]["f1"] if gs.get("greedy") else None
        ms = []
        for s in seeds:
            r = local_search.multistart_swap(load_problem(cfg, name), budget=budget, seed=s)
            ms.append({"seed": s, "best_f1": r["best"]["f1"] if r["best"] else None,
                       "feasible": r["best"]["feasible"] if r["best"] else None, "n_starts": r["n_starts"],
                       "time_s": r["time_s"]})
        rec["multistart_swap"] = ms
        rec["phase6_f1_min_median"] = _phase6_medians(sanity, name)
        rec["phase6_f1_min_per_seed"] = _run_f1(cfg, name)
        results.append(rec)
    return results


def gap_rows(results: list[dict]) -> list[dict]:
    from wfo.algorithms.milp import gap_to_optimum

    rows = []
    for rec in results:
        m = rec["milp"]
        base = {"label": LABEL, "instance": rec["instance"], "milp_status": m.get("message", "")[:60],
                "milp_optimal": m.get("optimal"), "f1_opt_or_best": m.get("f1"), "f1_lower_bound": m.get("f1_lower_bound"),
                "milp_time_s": m.get("time_solve_s")}
        vals = {f"{a}_median": rec["phase6_f1_min_median"].get(a) for a in MAIN_ALGS + ("greedy",)}
        vals["greedy_swap"] = rec["greedy_swap"]["f1"]
        ms = [x["best_f1"] for x in rec["multistart_swap"] if x["best_f1"] is not None]
        vals["multistart_swap_median"] = float(np.median(ms)) if ms else None
        row = dict(base)
        for k, v in vals.items():
            row[f"f1_{k}"] = v
            row[f"gap_pct_{k}"] = None if v is None else (100 * g if (g := gap_to_optimum(v, m)) is not None else None)
        opt = m.get("f1") if m.get("optimal") else None
        per_seed = rec.get("phase6_f1_min_per_seed") or {}
        for a in MAIN_ALGS:
            v = list(per_seed.get(a, {}).values())
            row[f"runs_at_optimum_{a}"] = None if (opt is None or not v) else int(sum(x <= opt * (1 + 1e-9) for x in v))
        row["runs_at_optimum_multistart_swap"] = None if opt is None else int(sum(x <= opt * (1 + 1e-9) for x in ms))
        rows.append(row)
    return rows


def write_x2(cfg, results: list[dict], seeds: list[int], budget: int) -> tuple[list[dict], dict]:
    """X2 from baseline records (as written to review_baselines.json); GA/PSO/NSGA-II/greedy medians are read
    again from results/summary/phase6b_sanity.csv (main arm), so the table never depends on how a record was made."""
    from wfo.experiments.phase7 import write_table

    sanity = _sanity(cfg)
    results = [{**rec, "phase6_f1_min_median": _phase6_medians(sanity, rec["instance"])} for rec in results]
    rows = gap_rows(results)
    notes = [LABEL + "; f1 only (the risk-weighted mean response time, min); the comparison of GA/PSO/NSGA-II in the "
             "paper is on archive HV and stays as pre-registered",
             "f1_opt_or_best: f1 of the MILP solution (HiGHS via scipy.optimize.milp, mip_rel_gap 1e-6); optimal if "
             "milp_optimal, otherwise the best found within the time limit, with f1_lower_bound",
             "milp_time_s: solver wall time on the machine that ran the command (see review_summary.json)",
             "gap_pct = 100 (f1 - lower bound) / lower bound; the lower bound is the optimum when milp_optimal",
             "ga/pso/nsga2/greedy_median: median over 20 seeds of each run's best f1, from "
             "results/summary/phase6b_sanity.csv (main arm for GA/PSO/NSGA-II, B = 50,000; 6 decimals)",
             "greedy_swap: greedy + best-improvement same-type swaps to a local optimum (Teitz and Bart 1968)",
             f"multistart_swap_median: greedy + swaps, then random starts + swaps until B = {budget} evaluations; "
             f"median over seeds {list(seeds)}",
             "runs_at_optimum_*: runs whose best f1 equals the proven optimum (relative tolerance 1e-9); GA/PSO/NSGA-II "
             "from the run files results/runs/phase6/main (empty if the run files are absent)"]
    info = write_table(cfg, "X2_f1_optimality_gap", rows, "Gap to the exact f1 optimum (review)", notes,
                       directory=OUT_DIR)
    return rows, info


def cmd_baselines(cfg, args) -> int:
    instances = args.instances or [i.name for i in cfg.phase6.instances]
    budget = cfg.scenarios.experiment.budget_evaluations
    t0 = time.perf_counter()
    results = run_baselines(cfg, instances, args.time_limit, args.seeds, budget)
    out = cfg.path(BASELINES_JSON)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=1, default=float), encoding="utf-8")
    rows, info = write_x2(cfg, results, list(args.seeds), budget)
    _update(cfg, "f1_optimality_gap", {"label": LABEL, "instances": instances, "time_limit_s": args.time_limit,
                                       "seeds": list(args.seeds), "budget": budget, "table": info,
                                       "details": cfg.rel(out), "wall_time_s": time.perf_counter() - t0,
                                       "machine": _machine()})
    print(json.dumps(rows, indent=1, default=float))
    return 0


# ---------------------------------------------------------------- synthetic illustration (no data needed)


def cmd_synthetic(cfg, args) -> int:
    """f1 gap to the MILP optimum on synthetic_medium (generated from configs/synthetic.yaml, so no data files are
    needed): GA, PSO, NSGA-II (tuned settings, B), greedy, greedy + swap and multi-start swap."""
    from wfo.algorithms import baselines, local_search, milp, runner
    from wfo.data.synthetic import generate_instance
    from wfo.experiments.phase7 import write_table
    from wfo.model.problem import Problem, problem_params

    name = "synthetic_medium"
    inst = generate_instance(cfg.synthetic, "medium")
    pp = problem_params(cfg, name)
    budget = cfg.scenarios.experiment.budget_evaluations
    t0 = time.perf_counter()
    opt = milp.solve_f1(Problem(inst, pp), time_limit_s=args.time_limit)
    log.info("MILP %s f1 %.6f (%.0f s)", opt["message"][:40], opt.get("f1", float("nan")), opt["time_solve_s"])
    per_method: dict[str, list[float]] = {}
    for alg in MAIN_ALGS:
        for s in args.seeds:
            rec = runner.run(alg, inst, name, s, budget, cfg)
            per_method.setdefault(alg, []).append(min(p["f1"] for p in rec["archive"]))
        log.info("%s done", alg)
    for s in args.seeds:
        r = local_search.multistart_swap(Problem(inst, pp), budget=budget, seed=s)
        per_method.setdefault("multistart_swap", []).append(r["best"]["f1"])
    g = baselines.greedy(Problem(inst, pp))
    gs = local_search.greedy_swap(Problem(inst, pp))
    det = {"greedy": (g["f1"], g["evaluations"]), "greedy_swap": (gs["f1"], gs["evaluations"])}
    rows = []
    for m, vals in per_method.items():
        v = np.asarray(vals)
        rows.append({"label": LABEL, "instance": name, "method": m, "runs": len(v), "budget": budget,
                     "f1_best_median": float(np.median(v)), "f1_best_min": float(v.min()), "f1_best_max": float(v.max()),
                     "gap_pct_median": 100 * milp.gap_to_optimum(float(np.median(v)), opt),
                     "runs_at_optimum": int(np.sum(v <= opt["f1"] * (1 + 1e-9)))})
    for m, (f, ev) in det.items():
        rows.append({"label": LABEL, "instance": name, "method": m, "runs": 1, "budget": ev, "f1_best_median": f,
                     "f1_best_min": f, "f1_best_max": f, "gap_pct_median": 100 * milp.gap_to_optimum(f, opt),
                     "runs_at_optimum": int(f <= opt["f1"] * (1 + 1e-9))})
    rows.append({"label": LABEL, "instance": name, "method": "milp_f1", "runs": 1, "budget": None,
                 "f1_best_median": opt["f1"], "f1_best_min": opt["f1"], "f1_best_max": opt["f1"],
                 "gap_pct_median": 0.0 if opt["optimal"] else None, "runs_at_optimum": int(bool(opt["optimal"]))})
    notes = [LABEL + "; synthetic instance only (illustration of the method, not a result about Muğla)",
             f"synthetic_medium: {inst.n_cells} cells, {inst.n_heli} + {inst.n_engine} + {inst.n_tower} candidates, "
             f"K = ({pp.K_h}, {pp.K_a}, {pp.K_t}); the tuning instance of Phase 5 (decisions.md 2026-12-07)",
             f"GA/PSO/NSGA-II: tuned settings (algorithms.yaml), B = {budget}, seeds {list(args.seeds)}; value = the "
             "lowest f1 in each run's final archive",
             "multistart_swap: greedy + swaps, then random starts + swaps until B evaluations; greedy and greedy_swap "
             "are deterministic (budget column = their evaluation count)",
             f"milp_f1: HiGHS via scipy.optimize.milp, status '{opt['message'][:60]}', solve time "
             f"{opt['time_solve_s']:.0f} s; gap_pct = 100 (f1 - optimum) / optimum"]
    info = write_x3(cfg, rows, notes)
    _update(cfg, "synthetic_medium_f1_gap", {"label": LABEL, "milp": {k: opt.get(k) for k in (
        "optimal", "f1", "f1_lower_bound", "mip_gap", "time_solve_s", "n_variables", "n_constraints")},
        "rows": rows, "notes": notes, "table": info, "wall_time_s": time.perf_counter() - t0,
        "machine": _machine()})
    print(json.dumps(rows, indent=1, default=float))
    return 0


def write_x3(cfg, rows: list[dict], notes: list[str]) -> dict:
    from wfo.experiments.phase7 import write_table

    return write_table(cfg, "X3_synthetic_medium_f1_gap", rows, "f1 gap to the exact optimum on synthetic_medium "
                       "(review)", notes, directory=OUT_DIR)


# ---------------------------------------------------------------- report from stored records


def cmd_report(cfg, args) -> int:
    """X1 from S3, X2 from review_baselines.json, X3 from the rows stored in review_summary.json."""
    cmd_friedman(cfg, args)
    stored = json.loads(cfg.path(SUMMARY).read_text(encoding="utf-8"))
    gap = stored["f1_optimality_gap"]
    results = json.loads(cfg.path(BASELINES_JSON).read_text(encoding="utf-8"))
    write_x2(cfg, results, gap["seeds"], gap["budget"])
    syn = stored.get("synthetic_medium_f1_gap")
    if syn:
        write_x3(cfg, syn["rows"], syn["notes"])
    print(f"rebuilt X1, X2{', X3' if syn else ''} in {OUT_DIR}")
    return 0


# ---------------------------------------------------------------- helpers / CLI


def _machine() -> dict:
    """phase6c.machine_info() plus the number of logical CPUs the process may use (1 when pinned to one core)."""
    import os

    from wfo.experiments.phase6c import machine_info

    info = machine_info()
    info["process_cpus"] = None
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t),
                                               ctypes.POINTER(ctypes.c_size_t)]
        proc, sysm = ctypes.c_size_t(), ctypes.c_size_t()
        if k32.GetProcessAffinityMask(k32.GetCurrentProcess(), ctypes.byref(proc), ctypes.byref(sysm)):
            info["process_cpus"] = bin(proc.value).count("1")
    elif hasattr(os, "sched_getaffinity"):
        info["process_cpus"] = len(os.sched_getaffinity(0))
    return info



def _update(cfg, key: str, value) -> None:
    from wfo.experiments.phase6a import _to_builtin

    path = cfg.path(SUMMARY)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[key] = _to_builtin(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.review", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("friedman")
    b = sub.add_parser("baselines")
    b.add_argument("--instances", nargs="*", default=None)
    b.add_argument("--time-limit", type=float, default=1800.0, help="MILP time limit per instance, seconds")
    b.add_argument("--seeds", type=int, nargs="*", default=list(range(100, 120)))
    sy = sub.add_parser("synthetic")
    sy.add_argument("--time-limit", type=float, default=1800.0, help="MILP time limit, seconds")
    sy.add_argument("--seeds", type=int, nargs="*", default=list(range(100, 120)))
    sub.add_parser("report")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"friedman": cmd_friedman, "baselines": cmd_baselines, "synthetic": cmd_synthetic,
            "report": cmd_report}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
