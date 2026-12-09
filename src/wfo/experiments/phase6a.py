"""Phase 6a: sub-regions, instance construction and timing pilot (phase6.yaml; region.yaml sub_regions).

    python -m wfo.experiments.phase6a subregions             checks per group + map (phase6a_subregions.png)
    python -m wfo.experiments.phase6a instances [--check]    instance files, K, c, greedy, normalisation, CSV
    python -m wfo.experiments.phase6a timing [--jobs N]      one seed per arm on the largest / smallest instance
    python -m wfo.experiments.phase6a plan                   make_all --dry-run counts -> summary

`instances` prints the scenarios.yaml entries (K, normalisation) of the 12 instances; `--check` recomputes them
and compares with scenarios.yaml. Results go to results/summary/phase6a_summary.json (one key per command) and
phase6a_instances.csv.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import logging
import sys
from pathlib import Path

import numpy as np

from wfo.config import default_config_dir, load_all
from wfo.experiments.phase5 import _update_summary
from wfo.model.problem import ENGINE, HELI, TOWER, TYPES

log = logging.getLogger(__name__)

K_KEYS = {HELI: "K_h", ENGINE: "K_a", TOWER: "K_t"}
EXACT_MAX_SETS = 5_000_000  # enumerate tower subsets for the exact max coverage only up to this many (run time)


def _summary(cfg, key: str, value) -> None:
    _update_summary(cfg, key, value, cfg.paths.outputs.phase6a_summary)


def _to_builtin(x):
    if isinstance(x, dict):
        return {str(k): _to_builtin(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_to_builtin(v) for v in x]
    if isinstance(x, np.generic):
        return x.item()
    return x


# ---------------------------------------------------------------- assignment


def assignment(cfg) -> dict:
    """District of every demand cell, candidate and event of the reference instance (centroid in the polygon;
    demand cells in no polygon -> nearest district), the district adjacency and per-district statistics."""
    import geopandas as gpd

    from wfo.model import subregion as sr
    from wfo.model.instance import load_instance

    c6 = cfg.phase6.construction
    out = cfg.paths.outputs
    ref = load_instance(cfg.path(cfg.scenarios.scenarios[c6.reference_scenario].instance))
    districts = gpd.read_file(cfg.path(out.admin), layer="districts")[["name", "geometry"]].to_crs(ref.meta["crs"])
    names = sorted(districts["name"])
    wanted = [d for s in cfg.region.sub_regions for d in s.districts]
    missing = sorted(set(wanted) - set(names))
    if missing:
        raise RuntimeError(f"region.yaml sub_regions name districts {missing} that are not in admin.gpkg {names}")
    unused = sorted(set(names) - set(wanted))
    if unused:
        raise RuntimeError(f"districts {unused} are in no sub-region (region.yaml sub_regions)")

    cell = sr.points_in_districts(ref.cell_xy, districts)
    outside = cell == sr.UNASSIGNED
    near, dist = sr.nearest_district(ref.cell_xy[outside], districts)
    cell[outside] = near
    cand = {t: sr.points_in_districts(getattr(ref, f"{t}_xy"), districts) for t in TYPES}
    ev = gpd.read_file(cfg.path(out.firms_events), layer="events").to_crs(ref.meta["crs"])
    ev_d = sr.points_in_districts(np.column_stack([ev.geometry.x, ev.geometry.y]), districts)
    stored = ev["district"].to_numpy(dtype=object)
    inside = ev_d != sr.UNASSIGNED
    if not np.array_equal(ev_d[inside], stored[inside]):
        raise RuntimeError("event districts differ from those stored by the Phase 2 build")
    adj = sr.adjacency(districts, c6.adjacency_tolerance_m)

    stats = {}
    for d in names:
        m = cell == d
        stats[d] = {"demand_cells": int(m.sum()), "w": float(ref.w[m].sum()),
                    "outside_cells_assigned": int((m & outside).sum()),
                    "events_train": int(((ev_d == d) & (ev["split"] == "train").to_numpy()).sum()),
                    "events_val": int(((ev_d == d) & (ev["split"] == c6.validation_split).to_numpy()).sum())}
        for t in TYPES:
            stats[d][f"{t}_candidates"] = int((cand[t] == d).sum())
            stats[d][f"existing_{t}"] = int(((cand[t] == d) & getattr(ref, f"{t}_existing")).sum())
    return {"ref": ref, "districts": districts, "cell": cell, "outside": outside,
            "outside_distance_m": dist, "cand": cand, "events": ev, "event_district": ev_d, "adjacency": adj,
            "district_stats": stats,
            "candidates_outside": {t: int((cand[t] == sr.UNASSIGNED).sum()) for t in TYPES}}


def _group_stats(groups: dict[str, list[str]], stats: dict) -> dict:
    keys = next(iter(stats.values())).keys()
    return {g: {k: sum(stats[d][k] for d in ds) for k in keys} for g, ds in groups.items()}


def _check_groups(cfg, groups: dict[str, list[str]], stats: dict, adj: dict) -> dict:
    from wfo.model.subregion import components

    c6 = cfg.phase6.construction
    gs = _group_stats(groups, stats)
    out = {}
    for g, ds in groups.items():
        comps = components(ds, adj)
        s = gs[g]
        checks = {"contiguous": len(comps) == 1,
                  **{f"min_{t}_candidates": s[f"{t}_candidates"] >= c6.min_candidates_per_type for t in TYPES},
                  "min_validation_events": s["events_val"] >= c6.min_validation_events}
        out[g] = {"components": comps, "checks": checks, "passes": all(checks.values())}
    return out


def _propose_fixes(cfg, groups: dict[str, list[str]], stats: dict, adj: dict, failing: list[str]) -> list[dict]:
    """Single-district moves between a failing group and a neighbouring group after which every group passes;
    smallest change in the groups' share of w first."""
    total_w = sum(s["w"] for s in stats.values())
    owner = {d: g for g, ds in groups.items() for d in ds}
    moves = []
    for g in failing:
        for d, h in owner.items():
            for src, dst in ((h, g), (g, h)):
                if src == dst or owner[d] != src or len(groups[src]) == 1:
                    continue
                if not adj[d] & set(groups[dst]):
                    continue
                new = {k: [x for x in v if x != d] for k, v in groups.items()}
                new[dst] = sorted(new[dst] + [d])
                res = _check_groups(cfg, new, stats, adj)
                if all(r["passes"] for r in res.values()):
                    moves.append({"move": d, "from": src, "to": dst, "w_share_moved": stats[d]["w"] / total_w})
    uniq = {(m["move"], m["from"], m["to"]): m for m in moves}
    return sorted(uniq.values(), key=lambda m: m["w_share_moved"])


