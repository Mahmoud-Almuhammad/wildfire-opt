"""Phase 6b: instances under the count rule anchored on the existing network, gates, Phase 6 runs, sanity summary.

    python -m wfo.experiments.phase6b instances [--check]   instance files, K, c, greedy, existing layout,
                                                           normalisation (extended reference set), CSV
    python -m wfo.experiments.phase6b gates                 instance gates + scenarios.yaml consistency + pytest
    python -m wfo.experiments.phase6b run --jobs N          make_all over the full design (only if every gate passed)
    python -m wfo.experiments.phase6b report                per instance x arm x method sanity summary (no tests)

`instances` prints the scenarios.yaml entries of the 12 instances; `--check` recomputes them and compares.
Results: results/summary/phase6b_summary.json (one key per command), phase6b_instances.csv, phase6b_sanity.csv.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import logging
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

from wfo.config import default_config_dir, load_all
from wfo.experiments.phase5 import _update_summary
from wfo.experiments.phase6a import _to_builtin, assignment
from wfo.model.problem import ENGINE, HELI, TOWER, TYPES

log = logging.getLogger(__name__)

K_KEYS = {HELI: "K_h", ENGINE: "K_a", TOWER: "K_t"}
EXACT_MAX_SETS = 5_000_000  # enumerate tower subsets for the exact max coverage only up to this many (run time)


def _summary(cfg, key: str, value) -> None:
    _update_summary(cfg, key, value, cfg.paths.outputs.phase6b_summary)


def _read_summary(cfg) -> dict:
    path = cfg.path(cfg.paths.outputs.phase6b_summary)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


# ---------------------------------------------------------------- instances


def _params(cfg, K: dict[str, int]):
    from wfo.model.problem import problem_params

    base = problem_params(cfg, cfg.phase6.construction.reference_scenario)
    return dataclasses.replace(base, K_h=K[HELI], K_a=K[ENGINE], K_t=K[TOWER], tower_coverage_min=None)


def build_instances(cfg, write: bool = True) -> list[dict]:
    """Sub-region instance files and, per Phase 6 instance, K, c, greedy / existing-layout results and the
    normalisation bounds (computed before any algorithm run; preprocessing, not counted in any budget)."""
    from wfo.algorithms import baselines
    from wfo.algorithms.normalisation import existing_defined, reference_bounds
    from wfo.model import subregion as sr
    from wfo.model.instance import save_instance
    from wfo.model.problem import EvaluationCounter, Problem

    c6 = cfg.phase6.construction
    a = assignment(cfg)
    ref = a["ref"]
    ref_sc = cfg.scenarios.scenarios[c6.reference_scenario]
    ref_K = {HELI: ref_sc.K_h, ENGINE: ref_sc.K_a, TOWER: ref_sc.K_t}
    levels = {lv: dict(f) for lv, f in c6.resource_levels.items()}
    inst_dir = cfg.path(cfg.paths.outputs.phase6_instances)
    rows = []
    for s in cfg.region.sub_regions:
        cells = np.isin(a["cell"], s.districts)
        cand = {t: np.isin(a["cand"][t], s.districts) for t in TYPES}
        ev = np.isin(a["event_district"], s.districts)
        inst = sr.slice_instance(ref, cells, cand, s.name, "python -m wfo.experiments.phase6b instances",
                                 sub_region=s.name, label=s.label, districts=list(s.districts),
                                 parent_file=cfg.rel(cfg.path(ref_sc.instance)),
                                 outside_cells_assigned=int((cells & a["outside"]).sum()))
        path = inst_dir / f"{s.name}.npz"
        if write:
            save_instance(path, inst)
        share = float(ref.w[cells].sum())
        n_cand = {t: getattr(inst, f"n_{t}") for t in TYPES}
        existing = {t: int(getattr(inst, f"{t}_existing").sum()) for t in TYPES}
        anchor = sr.count_anchors(dict(c6.count_anchors), existing, ref_K, share)
        Ks, notes = sr.scale_counts(anchor, levels, n_cand)
        for ic in (i for i in cfg.phase6.instances if i.sub_region == s.name):
            K = Ks[ic.level]
            params = _params(cfg, K)
            problem = Problem(inst, params, counter=EvaluationCounter(), name=ic.name)
            g = baselines.greedy(problem)
            ex = baselines.existing_anchored(problem) if existing_defined(problem) else None
            row = {"instance": ic.name, "sub_region": s.name, "label": s.label, "level": ic.level,
                   "districts": "; ".join(s.districts), "file": cfg.rel(path), "demand_cells": inst.n_cells,
                   "outside_cells_assigned": int((cells & a["outside"]).sum()), "w_share": share,
                   **{f"{t}_candidates": n_cand[t] for t in TYPES},
                   **{f"existing_{t}": existing[t] for t in TYPES},
                   **{f"{K_KEYS[t]}_anchor": anchor[t] for t in TYPES},
                   **{f"{K_KEYS[t]}_factor": levels[ic.level][t] for t in TYPES},
                   **{f"{K_KEYS[t]}_raw": levels[ic.level][t] * anchor[t] for t in TYPES},
                   **{K_KEYS[t]: K[t] for t in TYPES},
                   "K_adjustments": [n for n in notes if n["level"] == ic.level],
                   "c": problem.coverage_min,
                   "greedy_f1": g["f1"], "greedy_f2": g["f2"], "greedy_coverage": g["coverage"],
                   "greedy_feasible": g["feasible"], "greedy_evaluations": g["evaluations"],
                   "existing_defined": ex is not None,
                   "existing_f1": ex["f1"] if ex else None, "existing_f2": ex["f2"] if ex else None,
                   "existing_coverage": ex["coverage"] if ex else None,
                   "existing_feasible": ex["feasible"] if ex else None,
                   "existing_evaluations": ex["evaluations"] if ex else None,
                   "max_coverage_K_t_exact": (None if g["feasible"] else
                                              sr.max_tower_coverage_exact(inst, K[TOWER], EXACT_MAX_SETS)),
                   "events_train": int((ev & (a["events"]["split"] == "train").to_numpy()).sum()),
                   "events_val": int((ev & (a["events"]["split"] == c6.validation_split).to_numpy()).sum())}
            try:
                b = reference_bounds(cfg, ic.name, inst, params, n_tower_anchored=c6.normalisation_n_tower_anchored,
                                     tower_anchored_seed=c6.normalisation_tower_anchored_seed)
                src = b["sources"]
                row |= {"ideal_f1": b["ideal"][0], "ideal_f2": b["ideal"][1], "nadir_f1": b["nadir"][0],
                        "nadir_f2": b["nadir"][1], "n_feasible_reference": b["n_feasible"],
                        "random_feasible": src["random_feasible"],
                        "tower_anchored_feasible": src.get("tower_anchored_feasible"),
                        "reference_evaluations": b["evaluations"], "normalisation_error": None}
            except RuntimeError as exc:
                row |= {"ideal_f1": None, "ideal_f2": None, "nadir_f1": None, "nadir_f2": None,
                        "n_feasible_reference": None, "random_feasible": None, "tower_anchored_feasible": None,
                        "reference_evaluations": None, "normalisation_error": str(exc)}
            row["gates"] = instance_gates(cfg, row)
            rows.append(row)
            log.info("%s: K %s, c %.4f, greedy feasible %s, reference feasible %s", ic.name, K, row["c"],
                     g["feasible"], row["n_feasible_reference"])
    return rows


def instance_gates(cfg, r: dict) -> dict:
    """Gates of one instance (Phase 6b brief): feasible greedy and existing layout (where defined), enough feasible
    reference solutions, finite and non-degenerate bounds."""
    bounds = [r["ideal_f1"], r["ideal_f2"], r["nadir_f1"], r["nadir_f2"]]
    finite = all(v is not None and math.isfinite(v) for v in bounds)
    return {"greedy_feasible": bool(r["greedy_feasible"]),
            "existing_feasible_where_defined": (not r["existing_defined"]) or bool(r["existing_feasible"]),
            "min_feasible_reference": (r["n_feasible_reference"] or 0) >= cfg.phase6.construction.min_feasible_reference,
            "bounds_finite": finite,
            "bounds_non_degenerate": finite and r["nadir_f1"] > r["ideal_f1"] and r["nadir_f2"] > r["ideal_f2"]}


CSV_COLUMNS = ["instance", "sub_region", "label", "level", "districts", "demand_cells", "outside_cells_assigned",
               "w_share", "heli_candidates", "engine_candidates", "tower_candidates", "existing_heli",
               "existing_engine", "existing_tower", "K_h_anchor", "K_a_anchor", "K_t_anchor", "K_h_factor",
               "K_a_factor", "K_t_factor", "K_h_raw", "K_a_raw", "K_t_raw", "K_h", "K_a", "K_t", "c", "greedy_f1",
               "greedy_f2", "greedy_coverage", "greedy_feasible", "greedy_evaluations", "existing_defined",
               "existing_f1", "existing_f2", "existing_coverage", "existing_feasible", "existing_evaluations",
               "ideal_f1", "ideal_f2", "nadir_f1", "nadir_f2", "n_feasible_reference", "random_feasible",
               "tower_anchored_feasible", "reference_evaluations", "gates_pass", "events_train", "events_val"]


def scenario_yaml(cfg, rows: list[dict]) -> str:
    c6, ac = cfg.phase6.construction, cfg.algorithms.common
    lines = []
    for r in rows:
        if r["ideal_f1"] is None:
            note = f"    # BLOCKED: {r['normalisation_error']}"
            nm = "null  # TODO(Phase 6): see phase6b_summary.json instances"
        else:
            note = (f"    # {r['n_feasible_reference']} feasible reference solutions ({r['random_feasible']}/"
                    f"{ac.normalisation_n_random} uniform + {r['tower_anchored_feasible']}/"
                    f"{c6.normalisation_n_tower_anchored} tower-anchored + greedy"
                    f"{' + existing layout' if r['existing_defined'] else ''})")
            nm = f"{{ideal: [{r['ideal_f1']!r}, {r['ideal_f2']!r}], nadir: [{r['nadir_f1']!r}, {r['nadir_f2']!r}]}}"
        lines += [f"  {r['instance']}:", f"    instance: {r['file']}", f"    K_h: {r['K_h']}", f"    K_a: {r['K_a']}",
                  f"    K_t: {r['K_t']}", "    tower_coverage_min: null", note, f"    normalisation: {nm}"]
    return "\n".join(lines)


def check_scenarios(cfg, rows: list[dict]) -> list[str]:
    """Differences between the given instance rows and scenarios.yaml (empty = all match)."""
    bad = []
    for r in rows:
        sc = cfg.scenarios.scenarios.get(r["instance"])
        if sc is None:
            bad.append(f"{r['instance']}: not in scenarios.yaml")
            continue
        if cfg.rel(cfg.path(sc.instance)) != r["file"]:
            bad.append(f"{r['instance']}: instance {sc.instance} != {r['file']}")
        for k in ("K_h", "K_a", "K_t"):
            if getattr(sc, k) != r[k]:
                bad.append(f"{r['instance']}: {k} {getattr(sc, k)} != {r[k]}")
        if sc.tower_coverage_min is not None:
            bad.append(f"{r['instance']}: tower_coverage_min must be null (c = existing towers)")
        want = None if r["ideal_f1"] is None else ((r["ideal_f1"], r["ideal_f2"]), (r["nadir_f1"], r["nadir_f2"]))
        have = None if sc.normalisation is None else (sc.normalisation.ideal, sc.normalisation.nadir)
        if (want is None) != (have is None) or (want and not np.allclose(np.ravel(want), np.ravel(have), rtol=1e-12)):
            bad.append(f"{r['instance']}: normalisation {have} != {want}")
    return bad


def cmd_instances(cfg, args) -> int:
    rows = build_instances(cfg, write=not args.check)
    if args.check:
        bad = check_scenarios(cfg, rows)
        print("\n".join(bad) if bad else f"scenarios.yaml matches the {len(rows)} computed instances")
        return 1 if bad else 0
    path = cfg.path(cfg.paths.outputs.phase6b_instances)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**{k: (round(v, 6) if isinstance(v, float) and not k.startswith(("ideal", "nadir")) else v)
                           for k, v in r.items()}, "gates_pass": all(r["gates"].values())})
    c6 = cfg.phase6.construction
    ref = cfg.scenarios.scenarios[c6.reference_scenario]
    base = [r for r in rows if r["level"] == "base"]
    out = {"table": cfg.rel(path), "reference_scenario": c6.reference_scenario,
           "reference_counts": {"K_h": ref.K_h, "K_a": ref.K_a, "K_t": ref.K_t},
           "base_level_sums": {k: sum(r[k] for r in base) for k in ("K_h", "K_a", "K_t")},
           "count_semantics": "K = number of sites of a type in a solution (existing sites are ordinary candidates, "
                              "flagged but not fixed). mugla_ref: K_h 12 = existing helibases, K_t 28 = existing "
                              "towers, K_a 30 = placeholder (scenarios.yaml)",
           "count_rule": "K = round_half_up(factor x anchor), >= 1, <= candidates; anchor = existing sites (heli, "
                         "tower) or mugla_ref K_a x share of total w, unrounded (engine); levels with different "
                         "factors that round to the same K are separated by 1",
           "count_anchors": dict(c6.count_anchors),
           "levels": {lv: dict(f) for lv, f in c6.resource_levels.items()},
           "normalisation_reference_set": {
               "uniform": {"n": cfg.algorithms.common.normalisation_n_random, "seed": cfg.algorithms.common.normalisation_seed},
               "tower_anchored": {"n": c6.normalisation_n_tower_anchored, "seed": c6.normalisation_tower_anchored_seed},
               "plus": "greedy + existing layout where defined; feasible solutions only; preprocessing, not counted"},
           "existing_defined": [r["instance"] for r in rows if r["existing_defined"]],
           "instance_gates_pass": all(all(r["gates"].values()) for r in rows),
           "instances": rows}
    _summary(cfg, "instances", _to_builtin(out))
    for r in rows:
        print(f"{r['instance']:<8} K {r['K_h']}/{r['K_a']}/{r['K_t']} (raw {r['K_h_raw']:.2f}/{r['K_a_raw']:.2f}/"
              f"{r['K_t_raw']:.2f})  c {r['c']:.4f}  greedy f1 {r['greedy_f1']:.3f} f2 {r['greedy_f2']:.1f} "
              f"{'feasible' if r['greedy_feasible'] else 'INFEASIBLE'} ({r['greedy_evaluations']} ev)  existing "
              f"{'feasible' if r['existing_feasible'] else 'INFEASIBLE' if r['existing_defined'] else '-'}  "
              f"ref feasible {r['n_feasible_reference']} ({r['random_feasible']} + {r['tower_anchored_feasible']})  "
              f"gates {'pass' if all(r['gates'].values()) else 'FAIL ' + str(r['gates'])}  {r['K_adjustments'] or ''}")
    print("base-level sums", out["base_level_sums"], "vs mugla_ref", out["reference_counts"])
    print("\n# scenarios.yaml entries:\n" + scenario_yaml(cfg, rows))
    return 0


# ---------------------------------------------------------------- gates


def cmd_gates(cfg, args) -> int:
    inst = _read_summary(cfg).get("instances")
    if not inst:
        print("no instances in phase6b_summary.json; run `instances` first")
        return 1
    rows = inst["instances"]
    failing = {r["instance"]: [k for k, v in r["gates"].items() if not v] for r in rows if not all(r["gates"].values())}
    mismatch = check_scenarios(cfg, rows)
    names = [i.name for i in cfg.phase6.instances]
    missing = sorted(set(names) - {r["instance"] for r in rows})
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=cfg.root,
                          capture_output=True, text=True)
    last = [ln for ln in proc.stdout.splitlines() if ln.strip()][-1:] or [""]
    tests = {"passed": proc.returncode == 0, "summary": last[0]}
    out = {"instances_failing": failing, "instances_missing": missing, "scenarios_yaml_mismatch": mismatch,
           "tests": tests, "all_pass": not failing and not missing and not mismatch and tests["passed"],
           "rules": {"greedy_feasible": "greedy is feasible", "existing_feasible_where_defined":
                     "existing layout feasible where defined (K_h >= existing heli, K_t >= existing towers)",
                     "min_feasible_reference": f">= {cfg.phase6.construction.min_feasible_reference} feasible "
                                               "reference solutions", "bounds": "finite and nadir > ideal in f1, f2",
                     "tests": "pytest -q passes"}}
    _summary(cfg, "gates", out)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if out["all_pass"] else 1


# ---------------------------------------------------------------- run


def cmd_run(cfg, args) -> int:
    from wfo.experiments import make_all

    gates = _read_summary(cfg).get("gates")
    if not gates or not gates["all_pass"]:
        print("gates have not passed (python -m wfo.experiments.phase6b gates); not running Phase 6")
        return 1
    if check_scenarios(cfg, _read_summary(cfg)["instances"]["instances"]):
        print("scenarios.yaml changed since the gates; rerun the gates")
        return 1
    import time

    t0 = time.perf_counter()
    res = make_all.run_all(cfg, cfg.path(cfg.paths.outputs.phase6_runs), arms=phase6b_arms(cfg), jobs=args.jobs)
    _summary(cfg, "run", {"jobs": args.jobs, "runs_returned": len(res), "wall_time_h": (time.perf_counter() - t0) / 3600,
                          "runs_dir": cfg.rel(cfg.path(cfg.paths.outputs.phase6_runs))})
    return 0


# ---------------------------------------------------------------- sanity report


SANITY_COLUMNS = ["instance", "arm", "algorithm", "runs_expected", "runs_complete", "hv_median", "f1_min_median",
                  "f2_min_median", "archive_size_median", "runs_dominating_greedy", "runs_mutually_nondominated_greedy",
                  "evaluations_median", "wall_time_s_median"]


def phase6b_arms(cfg) -> list[str]:
    """The Phase 6b design: the arms on the 12 Phase 6 instances with the Phase 6 seeds (not the Phase 6c arms)."""
    return [n for n, a in cfg.phase6.arms.items() if a.instances is None and a.seeds is None]


def sanity_table(cfg, arms=None, instances=None) -> list[dict]:
    """Per instance x arm x method sanity summary; default = the Phase 6b design (:func:`phase6b_arms`) on the 12
    Phase 6 instances."""
    from wfo.experiments import make_all

    runs_dir = cfg.path(cfg.paths.outputs.phase6_runs)
    arms = phase6b_arms(cfg) if arms is None else arms
    instances = [i.name for i in cfg.phase6.instances] if instances is None else instances
    specs = [s for s in make_all.build_specs(cfg, runs_dir, instances=instances, arms=arms)
             if not s["not_defined"] and not s["blocked"]]
    order = {a: k for k, a in enumerate(cfg.phase6.arms)}
    specs.sort(key=lambda s: (instances.index(s["instance"]), order[s["arm"]]))   # rows: instance, then arm order
    groups: dict = {}
    for s in specs:
        groups.setdefault((s["instance"], s["arm"], s["algorithm"]), []).append(s)
    rows = []
    for (inst, arm, alg), ss in groups.items():
        recs = []
        for s in ss:
            if make_all.status(s, None) == make_all.COMPLETE:
                recs.append(json.loads(Path(s["out"]).read_text(encoding="utf-8")))
        m = [r["metrics"]["final"] for r in recs]

        def med(k):
            v = [x[k] for x in m if x.get(k) is not None]
            return float(np.median(v)) if v else None

        rows.append({"instance": inst, "arm": arm, "algorithm": alg, "runs_expected": len(ss), "runs_complete": len(recs),
                     "hv_median": med("hv"), "f1_min_median": med("f1_min"), "f2_min_median": med("f2_min"),
                     "archive_size_median": med("archive_size"),
                     "runs_dominating_greedy": sum(1 for x in m if x.get("dominating_greedy", 0) > 0)
                     if alg not in ("greedy", "existing_anchored") else None,
                     "runs_mutually_nondominated_greedy": sum(1 for x in m if x.get("mutually_nondominated_greedy", 0) > 0)
                     if alg not in ("greedy", "existing_anchored") else None,
                     "evaluations_median": float(np.median([r["evaluations"] for r in recs])) if recs else None,
                     "wall_time_s_median": float(np.median([r["wall_time_s"] for r in recs])) if recs else None})
    return rows


def cmd_report(cfg, args) -> int:
    rows = sanity_table(cfg)
    path = cfg.path(cfg.paths.outputs.phase6b_sanity)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SANITY_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})
    incomplete = [r for r in rows if r["runs_complete"] != r["runs_expected"]]
    _summary(cfg, "sanity", {"table": cfg.rel(path), "runs_expected": sum(r["runs_expected"] for r in rows),
                             "runs_complete": sum(r["runs_complete"] for r in rows),
                             "incomplete_groups": [{k: r[k] for k in ("instance", "arm", "algorithm", "runs_expected",
                                                                      "runs_complete")} for r in incomplete],
                             "note": "descriptive sanity summary only; no statistical tests (Phase 7). Existing "
                                     "layout runs carry no greedy relation (deterministic baseline without a "
                                     "reference point); greedy rows likewise",
                             "rows": rows})
    for r in rows:
        print(" | ".join(str(round(v, 4) if isinstance(v, float) else v) for v in r.values()))
    return 0 if not incomplete else 1


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase6b", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("instances").add_argument("--check", action="store_true")
    sub.add_parser("gates")
    sub.add_parser("run").add_argument("--jobs", type=int, default=1)
    sub.add_parser("report")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"instances": cmd_instances, "gates": cmd_gates, "run": cmd_run, "report": cmd_report}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
