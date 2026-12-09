"""Phase 6a: sub-regions, instance construction and timing pilot (phase6.yaml; region.yaml sub_regions).

    python -m wfo.experiments.phase6a subregions             checks per group + map (phase6a_subregions.png)
    python -m wfo.experiments.phase6a timing [--jobs N]      one seed per arm on the largest / smallest instance
    python -m wfo.experiments.phase6a plan                   make_all --dry-run counts -> summary

Instances are built by `python -m wfo.experiments.phase6b instances` (count rule of Phase 6b); the Phase 6a
instance table (phase6a_instances.csv, rejected count rule) is kept as a record. Results go to
results/summary/phase6a_summary.json (one key per command).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np

from wfo.config import default_config_dir, load_all
from wfo.experiments.phase5 import _update_summary
from wfo.model.problem import HELI, TOWER, TYPES

log = logging.getLogger(__name__)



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
    sub.add_parser("timing").add_argument("--jobs", type=int, default=1)
    sub.add_parser("plan")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"subregions": cmd_subregions, "timing": cmd_timing,
            "plan": cmd_plan}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