# ---------------------------------------------------------------- subregions


def cmd_subregions(cfg, args) -> int:
    import geopandas as gpd

    a = assignment(cfg)
    groups = {s.name: list(s.districts) for s in cfg.region.sub_regions}
    labels = {s.name: s.label for s in cfg.region.sub_regions}
    stats = a["district_stats"]
    total_w = sum(s["w"] for s in stats.values())
    checks = _check_groups(cfg, groups, stats, a["adjacency"])
    gs = _group_stats(groups, stats)
    failing = [g for g, r in checks.items() if not r["passes"]]
    fixes = _propose_fixes(cfg, groups, stats, a["adjacency"], failing) if failing else []
    out = {"rule": "demand cell, candidate, existing facility and event belong to the district whose polygon contains "
                   "its centroid; demand cells in no polygon -> nearest district (distance to the polygon)",
           "adjacency_tolerance_m": cfg.phase6.construction.adjacency_tolerance_m,
           "outside_cells": {"n": int(a["outside"].sum()),
                             "per_district": {d: s["outside_cells_assigned"] for d, s in stats.items()
                                              if s["outside_cells_assigned"]},
                             "distance_m": {"median": float(np.median(a["outside_distance_m"])),
                                            "max": float(np.max(a["outside_distance_m"]))}},
           "candidates_outside_districts": a["candidates_outside"],
           "events_outside_districts": int((a["event_district"] == "").sum()),
           "groups": {}, "all_pass": not failing, "proposed_fixes": fixes,
           "note": "fixes are proposals only; region.yaml is not changed"}
    for g, ds in groups.items():
        s = gs[g]
        out["groups"][g] = {"label": labels[g], "districts": ds, "demand_cells": s["demand_cells"],
                            "w_share": s["w"] / total_w, "outside_cells_assigned": s["outside_cells_assigned"],
                            "candidates": {t: s[f"{t}_candidates"] for t in TYPES},
                            "existing": {t: s[f"existing_{t}"] for t in TYPES},
                            "events": {"train": s["events_train"], "val": s["events_val"]},
                            **checks[g]}
    from wfo.viz.phase6a import subregions_map

    grid = gpd.read_file(cfg.path(cfg.paths.outputs.grid), layer="grid")
    province = gpd.read_file(cfg.path(cfg.paths.outputs.admin), layer="province").to_crs(a["districts"].crs)
    ref = a["ref"]
    owner = {d: g for g, ds in groups.items() for d in ds}
    cell_group = dict(zip(ref.cell_id.tolist(), (owner[d] for d in a["cell"])))
    fig = cfg.path(cfg.paths.outputs.phase6a_subregions)
    subregions_map(grid, cell_group, a["districts"], province, groups, labels,
                   {t: getattr(ref, f"{t}_xy")[getattr(ref, f"{t}_existing")] for t in (HELI, TOWER)},
                   {g: out["groups"][g] for g in groups}, fig)
    out["figure"] = cfg.rel(fig)
    _summary(cfg, "sub_regions", _to_builtin(out))
    for g, r in out["groups"].items():
        print(f"{g} {r['label']:<6} {', '.join(r['districts'])}: cells {r['demand_cells']}, w {r['w_share']:.3f}, "
              f"outside cells {r['outside_cells_assigned']}, candidates {r['candidates']}, existing {r['existing']}, "
              f"events {r['events']}, components {r['components']} -> {'pass' if r['passes'] else 'FAIL ' + str(r['checks'])}")
    print("outside cells per district:", out["outside_cells"]["per_district"])
    if fixes:
        print("proposed fixes:", fixes)
    return 0 if not failing else 1


