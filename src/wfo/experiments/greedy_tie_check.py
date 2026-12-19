"""Greedy tie check (2026-12-18): does the tie-breaking rule of the greedy baseline change any selection?

    python src/wfo/experiments/greedy_tie_check.py run --label before|after
    python src/wfo/experiments/greedy_tie_check.py compare

``run`` uses whatever ``wfo`` package is importable (PYTHONPATH), so the same file runs the code before and after
the patch. It runs greedy and the existing-layout construction on every instance that has a greedy or existing-layout
run in the project: the Phase 6 design (12 sub-region instances, their 12 uniform-w twins, mugla_ref) and every
Phase 6d scenario with ``run: true`` on its base instances, built as phase6d.cmd_prepare builds them. Each step's
candidate f1 values are recorded, so the near-ties the code met can be counted. The selections are also compared
with the greedy / existing-layout records in the run files, if present (they are git-ignored).

Writes results/summary/greedy_tie_check_{before,after}.csv; ``compare`` writes results/summary/greedy_tie_check.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

import wfo
from wfo.algorithms import baselines
from wfo.algorithms.normalisation import existing_defined
from wfo.config import load_all
from wfo.experiments import make_all, phase6d
from wfo.model.instance import load_instance
from wfo.model.problem import TYPES, EvaluationCounter, Problem, problem_params

NEAR_TIE_RTOL = 1e-9  # a step is a near-tie when best and second-best f1 differ by <= 1e-9 x |best| (task brief)
METHODS = ("greedy", "existing_anchored")
OUT = "results/summary/greedy_tie_check_{label}.csv"
REPORT = "results/summary/greedy_tie_check.md"
CONFIG_DIR = Path(__file__).resolve().parents[3] / "configs"


def cases(cfg):
    """(instance set, phase6d scenario or '', scenario name, config, instance file, run-file directories)."""
    for name in make_all.design_instances(cfg):
        kind = "scale" if name == "mugla_ref" else "uniform_w" if name.endswith("_uw") else "main"
        yield kind, "", name, cfg, cfg.path(cfg.scenarios.scenarios[name].instance), \
            sorted(cfg.root.glob(f"results/runs/phase6/*/{name}"))
    d6 = cfg.phase6.phase6d
    for scen, s in d6.scenarios.items():
        if not s.run:
            continue
        for name in d6.instances:
            yield "phase6d", scen, name, phase6d.scenario_cfg(cfg, scen), phase6d.instance_file(cfg, scen, name), \
                [cfg.root / "results/runs/phase6d" / scen / name]


def stored(dirs, method):
    """Selections (sorted index lists) of the stored run records of ``method`` (several arms may hold one)."""
    out = []
    for d in dirs:
        f = d / f"{method}.json"
        if f.exists():
            rec = json.loads(f.read_text(encoding="utf-8"))
            if rec.get("archive"):
                out.append({t: sorted(v) for t, v in rec["archive"][0]["selection"].items()})
    return out


def run_one(problem: Problem, method: str):
    steps = []
    orig = problem.addition_f1

    def recording(*args):
        out = orig(*args)
        if out:
            steps.append(np.sort(np.concatenate([f for _, _, f in out])))
        return out

    problem.addition_f1 = recording
    try:
        res = baselines.greedy(problem) if method == "greedy" else baselines.existing_anchored(problem)
    finally:
        problem.addition_f1 = orig
    near = exact = 0
    gaps = []
    for f in steps:
        if f.size < 2 or not np.isfinite(f[0]):
            continue
        gap = float(f[1] - f[0])
        rel = float(gap / abs(f[0]) if f[0] else gap)
        gaps.append(rel)
        near += rel <= NEAR_TIE_RTOL
        exact += gap == 0.0
    return res, len(steps), near, exact, (min(gaps) if gaps else None)


def code_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(Path(wfo.__file__).parent), "rev-parse", "--short", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def cmd_run(label: str) -> int:
    cfg = load_all(CONFIG_DIR)
    rows, commit = [], code_commit()
    for kind, scen, name, cfg_s, path, dirs in cases(cfg):
        inst = load_instance(path)
        for method in METHODS:
            problem = Problem(inst, problem_params(cfg_s, name), counter=EvaluationCounter())
            if method == "existing_anchored" and not existing_defined(problem):
                continue
            res, n_steps, near, exact, min_gap = run_one(problem, method)
            sel = {t: res["selection"][t] for t in TYPES}
            recs = stored(dirs, method)
            rows.append({
                "instance_set": kind, "scenario": scen or "main", "instance": name, "method": method,
                "file": cfg.rel(path), "heli": " ".join(map(str, sel["heli"])),
                "engine": " ".join(map(str, sel["engine"])), "tower": " ".join(map(str, sel["tower"])),
                "f1": repr(res["f1"]), "f2": repr(res["f2"]), "coverage": repr(res["coverage"]),
                "c": repr(problem.coverage_min), "coverage_minus_c": repr(res["coverage"] - problem.coverage_min),
                "feasible": res["feasible"], "complete": res["complete"], "evaluations": res["evaluations"],
                "steps": n_steps, "near_ties": near, "exact_ties": exact,
                "min_rel_gap": "" if min_gap is None else repr(min_gap),
                "stored_records": len(recs),
                "matches_stored": "" if not recs else all(r == {t: sorted(sel[t]) for t in TYPES} for r in recs),
                "code_commit": commit, "numpy": np.__version__})
            print(f"{kind:9s} {scen or 'main':18s} {name:11s} {method:17s} f1={res['f1']:.6f} "
                  f"feasible={res['feasible']} near_ties={near} stored_match={rows[-1]['matches_stored']}", flush=True)
    out = cfg.path(OUT.format(label=label))
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {cfg.rel(out)}")
    return 0


def _read(cfg, label):
    with cfg.path(OUT.format(label=label)).open(encoding="utf-8") as fh:
        return {(r["instance_set"], r["scenario"], r["instance"], r["method"]): r for r in csv.DictReader(fh)}


def cmd_compare() -> int:
    cfg = load_all(CONFIG_DIR)
    before, after = _read(cfg, "before"), _read(cfg, "after")
    if set(before) != set(after):
        raise SystemExit("before and after cover different instances")
    same = lambda a, b: all(a[t] == b[t] for t in TYPES)  # noqa: E731
    keys = list(dict.fromkeys(k[:3] for k in before))
    lines, n_diff, n_infeas, n_near, n_rows, diffs = [], 0, [], 0, 0, []
    for k in keys:
        g0, g1 = before[k + ("greedy",)], after[k + ("greedy",)]
        e0, e1 = before.get(k + ("existing_anchored",)), after.get(k + ("existing_anchored",))
        gs = same(g0, g1)
        es = None if e0 is None else same(e0, e1)
        n_diff += (not gs) + (es is False)
        for m, x0, x1, ok in (("greedy", g0, g1, gs), ("existing layout", e0, e1, es)):
            if ok is False:
                moved = "; ".join(f"{t} {sorted(set(map(int, x0[t].split())) - set(map(int, x1[t].split())))} -> "
                                  f"{sorted(set(map(int, x1[t].split())) - set(map(int, x0[t].split())))}"
                                  for t in TYPES if x0[t] != x1[t])
                diffs.append(f"{m} on {k[2]} ({k[0]}, {k[1]}): {moved}; f1 {float(x0['f1']):.6f} -> "
                             f"{float(x1['f1']):.6f}, f2 {float(x0['f2']):.4f} -> {float(x1['f2']):.4f}")
        near = int(g0["near_ties"]) + (int(e0["near_ties"]) if e0 else 0)
        n_near += near
        n_rows += 1
        feas = g0["feasible"] == "True" and g1["feasible"] == "True"
        if not feas:
            n_infeas.append("/".join(k))
        cov, c = float(g1["coverage"]), float(g1["c"])
        stored = [x["matches_stored"] for x in (g0, e0) if x and x["matches_stored"] != ""]
        lines.append(f"| {k[0]} | {k[1]} | {k[2]} | {'yes' if gs else 'NO'} | {float(g0['f1']):.6f} | "
                     f"{float(g1['f1']):.6f} | {'n/a' if es is None else 'yes' if es else 'NO'} | "
                     f"{'yes' if feas else 'NO'} | {cov:.6f} vs {c:.6f} ({cov - c:+.2e}) | {near} | "
                     f"{'n/a' if not stored else 'yes' if all(s == 'True' for s in stored) else 'NO'} |")
    gb, ga = next(iter(before.values())), next(iter(after.values()))
    concl = (f"Over {n_rows} instances ({len(before)} greedy and existing-layout constructions), "
             f"{'every selection is identical before and after the patch' if n_diff == 0 else f'{n_diff} selection(s) differ'}"
             f" (greedy and existing layout). The old code met {n_near} near-tie(s) (best and second-best f1 within "
             f"{NEAR_TIE_RTOL:g} relative)."
             f" Greedy is {'feasible on every instance' if not n_infeas else 'INFEASIBLE on: ' + ', '.join(n_infeas)}."
             + ("" if not diffs else " Changed: " + " | ".join(diffs) + ". The old code met a near-tie there and "
                "took the candidate whose f1 was lower by float noise only; the patched code takes the lowest index, "
                "and the later steps then differ. Results that use this solution are not recomputed (see the task "
                "report)."))
    text = "\n".join([
        "# Greedy tie check", "",
        f"Before: code at {gb['code_commit']} (origin/main); after: code at {ga['code_commit']} (fix/greedy-ties); "
        f"numpy {gb['numpy']}. Command: `python src/wfo/experiments/greedy_tie_check.py run --label before|after`, "
        "then `compare`. Data: `greedy_tie_check_before.csv`, `greedy_tie_check_after.csv`.", "",
        "Instances: the Phase 6 design (12 sub-region instances, 12 uniform-w twins, mugla_ref) and every Phase 6d "
        "scenario with `run: true` on the 4 base instances (built as `phase6d prepare` builds them; scenarios that "
        "change only model parameters use the main instance files). No 93-engine variants exist: `review.py` does not "
        "build them.", "",
        "Near-ties met = steps of the old greedy, plus the old existing-layout construction, where best and "
        f"second-best f1 differ by at most {NEAR_TIE_RTOL:g} x |best|. Run files = the selections equal the greedy "
        "and existing-layout records in results/runs (n/a: no record).", "",
        "| Set | Scenario | Instance | Greedy selections identical | f1 before | f1 after | Existing-layout selections "
        "identical | Greedy feasible | Coverage vs c (after) | Near-ties met | Run files |",
        "|---|---|---|---|---|---|---|---|---|---|---|", *lines, "", "## Conclusion", "", concl, ""])
    cfg.path(REPORT).write_text(text, encoding="utf-8")
    print(concl)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--label", required=True, choices=("before", "after"))
    sub.add_parser("compare")
    a = ap.parse_args(argv)
    return cmd_run(a.label) if a.cmd == "run" else cmd_compare()


if __name__ == "__main__":
    sys.exit(main())
