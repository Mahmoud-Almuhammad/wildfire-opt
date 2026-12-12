"""Phase 6: every pre-registered arm (configs/phase6.yaml) on every Phase 6 instance.

    python -m wfo.experiments.make_all [--dry-run] [--jobs N] [--instances I ...] [--arms A ...] [--seeds S ...]
                                       [--overwrite-stale]
    python -m wfo.experiments.make_all --report    rebuild every Phase 6-7 table and figure from the run files
                                                   (no optimisation run; the run files must be complete)

* Resumable: a run is skipped when its result file exists, has status 'complete' and carries the same spec_hash
  (method settings, problem definition, budget, seed, snapshots, instance file contents). Files are written to a
  temporary name and renamed, so an interrupted run leaves no partial file. A complete file with another hash is
  'stale': make_all stops unless --overwrite-stale is given.
* Order: the deterministic methods (greedy, existing-anchored) run first, because the greedy-seeded arm needs
  greedy's selection and evaluation count and every stochastic run records its relation to greedy's point; then
  all stochastic runs (seeds in parallel, --jobs workers, largest first).
* Arms run on their own instances and seeds (phase6.yaml; null = the 12 Phase 6 instances and seeds 100-119):
  the Phase 6c uniform-w control (scenarios <instance>_uw) and the descriptive scale case (mugla_ref). greedy runs
  on every instance of the design.
* Instances without normalisation bounds (scenarios.yaml) are blocked and never run; the existing-layout arm is
  not defined where an instance has more existing sites of a type than K.

Run files: results/runs/phase6/<arm>/<instance>/<method>[__seed<k>].json (Phase 6d sensitivity runs:
results/runs/phase6d/). --report runs, in order, the report steps of Phase 6b (sanity table), Phase 6c
(validation, existing layout, uniform-w control, scale case; timing is read from its saved summary), Phase 6d
(sensitivity) and Phase 7 (tests, results/tables, results/figures/paper).
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import logging
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from wfo.config import DETERMINISTIC_METHODS, default_config_dir, load_all

log = logging.getLogger(__name__)

COMPLETE = "complete"
_HASHES: dict = {}


# ---------------------------------------------------------------- specs


def _file_sha256(path: Path) -> str:
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _HASHES:
        _HASHES[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return _HASHES[key]


def _out(runs_dir: Path, arm: str, instance: str, algorithm: str, seed: int | None) -> Path:
    name = algorithm if seed is None else f"{algorithm}__seed{seed}"
    return Path(runs_dir) / arm / instance / f"{name}.json"


def design_instances(cfg) -> list[str]:
    """Every instance used by some arm, in order (the Phase 6 instances first, then the Phase 6c ones)."""
    out = []
    for arm in cfg.phase6.arms:
        out += [i for i in cfg.phase6.arm_instances(arm) if i not in out]
    return out


def build_specs(cfg, runs_dir: Path, instances=None, arms=None, seeds=None) -> list[dict]:
    """One spec per run of the design (restricted to the given instances / arms / seeds). Each arm runs on its own
    instances and seeds (phase6.yaml; null = the Phase 6 ones); greedy runs on every instance of the design.
    Stochastic specs get their budget, greedy reference point and seeding later (:func:`resolve`), once greedy
    has run."""
    from wfo.algorithms.normalisation import existing_defined
    from wfo.experiments.phase5 import _context
    from wfo.model.problem import Problem, problem_params

    p6 = cfg.phase6
    B = cfg.scenarios.experiment.budget_evaluations
    names = design_instances(cfg)
    for n in instances or ():
        if n not in names:
            raise ValueError(f"unknown instance {n}; instances of the design: {names}")
    for a in arms or ():
        if a not in p6.arms:
            raise ValueError(f"unknown arm {a}; arms: {list(p6.arms)}")
    sel_arms = [a for a in p6.arms if arms is None or a in arms]
    specs, defined = [], {}
    for arm in sel_arms:
        ac = p6.arms[arm]
        arm_inst = names if ac.algorithms == ("greedy",) else list(p6.arm_instances(arm))
        sel_seeds = [s for s in p6.arm_seeds(arm) if seeds is None or s in seeds]
        for inst_name in [n for n in arm_inst if instances is None or n in instances]:
            sc = cfg.scenarios.scenarios.get(inst_name)
            if sc is None:
                raise ValueError(f"{inst_name} is not in scenarios.yaml")
            blocked = None if sc.normalisation is not None else "no normalisation bounds in scenarios.yaml"
            for alg in ac.algorithms:
                base = {"arm": arm, "algorithm": alg, "instance": inst_name, "config_dir": str(cfg.config_dir),
                        "snapshot_at": list(p6.snapshot_at), "budget_rule": ac.budget, "seeded_with": ac.seeded_with,
                        "blocked": blocked, "not_defined": None}
                if alg == "existing_anchored":
                    if inst_name not in defined:
                        _, inst = _context(str(cfg.config_dir), inst_name)
                        defined[inst_name] = existing_defined(Problem(inst, problem_params(cfg, inst_name)))
                    if not defined[inst_name]:
                        base["not_defined"] = "more existing sites of a type than K"
                if alg in DETERMINISTIC_METHODS:
                    specs.append({**base, "seed": None, "budget": None, "out": str(_out(runs_dir, arm, inst_name, alg, None))})
                else:
                    for s in sel_seeds:
                        specs.append({**base, "seed": int(s), "budget": B if ac.budget == "B" else None,
                                      "out": str(_out(runs_dir, arm, inst_name, alg, s))})
    return specs


def greedy_file(runs_dir: Path, instance: str) -> Path:
    return _out(runs_dir, "greedy", instance, "greedy", None)


def resolve(cfg, spec: dict, greedy: dict) -> dict:
    """Budget, evaluation offset, seeding and greedy reference point of a stochastic spec."""
    B = cfg.scenarios.experiment.budget_evaluations
    res = greedy["run_info"]["result"]
    out = {**spec, "reference_points": {"greedy": [res["f1"], res["f2"]]}, "evaluation_offset": 0,
           "seed_selection": None}
    if spec["budget_rule"] == "B_minus_greedy":
        out["budget"] = B - int(greedy["evaluations"])
        out["evaluation_offset"] = int(greedy["evaluations"])
        if out["budget"] < 1:
            raise ValueError(f"{spec['instance']}: greedy used {greedy['evaluations']} >= B evaluations")
    if spec["seeded_with"] == "greedy":
        out["seed_selection"] = res["selection"]
    return out


def spec_hash(cfg, spec: dict) -> str:
    sc = cfg.scenarios.scenarios[spec["instance"]]
    alg = spec["algorithm"]
    payload = {k: spec.get(k) for k in ("arm", "algorithm", "instance", "seed", "budget", "evaluation_offset",
                                        "seed_selection", "reference_points")}
    payload |= {"snapshot_at": [] if alg in DETERMINISTIC_METHODS else spec["snapshot_at"],
                "algorithm_config": (dataclasses.asdict(getattr(cfg.algorithms, alg))
                                     if alg in ("ga", "nsga2", "pso") else None),
                "common": dataclasses.asdict(cfg.algorithms.common),
                "n_weight_vectors": cfg.scenarios.experiment.n_weight_vectors,
                "model": dataclasses.asdict(cfg.scenarios.model), "scenario": dataclasses.asdict(sc),
                "instance_sha256": _file_sha256(cfg.path(sc.instance))}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:20]


def status(spec: dict, h: str | None) -> str:
    """complete | stale | missing (a file that cannot be read counts as missing)."""
    path = Path(spec["out"])
    if not path.exists():
        return "missing"
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "missing"
    if rec.get("status") != COMPLETE:
        return "missing"
    return COMPLETE if h is None or rec.get("spec_hash") == h else "stale"


# ---------------------------------------------------------------- one run


def _metrics(archive: list[dict], ideal, nadir, ref, greedy_point) -> dict:
    from wfo.algorithms.metrics import hv2d, normalise
    from wfo.algorithms.runner import dominating, not_dominated_by

    F = np.array([[a["f1"], a["f2"]] for a in archive], dtype=float).reshape(-1, 2)
    out = {"hv": hv2d(normalise(F, ideal, nadir), tuple(ref)), "archive_size": len(F),
           "f1_min": float(F[:, 0].min()) if len(F) else None, "f2_min": float(F[:, 1].min()) if len(F) else None,
           "f2_alt_min": min((a["f2_alt"] for a in archive), default=None)}
    if greedy_point is not None:
        dom = int(dominating(F, greedy_point).sum())
        out |= {"dominating_greedy": dom, "mutually_nondominated_greedy": not_dominated_by(F, greedy_point) - dom}
    return out


def run_one(spec: dict) -> dict:
    """Run one spec, add the Phase 6 metrics and write the record atomically. Returns a short summary."""
    from wfo.algorithms.runner import run
    from wfo.experiments.phase5 import _context

    cfg, inst = _context(spec["config_dir"], spec["instance"])
    rec = run(spec["algorithm"], inst, spec["instance"], spec["seed"] or 0, spec["budget"], cfg,
              reference_points=spec.get("reference_points"), seed_selection=spec.get("seed_selection"),
              snapshot_at=spec["snapshot_at"] if spec["budget"] else (),
              evaluation_offset=spec.get("evaluation_offset", 0))
    nm = rec["normalisation"]
    gp = (spec.get("reference_points") or {}).get("greedy")
    rec["metrics"] = {"final": _metrics(rec["archive"], nm["ideal"], nm["nadir"], nm["hv_reference"], gp),
                      "at": {s: _metrics(a, nm["ideal"], nm["nadir"], nm["hv_reference"], gp)
                             for s, a in rec["archive_snapshots"].items()}}
    rec |= {"arm": spec["arm"], "spec_hash": spec["hash"], "status": COMPLETE}
    out = Path(spec["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, out)
    return _short(rec, spec["out"])


def _short(rec: dict, out: str) -> dict:
    return {k: rec[k] for k in ("arm", "algorithm", "scenario", "seed", "budget", "evaluations", "wall_time_s",
                                "hv")} | {"instance": rec["scenario"], "file": out, "metrics": rec["metrics"]["final"]}


def _execute(specs: list[dict], jobs: int) -> tuple[list[dict], list[tuple[dict, str]]]:
    done, failed = [], []
    if not specs:
        return done, failed
    t0 = time.perf_counter()
    if jobs <= 1:
        for i, s in enumerate(specs, 1):
            try:
                done.append(run_one(s))
            except Exception as exc:  # noqa: BLE001 - report every failure at the end
                failed.append((s, repr(exc)))
            log.info("%d/%d %s %s %s seed %s (%.0f s)", i, len(specs), s["arm"], s["instance"], s["algorithm"],
                     s["seed"], time.perf_counter() - t0)
        return done, failed
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        futures = {ex.submit(run_one, s): s for s in specs}
        for i, f in enumerate(as_completed(futures), 1):
            try:
                done.append(f.result())
            except Exception as exc:  # noqa: BLE001
                failed.append((futures[f], repr(exc)))
            if i % max(1, len(specs) // 20) == 0 or i == len(specs):
                log.info("%d/%d done (%.0f s)", i, len(specs), time.perf_counter() - t0)
    return done, failed


# ---------------------------------------------------------------- driver


def _cost(cfg, spec: dict) -> float:
    from wfo.experiments.phase5 import _context

    sc = cfg.scenarios.scenarios[spec["instance"]]
    _, inst = _context(str(cfg.config_dir), spec["instance"])
    return (spec["budget"] or 0) * inst.n_cells * (sc.K_h + sc.K_a + sc.K_t)


def plan(cfg, runs_dir: Path, instances=None, arms=None, seeds=None) -> dict:
    """Counts of the design and of the runs' states (no run is started). A stochastic run whose greedy file does
    not exist yet cannot be hashed; it counts as missing (or 'unverified' if its file exists)."""
    specs = build_specs(cfg, runs_dir, instances, arms, seeds)
    B = cfg.scenarios.experiment.budget_evaluations
    keys = ("runs", "complete", "stale", "missing", "unverified", "blocked", "not_defined")
    rows, totals = {}, dict.fromkeys(keys, 0) | {"evaluations": 0, "seeded_budgets_pending_greedy": 0}
    for s in specs:
        r = rows.setdefault(f"{s['arm']}/{s['algorithm']}", dict.fromkeys(keys, 0))
        if s["not_defined"] or s["blocked"]:
            st = "not_defined" if s["not_defined"] else "blocked"
            r[st] += 1
            totals[st] += 1
            continue
        h, det = None, s["algorithm"] in DETERMINISTIC_METHODS
        if det:
            h = spec_hash(cfg, s)
        else:
            g = greedy_file(runs_dir, s["instance"])
            if status({"out": str(g)}, None) == COMPLETE:
                s = resolve(cfg, s, json.loads(g.read_text(encoding="utf-8")))
                h = spec_hash(cfg, s)
            elif s["budget"] is None:
                totals["seeded_budgets_pending_greedy"] += 1
            totals["evaluations"] += s["budget"] if s["budget"] is not None else B
        st = status(s, h) if h is not None else ("unverified" if Path(s["out"]).exists() else "missing")
        for d in (r, totals):
            d["runs"] += 1
            d[st] += 1
    return {"by_arm_method": rows, "totals": totals,
            "blocked_instances": sorted({s["instance"] for s in specs if s["blocked"]}),
            "design_runs_incl_blocked": totals["runs"] + totals["blocked"],
            "instances": sorted({s["instance"] for s in specs}),
            "seeds": len({s["seed"] for s in specs if s["seed"] is not None}),
            "by_instance": {i: sum(1 for s in specs if s["instance"] == i and not s["blocked"] and not s["not_defined"])
                            for i in sorted({s["instance"] for s in specs})},
            "note": "evaluations: stochastic runs only; a greedy-seeded run counts B until greedy has run"}


def run_all(cfg, runs_dir: Path, instances=None, arms=None, seeds=None, jobs: int = 1,
            overwrite_stale: bool = False) -> list[dict]:
    """Run every missing or stale run of the selection; returns short summaries of all its runs (also the ones
    skipped as complete). Raises if any run fails or a stale file is found without ``overwrite_stale``."""
    specs = [s for s in build_specs(cfg, runs_dir, instances, arms, seeds) if not s["blocked"] and not s["not_defined"]]
    blocked = sorted({s["instance"] for s in build_specs(cfg, runs_dir, instances, arms, seeds) if s["blocked"]})
    if blocked:
        if instances:
            raise ValueError(f"instances {blocked} are blocked (no normalisation bounds); remove them from --instances")
        log.warning("skipping blocked instances %s (no normalisation bounds)", blocked)
    if any(s["algorithm"] not in DETERMINISTIC_METHODS for s in specs):  # greedy is needed by every stochastic arm
        have = {(s["instance"]) for s in specs if s["arm"] == "greedy"}
        need = sorted({s["instance"] for s in specs} - have)
        if need:
            specs = build_specs(cfg, runs_dir, need, ["greedy"]) + specs
    summaries = []
    for stage in ("deterministic", "stochastic"):
        todo, skip = [], []
        for s in specs:
            det = s["algorithm"] in DETERMINISTIC_METHODS
            if det != (stage == "deterministic"):
                continue
            if not det:
                g = greedy_file(runs_dir, s["instance"])
                s = resolve(cfg, s, json.loads(g.read_text(encoding="utf-8")))
            s = {**s, "hash": spec_hash(cfg, s)}
            st = status(s, s["hash"])
            if st == "stale" and not overwrite_stale:
                raise RuntimeError(f"{s['out']} was produced by another specification; use --overwrite-stale to rerun")
            (skip if st == COMPLETE else todo).append(s)
        todo.sort(key=lambda s: -_cost(cfg, s))
        log.info("%s: %d to run, %d complete (skipped)", stage, len(todo), len(skip))
        done, failed = _execute(todo, jobs)
        if failed:
            for s, err in failed:
                log.error("FAILED %s %s %s seed %s: %s", s["arm"], s["instance"], s["algorithm"], s["seed"], err)
            raise RuntimeError(f"{len(failed)} runs failed (see the log); completed runs are kept")
        summaries += done
        for s in skip:
            summaries.append(_short(json.loads(Path(s["out"]).read_text(encoding="utf-8")), s["out"]))
    return summaries


def report_all(cfg) -> int:
    """Every table and figure of Phases 6b-7 from the run files (the report steps only, in dependency order)."""
    from wfo.experiments import phase6b, phase6c, phase6d, phase7

    ns = argparse.Namespace(config_dir=cfg.config_dir)
    for name, step in (("phase6b", phase6b.cmd_report), ("phase6c", phase6c.cmd_report),
                       ("phase6d", phase6d.cmd_report), ("phase7", phase7.cmd_report)):
        log.info("report step %s", name)
        rc = step(cfg, ns)
        if rc:
            log.error("report step %s failed (exit %s)", name, rc)
            return rc
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.make_all", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    parser.add_argument("--dry-run", action="store_true", help="count the runs and their states; run nothing")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--instances", nargs="+")
    parser.add_argument("--arms", nargs="+")
    parser.add_argument("--seeds", nargs="+", type=int)
    parser.add_argument("--overwrite-stale", action="store_true")
    parser.add_argument("--report", action="store_true",
                        help="rebuild every Phase 6-7 table and figure from the run files; run nothing")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    runs_dir = cfg.path(cfg.paths.outputs.phase6_runs)
    if args.report:
        return report_all(cfg)
    if args.dry_run:
        p = plan(cfg, runs_dir, args.instances, args.arms, args.seeds)
        cols = ("runs", "complete", "stale", "missing", "unverified", "blocked", "not_defined")
        print(f"{'arm/method':<32}" + "".join(f"{c:>12}" for c in cols))
        for k, r in list(p["by_arm_method"].items()) + [("total", p["totals"])]:
            print(f"{k:<32}" + "".join(f"{r[c]:>12}" for c in cols))
        print(f"instances {len(p['instances'])} (blocked: {', '.join(p['blocked_instances']) or 'none'}), seeds "
              f"{p['seeds']}; runnable runs {p['totals']['runs']}, design incl. blocked instances "
              f"{p['design_runs_incl_blocked']}; evaluations {p['totals']['evaluations']:,} "
              f"({p['totals']['seeded_budgets_pending_greedy']} seeded budgets pending greedy, counted as B)")
        return 0
    run_all(cfg, runs_dir, args.instances, args.arms, args.seeds, args.jobs, args.overwrite_stale)
    return 0


if __name__ == "__main__":
    sys.exit(main())