# ---------------------------------------------------------------- instances


def _params(cfg, K: dict[str, int]):
    from wfo.model.problem import problem_params

    base = problem_params(cfg, cfg.phase6.construction.reference_scenario)
    return dataclasses.replace(base, K_h=K[HELI], K_a=K[ENGINE], K_t=K[TOWER], tower_coverage_min=None)


def build_instances(cfg, write: bool = True) -> list[dict]:
    """Sub-region instance files and, per Phase 6 instance, K, c, greedy / existing-anchored results and the
    normalisation bounds (computed before any algorithm run)."""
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
    inst_dir = cfg.path(cfg.paths.outputs.phase6_instances)
    rows = []
    for s in cfg.region.sub_regions:
        cells = np.isin(a["cell"], s.districts)
        cand = {t: np.isin(a["cand"][t], s.districts) for t in TYPES}
        ev = np.isin(a["event_district"], s.districts)
        inst = sr.slice_instance(ref, cells, cand, s.name, "python -m wfo.experiments.phase6a instances",
                                 sub_region=s.name, label=s.label, districts=list(s.districts),
                                 parent_file=cfg.rel(cfg.path(ref_sc.instance)),
                                 outside_cells_assigned=int((cells & a["outside"]).sum()))
        path = inst_dir / f"{s.name}.npz"
        if write:
            save_instance(path, inst)
        share = float(ref.w[cells].sum())
        n_cand = {t: inst.n_heli if t == HELI else inst.n_engine if t == ENGINE else inst.n_tower for t in TYPES}
        Ks, notes = sr.scale_counts(ref_K, share, dict(c6.resource_levels), n_cand)
        for ic in (i for i in cfg.phase6.instances if i.sub_region == s.name):
            K = Ks[ic.level]
            params = _params(cfg, K)
            problem = Problem(inst, params, counter=EvaluationCounter(), name=ic.name)
            g = baselines.greedy(problem)
            ex = baselines.existing_anchored(problem) if existing_defined(problem) else None
            row = {"instance": ic.name, "sub_region": s.name, "label": s.label, "level": ic.level,
                   "level_factor": c6.resource_levels[ic.level], "districts": "; ".join(s.districts),
                   "file": cfg.rel(path), "demand_cells": inst.n_cells,
                   "outside_cells_assigned": int((cells & a["outside"]).sum()), "w_share": share,
                   **{f"{t}_candidates": n_cand[t] for t in TYPES},
                   **{f"existing_{t}": int(getattr(inst, f"{t}_existing").sum()) for t in TYPES},
                   **{K_KEYS[t]: K[t] for t in TYPES},
                   **{f"{K_KEYS[t]}_raw": c6.resource_levels[ic.level] * ref_K[t] * share for t in TYPES},
                   "K_adjustments": [n for n in notes if n["level"] == ic.level],
                   "c": problem.coverage_min, "max_coverage_K_t_greedy": sr.max_tower_coverage(inst, K[TOWER]),
                   "max_coverage_K_t_exact": (None if g["feasible"] else
                                              sr.max_tower_coverage_exact(inst, K[TOWER], EXACT_MAX_SETS)),
                   "greedy_f1": g["f1"], "greedy_f2": g["f2"], "greedy_coverage": g["coverage"],
                   "greedy_feasible": g["feasible"], "greedy_evaluations": g["evaluations"],
                   "existing_defined": ex is not None,
                   "existing_f1": ex["f1"] if ex else None, "existing_f2": ex["f2"] if ex else None,
                   "existing_feasible": ex["feasible"] if ex else None,
                   "existing_evaluations": ex["evaluations"] if ex else None,
                   "events_train": int((ev & (a["events"]["split"] == "train").to_numpy()).sum()),
                   "events_val": int((ev & (a["events"]["split"] == c6.validation_split).to_numpy()).sum())}
            mx = row["max_coverage_K_t_exact"]
            row["feasible_set"] = ("non-empty (greedy is feasible)" if g["feasible"] else
                                   "unknown" if mx is None else
                                   "empty (exact max coverage of K_t towers < c)" if mx < row["c"] else
                                   "non-empty (exact max coverage >= c)")
            try:
                b = reference_bounds(cfg, ic.name, inst, params)
                row |= {"ideal_f1": b["ideal"][0], "ideal_f2": b["ideal"][1], "nadir_f1": b["nadir"][0],
                        "nadir_f2": b["nadir"][1], "n_feasible_reference": b["n_feasible"],
                        "random_feasible": b["sources"]["random_feasible"], "normalisation_error": None}
            except RuntimeError as exc:
                row |= {"ideal_f1": None, "ideal_f2": None, "nadir_f1": None, "nadir_f2": None,
                        "n_feasible_reference": None, "random_feasible": None, "normalisation_error": str(exc)}
            rows.append(row)
            log.info("%s: K %s, c %.4f, greedy f1 %.3f feasible %s", ic.name, K, row["c"], g["f1"], g["feasible"])
    return rows


CSV_COLUMNS = ["instance", "sub_region", "label", "level", "level_factor", "districts", "demand_cells",
               "outside_cells_assigned", "w_share", "heli_candidates", "engine_candidates", "tower_candidates",
               "existing_heli", "existing_engine", "existing_tower", "K_h", "K_a", "K_t", "K_h_raw", "K_a_raw",
               "K_t_raw", "c", "max_coverage_K_t_greedy", "max_coverage_K_t_exact", "feasible_set", "greedy_f1", "greedy_f2", "greedy_coverage",
               "greedy_feasible", "greedy_evaluations", "existing_defined", "existing_f1", "existing_f2",
               "existing_feasible", "ideal_f1", "ideal_f2", "nadir_f1", "nadir_f2", "n_feasible_reference",
               "random_feasible", "events_train", "events_val"]


def scenario_yaml(rows: list[dict]) -> str:
    lines = []
    for r in rows:
        if r["ideal_f1"] is None:
            note = (f"    # BLOCKED: feasible set {r['feasible_set']}; greedy "
                    f"{'feasible' if r['greedy_feasible'] else 'infeasible'}; {r['normalisation_error']}")
            nm = "null  # TODO(Phase 6): Mahmud decides (phase6a_summary.json instances)"
        else:
            note = (f"    # {r['n_feasible_reference']} feasible reference solutions ({r['random_feasible']}/1000 random + "
                    f"greedy{' + existing-anchored' if r['existing_defined'] else ''})")
            nm = f"{{ideal: [{r['ideal_f1']!r}, {r['ideal_f2']!r}], nadir: [{r['nadir_f1']!r}, {r['nadir_f2']!r}]}}"
        lines += [f"  {r['instance']}:", f"    instance: {r['file']}", f"    K_h: {r['K_h']}", f"    K_a: {r['K_a']}",
                  f"    K_t: {r['K_t']}", "    tower_coverage_min: null", note, f"    normalisation: {nm}"]
    return "\n".join(lines)


def check_scenarios(cfg, rows: list[dict]) -> list[str]:
    """Differences between the computed instances and scenarios.yaml (empty = all match)."""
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
    path = cfg.path(cfg.paths.outputs.phase6a_instances)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) and not k.startswith(("ideal", "nadir")) else v)
                        for k, v in r.items()})
    ref = cfg.phase6.construction.reference_scenario
    sc = cfg.scenarios.scenarios[ref]
    out = {"table": cfg.rel(path), "reference_scenario": ref,
           "reference_counts": {"K_h": sc.K_h, "K_a": sc.K_a, "K_t": sc.K_t},
           "count_semantics": "K = number of sites selected per type in a solution (existing sites are ordinary "
                              "candidates, flagged but not fixed). mugla_ref: K_h 12 = existing helibases, K_t 28 = "
                              "existing towers, K_a 30 = placeholder (scenarios.yaml)",
           "count_rule": "K = round_half_up(factor x reference K x share of total w), >= 1, <= candidates of the type; "
                         "equal levels separated by 1 (higher level raised, or lower level lowered at the candidate limit)",
           "levels": dict(cfg.phase6.construction.resource_levels),
           "greedy_infeasible": [r["instance"] for r in rows if not r["greedy_feasible"]],
           "no_feasible_solution": [r["instance"] for r in rows if r["feasible_set"].startswith("empty")],
           "normalisation_failed": [r["instance"] for r in rows if r["normalisation_error"]],
           "existing_not_defined": [r["instance"] for r in rows if not r["existing_defined"]],
           "instances": rows}
    _summary(cfg, "instances", _to_builtin(out))
    for r in rows:
        print(f"{r['instance']:<8} cells {r['demand_cells']:>5}  w {r['w_share']:.3f}  K {r['K_h']}/{r['K_a']}/{r['K_t']} "
              f"(raw {r['K_h_raw']:.2f}/{r['K_a_raw']:.2f}/{r['K_t_raw']:.2f})  c {r['c']:.4f} (max {r['max_coverage_K_t_greedy']:.4f})  "
              f"greedy f1 {r['greedy_f1']:.3f} f2 {r['greedy_f2']:.1f} cov {r['greedy_coverage']:.4f} "
              f"{'feasible' if r['greedy_feasible'] else 'INFEASIBLE'} ({r['greedy_evaluations']} ev)  "
              f"existing {'yes' if r['existing_defined'] else 'no'}  ref feasible {r['n_feasible_reference']}  "
              f"{r['K_adjustments'] or ''}")
    print("\n# scenarios.yaml entries:\n" + scenario_yaml(rows))
    return 0


# ---------------------------------------------------------------- timing pilot


def _cost(cfg, name: str, inst) -> float:
    """Per-evaluation work proxy: demand cells x selected sites (the evaluation loops over both)."""
    sc = cfg.scenarios.scenarios[name]
    return float(inst.n_cells * (sc.K_h + sc.K_a + sc.K_t))


def cmd_timing(cfg, args) -> int:
    from wfo.experiments import make_all
    from wfo.experiments.phase5 import _context

    names = [i.name for i in cfg.phase6.instances]
    cost = {n: _cost(cfg, n, _context(str(cfg.config_dir), n)[1]) for n in names}
    runnable = [n for n in names if cfg.scenarios.scenarios[n].normalisation is not None]
    largest, smallest = max(runnable, key=cost.get), min(runnable, key=cost.get)
    runs_dir = cfg.path(cfg.paths.outputs.phase6a_runs) / "timing"
    seed = cfg.phase6.timing_pilot_seed
    results = make_all.run_all(cfg, runs_dir, instances=[largest, smallest], seeds=[seed], jobs=args.jobs,
                               overwrite_stale=True)
    by = {}
    for r in results:
        by.setdefault((r["arm"], r["algorithm"]), {})[r["instance"]] = r["wall_time_s"]

    def estimate(spec) -> float:
        """Wall time of one run: per arm and method, linear in the cost proxy through the two measured instances
        (deterministic methods and arms not defined on a measured instance: the larger measured value)."""
        t = by.get((spec["arm"], spec["algorithm"]), {})
        if len(t) < 2:
            return max(t.values())
        x0, x1, y0, y1 = cost[smallest], cost[largest], t[smallest], t[largest]
        return max(y0 + (y1 - y0) / (x1 - x0) * (cost[spec["instance"]] - x0), min(y0, y1))

    specs = [s for s in make_all.build_specs(cfg, cfg.path(cfg.paths.outputs.phase6_runs)) if not s["not_defined"]]
    est = {}
    for scope, sel in (("runnable_now", [s for s in specs if not s["blocked"]]), ("all_12_instances", specs)):
        tot = sum(estimate(s) for s in sel)
        by_arm = {}
        for s in sel:
            by_arm[f"{s['arm']}/{s['algorithm']}"] = by_arm.get(f"{s['arm']}/{s['algorithm']}", 0.0) + estimate(s)
        est[scope] = {"runs": len(sel), "worker_hours": tot / 3600, "wall_hours": tot / args.jobs / 3600,
                      "worker_hours_by_arm_method": {k: v / 3600 for k, v in by_arm.items()}}
    import os

    out = {"instances": {"largest": largest, "smallest": smallest}, "cost_proxy": cost,
           "cost_proxy_definition": "demand cells x (K_h + K_a + K_t); chosen among the runnable (not blocked) instances",
           "seed": seed, "jobs": args.jobs, "logical_cpus": os.cpu_count(),
           "runs": [{k: r[k] for k in ("arm", "algorithm", "instance", "seed", "budget", "evaluations", "wall_time_s")}
                    for r in results],
           "estimate": est,
           "method": "per arm and method, wall time per run linear in the cost proxy through the two measured "
                     "instances; the pilot ran its stochastic runs in parallel on `jobs` workers (times under load); "
                     "Phase 6 wall time = sum of estimated run times / jobs, assuming the workers stay busy; blocked "
                     "instances at their current sizes"}
    _summary(cfg, "timing_pilot", _to_builtin(out))
    for r in sorted(results, key=lambda r: (r["instance"], r["arm"], r["algorithm"])):
        print(f"{r['instance']:<8} {r['arm']:<20} {r['algorithm']:<18} {r['evaluations']:>6} ev  {r['wall_time_s']:7.1f} s")
    for scope, e in est.items():
        print(f"{scope}: {e['runs']} runs, {e['worker_hours']:.2f} worker-hours, {e['wall_hours']:.2f} h wall "
              f"with {args.jobs} workers")
    return 0


def cmd_plan(cfg, args) -> int:
    from wfo.experiments import make_all

    p = make_all.plan(cfg, cfg.path(cfg.paths.outputs.phase6_runs))
    _summary(cfg, "make_all_dry_run", _to_builtin(p))
    print(json.dumps(p["totals"]), p["blocked_instances"], p["design_runs_incl_blocked"])
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase6a", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("subregions")
    sub.add_parser("instances").add_argument("--check", action="store_true")
    sub.add_parser("timing").add_argument("--jobs", type=int, default=1)
    sub.add_parser("plan")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"subregions": cmd_subregions, "instances": cmd_instances, "timing": cmd_timing,
            "plan": cmd_plan}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
