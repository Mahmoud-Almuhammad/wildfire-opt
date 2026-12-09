"""Phase 5b: checks before the budget B is fixed (algorithms.yaml phase5b).

    python -m wfo.experiments.phase5b edges [--jobs N]      grid-edge values on the tuning scenario
    python -m wfo.experiments.phase5b budget [--jobs N]     HV / best f1, f2 vs evaluations on mugla_ref
    python -m wfo.experiments.phase5b seeded [--jobs N]     greedy-seeded GA / NSGA-II pilot (diagnostic)
    python -m wfo.experiments.phase5b districts             per-district table for Phase 6 (district_stats.csv)

Each subcommand writes its own key of results/summary/phase5b_summary.json; run logs go to results/runs/phase5b/.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

import numpy as np

from wfo.config import default_config_dir, load_all
from wfo.experiments.phase5 import _context, _stats, _update_summary, propose_budget, run_jobs

log = logging.getLogger(__name__)

GRID_KEYS = {"ga": ("mutation_prob_var_per_n", "pop_size"), "nsga2": ("mutation_prob_var_per_n", "pop_size"),
             "pso": ("swarm_size", "velocity_clamp")}
INT_KEYS = ("pop_size", "swarm_size")


def _summary(cfg, key: str, value) -> None:
    _update_summary(cfg, key, value, cfg.paths.outputs.phase5b_summary)


def _tag(ov: dict) -> str:
    return "_".join(f"{k}={ov[k]:g}" for k in sorted(ov))


def _current(cfg, alg: str) -> dict:
    sec = getattr(cfg.algorithms, alg)
    return {k: (int(getattr(sec, k)) if k in INT_KEYS else float(getattr(sec, k))) for k in GRID_KEYS[alg]}


def _greedy(cfg, scenario: str, runs_dir: Path) -> dict:
    """Greedy result on ``scenario`` (deterministic; computed once and cached in the runs directory)."""
    from wfo.algorithms.runner import run

    path = runs_dir / f"greedy__{scenario}.json"
    if path.exists():
        rec = json.loads(path.read_text(encoding="utf-8"))
    else:
        _, inst = _context(str(cfg.config_dir), scenario)
        rec = run("greedy", inst, scenario, 0, None, cfg)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    res = rec["run_info"]["result"]
    if not res["feasible"]:
        raise RuntimeError(f"greedy is infeasible on {scenario}; no reference point")
    return {"f1": res["f1"], "f2": res["f2"], "selection": res["selection"], "evaluations": rec["evaluations"],
            "hv": rec["hv"], "file": cfg.rel(path)}


# ---------------------------------------------------------------- 1. grid edges


def cmd_edges(cfg, args) -> int:
    tc, edge = cfg.algorithms.tuning, cfg.algorithms.phase5b.edge_check
    runs_dir = cfg.path(cfg.paths.outputs.phase5b_runs) / "edges"
    specs = []
    for alg in ("ga", "nsga2", "pso"):
        base = _current(cfg, alg)
        for key, values in getattr(edge, alg).items():
            for v in values:
                ov = {**base, key: int(v) if key in INT_KEYS else float(v)}
                specs += [{"algorithm": alg, "scenario": tc.scenario, "seed": s, "budget": tc.budget, "overrides": ov,
                           "tag": _tag(ov), "config_dir": str(cfg.config_dir),
                           "out": str(runs_dir / f"{alg}__{tc.scenario}__{_tag(ov)}__seed{s}.json")}
                          for s in tc.seeds]
    log.info("edge check: %d runs on %s", len(specs), tc.scenario)
    results = run_jobs(specs, args.jobs)
    with cfg.path(cfg.paths.outputs.phase5_tuning).open(encoding="utf-8") as f:
        old = list(csv.DictReader(f))
    out = {"scenario": tc.scenario, "budget": tc.budget, "seeds": list(tc.seeds),
           "rule": "max median archive HV, ties -> lower IQR (as in Phase 5 tuning)", "algorithms": {}}
    for alg in ("ga", "nsga2", "pso"):
        rows = []
        for r in old:
            if r["algorithm"] == alg:
                ov = {k: (int(float(r[k])) if k in INT_KEYS else float(r[k])) for k in GRID_KEYS[alg]}
                rows.append({"config": _tag(ov), "values": ov, "hv_median": float(r["hv_median"]),
                             "hv_iqr": float(r["hv_iqr"]), "hv_min": float(r["hv_min"]), "hv_max": float(r["hv_max"]),
                             "archive_size_median": float(r["archive_size_median"]), "source": "phase5 tuning"})
        new_tags = []
        for tag in dict.fromkeys(s["tag"] for s in specs if s["algorithm"] == alg):
            rs = [r for r in results if r["algorithm"] == alg and r["tag"] == tag]
            ov = next(s["overrides"] for s in specs if s["algorithm"] == alg and s["tag"] == tag)
            st = _stats([r["hv"] for r in rs])
            rows = [r for r in rows if r["config"] != tag]
            rows.append({"config": tag, "values": ov, "hv_median": st["median"], "hv_iqr": st["iqr"],
                         "hv_min": st["min"], "hv_max": st["max"],
                         "archive_size_median": float(np.median([r["archive_size"] for r in rs])),
                         "source": "phase5b edge check"})
            new_tags.append(tag)
        rows.sort(key=lambda r: (-r["hv_median"], r["hv_iqr"]))
        for i, r in enumerate(rows, 1):
            r["rank"] = i
        current = _tag(_current(cfg, alg))
        out["algorithms"][alg] = {"current": current, "new_configs": new_tags, "winner": rows[0]["config"],
                                  "winner_values": rows[0]["values"], "changed": rows[0]["config"] != current,
                                  "table": rows}
        for r in rows:
            mark = "*" if r["config"] in new_tags else " "
            print(f"{alg:<6}{r['rank']:>3} {mark} {r['config']:<42} median HV {r['hv_median']:.5f}  IQR "
                  f"{r['hv_iqr']:.5f}  archive {r['archive_size_median']:.1f}")
        print(f"{alg}: winner {rows[0]['config']} ({'CHANGED' if out['algorithms'][alg]['changed'] else 'unchanged'})")
    _summary(cfg, "edge_check", out)
    return 0


# ---------------------------------------------------------------- 2. budget check on the real scenario


def cmd_budget(cfg, args) -> int:
    bc = cfg.algorithms.phase5b.budget_check
    runs_dir = cfg.path(cfg.paths.outputs.phase5b_runs) / "budget"
    g = _greedy(cfg, bc.scenario, cfg.path(cfg.paths.outputs.phase5b_runs))
    ref = {"greedy": [g["f1"], g["f2"]]}
    specs = [{"algorithm": alg, "scenario": bc.scenario, "seed": s, "budget": bc.max_evaluations, "tag": "budget_real",
              "reference_points": ref, "config_dir": str(cfg.config_dir),
              "out": str(runs_dir / f"{alg}__{bc.scenario}__seed{s}.json")}
             for alg in bc.algorithms for s in bc.seeds]
    log.info("budget check: %d runs x %d evaluations on %s", len(specs), bc.max_evaluations, bc.scenario)
    results = run_jobs(specs, args.jobs)
    every = cfg.algorithms.common.log_every_evaluations
    checkpoints = np.arange(every, bc.max_evaluations + 1, every)
    curves, table = {}, {}
    for alg in bc.algorithms:
        rs = [r for r in results if r["algorithm"] == alg]
        by = [{c["evaluations"]: c for c in r["convergence"]} for r in rs]
        curves[alg] = {k: np.array([[b[int(c)][k] if b[int(c)][k] is not None else np.nan for c in checkpoints]
                                    for b in by], dtype=float) for k in ("hv", "f1_min", "f2_min")}
        table[alg] = {}
        for b_at in bc.report_at:
            snaps = [b[b_at] for b in by]
            nd = [s["not_dominated_by"]["greedy"] for s in snaps]
            table[alg][str(b_at)] = {
                "hv_median": float(np.median([s["hv"] for s in snaps])),
                "f1_min_median": float(np.nanmedian([np.nan if s["f1_min"] is None else s["f1_min"] for s in snaps])),
                "f2_min_median": float(np.nanmedian([np.nan if s["f2_min"] is None else s["f2_min"] for s in snaps])),
                "share_runs_not_dominated_by_greedy": float(np.mean([n > 0 for n in nd])),
                "points_not_dominated_by_greedy": nd,
                "archive_size_median": float(np.median([s["archive_size"] for s in snaps]))}
    from wfo.viz.phase5b import budget_real_figure

    fig = cfg.path(cfg.paths.outputs.phase5b_budget_real)
    budget_real_figure(curves, checkpoints, g, bc, fig)
    out = {"scenario": bc.scenario, "seeds": list(bc.seeds), "max_evaluations": bc.max_evaluations,
           "greedy": {k: g[k] for k in ("f1", "f2", "evaluations", "hv", "file")},
           "definition": "point not dominated by greedy = better than greedy by more than a relative 1e-9 in f1 or "
                         "f2 (equal, within float noise, counts as dominated)", "configs": {alg: _current(cfg, alg) for alg in bc.algorithms},
           "at": table, "figure": cfg.rel(fig),
           "phase5_rule_on_this_scenario": propose_budget({a: curves[a]["hv"] for a in bc.algorithms}, checkpoints,
                                                          cfg.algorithms.budget_study.tolerance,
                                                          cfg.algorithms.budget_study.round_to),
           "hv_ratio_to_max": {alg: {str(b): float(np.median(curves[alg]["hv"][:, list(checkpoints).index(b)])
                                               / np.median(curves[alg]["hv"][:, -1])) for b in bc.report_at}
                               for alg in bc.algorithms}}
    _summary(cfg, "budget_check_real", out)
    print(f"greedy: f1 {g['f1']:.4f}, f2 {g['f2']:.2f}, {g['evaluations']:,} evaluations")
    for alg in bc.algorithms:
        for b_at, t in table[alg].items():
            print(f"{alg:<6} {int(b_at):>7,}  HV {t['hv_median']:.4f}  f1 {t['f1_min_median']:.4f}  "
                  f"f2 {t['f2_min_median']:.2f}  runs with a point not dominated by greedy "
                  f"{t['share_runs_not_dominated_by_greedy']:.0%}  {t['points_not_dominated_by_greedy']}")
    return 0


# ---------------------------------------------------------------- 3. greedy-seeded pilot


def _dominance_report(archive: list[dict], g: dict) -> dict:
    from wfo.algorithms.runner import dominating

    F = np.array([[a["f1"], a["f2"]] for a in archive], dtype=float).reshape(-1, 2)
    m = dominating(F, (g["f1"], g["f2"]))
    gsel = {t: sorted(v) for t, v in g["selection"].items()}
    out = {"archive_size": len(F), "n_dominating_greedy": int(m.sum()),
           "contains_greedy_selection": any({t: sorted(v) for t, v in a["selection"].items()} == gsel
                                            for a in archive)}
    if m.any():
        D = F[m]
        out |= {"max_f1_improvement": float(g["f1"] - D[:, 0].min()),
                "max_f2_improvement": float(g["f2"] - D[:, 1].min()),
                "max_f1_improvement_pct": float(100 * (g["f1"] - D[:, 0].min()) / g["f1"]),
                "max_f2_improvement_pct": float(100 * (g["f2"] - D[:, 1].min()) / g["f2"]),
                "dominating_points": [{"f1": float(a), "f2": float(b)} for a, b in D[np.argsort(D[:, 0])]]}
    return out


def cmd_seeded(cfg, args) -> int:
    sp = cfg.algorithms.phase5b.seeded_pilot
    runs_dir = cfg.path(cfg.paths.outputs.phase5b_runs) / "seeded"
    g = _greedy(cfg, sp.scenario, cfg.path(cfg.paths.outputs.phase5b_runs))
    specs = [{"algorithm": alg, "scenario": sp.scenario, "seed": s, "budget": sp.budget, "tag": "greedy_seeded",
              "seed_selection": g["selection"], "reference_points": {"greedy": [g["f1"], g["f2"]]},
              "config_dir": str(cfg.config_dir), "out": str(runs_dir / f"{alg}__{sp.scenario}__seed{s}.json")}
             for alg in sp.algorithms for s in sp.seeds]
    log.info("greedy-seeded pilot: %d runs on %s", len(specs), sp.scenario)
    results = run_jobs(specs, args.jobs)
    final_dir = cfg.path(cfg.paths.outputs.phase5_runs) / "final"
    out = {"scenario": sp.scenario, "budget": sp.budget, "seeds": list(sp.seeds), "role": "diagnostic only",
           "greedy": {k: g[k] for k in ("f1", "f2", "evaluations")},
           "seeding": "first individual of every initial population (GA: each of the 5 sub-runs) = greedy keys "
                      "(selected candidates 1.0, others uniform random < 1); greedy's own evaluations not counted",
           "algorithms": {}}
    for alg in sp.algorithms:
        runs = []
        for r in (r for r in results if r["algorithm"] == alg):
            rec = json.loads(Path(r["file"]).read_text(encoding="utf-8"))
            rep = {"seed": r["seed"], "hv": r["hv"], **_dominance_report(rec["archive"], g)}
            unseeded = final_dir / f"{alg}__{sp.scenario}__seed{r['seed']}.json"
            if unseeded.exists():
                u = json.loads(unseeded.read_text(encoding="utf-8"))
                if u["budget"] == sp.budget:
                    ud = _dominance_report(u["archive"], g)
                    rep["unseeded_phase5"] = {"hv": u["hv"], "n_dominating_greedy": ud["n_dominating_greedy"],
                                              "archive_size": ud["archive_size"],
                                              "config": {k: u["config"].get(k) for k in GRID_KEYS[alg]}}
            runs.append(rep)
        dom = [r for r in runs if r["n_dominating_greedy"] > 0]
        out["algorithms"][alg] = {
            "runs_with_points_dominating_greedy": f"{len(dom)}/{len(runs)}",
            "median_hv": float(np.median([r["hv"] for r in runs])),
            "max_f1_improvement": max((r["max_f1_improvement"] for r in dom), default=None),
            "max_f2_improvement": max((r["max_f2_improvement"] for r in dom), default=None),
            "max_f1_improvement_pct": max((r["max_f1_improvement_pct"] for r in dom), default=None),
            "max_f2_improvement_pct": max((r["max_f2_improvement_pct"] for r in dom), default=None),
            "runs": runs}
        a = out["algorithms"][alg]
        print(f"{alg}: {a['runs_with_points_dominating_greedy']} runs with points dominating greedy; median HV "
              f"{a['median_hv']:.4f}; max improvement f1 {a['max_f1_improvement']} ({a['max_f1_improvement_pct']} %), "
              f"f2 {a['max_f2_improvement']} ({a['max_f2_improvement_pct']} %)")
        for r in runs:
            print(f"   seed {r['seed']}: archive {r['archive_size']}, dominating greedy {r['n_dominating_greedy']}, "
                  f"greedy selection kept {r['contains_greedy_selection']}, d_f1 {r.get('max_f1_improvement', 0):.5f}, "
                  f"d_f2 {r.get('max_f2_improvement', 0):.4f}; unseeded {r.get('unseeded_phase5')}")
    _summary(cfg, "seeded_pilot", out)
    return 0


# ---------------------------------------------------------------- 4. districts


OUTSIDE = "(outside districts)"


def district_table(cfg) -> tuple[list[dict], dict]:
    """One row per district: demand cells (cell centroid within the district polygon), share of w, existing
    helibases / towers, candidates per type (point within), training / validation events (event centroid within,
    as stored by the Phase 2 build). Items within no district polygon form the row '(outside districts)'."""
    import geopandas as gpd
    import pandas as pd

    out = cfg.paths.outputs
    districts = gpd.read_file(cfg.path(out.admin), layer="districts")[["name", "geometry"]]
    names = sorted(districts["name"])

    def assign(gdf: gpd.GeoDataFrame) -> pd.Series:
        pts = gpd.GeoDataFrame(geometry=gdf.geometry.centroid, crs=gdf.crs, index=gdf.index)
        j = gpd.sjoin(pts, districts.to_crs(gdf.crs), how="left", predicate="within")
        j = j[~j.index.duplicated()]
        return j["name"].reindex(gdf.index).fillna(OUTSIDE)

    grid = gpd.read_file(cfg.path(out.grid), layer="grid")
    cells = grid[grid["is_demand"].astype(bool)].copy()
    cells["district"] = assign(cells)
    w_total = cells["w"].sum()
    rows = {n: {"district": n} for n in names + [OUTSIDE]}
    for n, grp in cells.groupby("district"):
        rows[n] |= {"demand_cells": len(grp), "w_share": float(grp["w"].sum() / w_total)}
    for t in ("heli", "engine", "tower"):
        c = gpd.read_file(cfg.path(out.candidates), layer=t)
        c["district"] = assign(c)
        for n, grp in c.groupby("district"):
            rows[n][f"{t}_candidates"] = len(grp)
            if t in ("heli", "tower"):
                rows[n][f"existing_{t}"] = int(grp["existing"].astype(bool).sum())
    ev = gpd.read_file(cfg.path(out.firms_events), layer="events")
    unknown = set(ev["district"]) - set(rows)
    if unknown:
        raise RuntimeError(f"event districts {sorted(unknown)} not in admin.gpkg")
    for (n, split), k in ev.groupby(["district", "split"]).size().items():
        rows[n][f"events_{split}"] = int(k)
    cols = ["district", "demand_cells", "w_share", "existing_heli", "existing_tower", "heli_candidates",
            "engine_candidates", "tower_candidates", "events_train", "events_val"]
    table = [{c: r.get(c, 0) for c in cols} for r in rows.values()]
    total = {"district": "total", **{c: sum(r[c] for r in table) for c in cols[1:]}}
    # where the items outside every district lie
    union = districts.union_all() if hasattr(districts, "union_all") else districts.unary_union
    ev_out = ev[ev["district"] == OUTSIDE]
    d_ev = ev_out.geometry.distance(union) / 1000.0
    province = gpd.read_file(cfg.path(out.admin), layer="province").to_crs(ev.crs)
    prov = province.union_all() if hasattr(province, "union_all") else province.unary_union
    info = {"outside_events": {"n": len(ev_out), "train": int((ev_out["split"] == "train").sum()),
                               "val": int((ev_out["split"] == "val").sum()),
                               "outside_province": int((~ev_out.within(prov)).sum()),
                               "note": "FIRMS events come from the province buffered by 3 x KDE bandwidth "
                                       "(15 km; decisions.md 2026-12-05), so most of these lie outside Mugla",
                               "distance_to_districts_km": {"median": float(d_ev.median()) if len(d_ev) else None,
                                                            "max": float(d_ev.max()) if len(d_ev) else None,
                                                            "within_1km": int((d_ev <= 1.0).sum())}},
            "outside_demand_cells": int(rows[OUTSIDE].get("demand_cells", 0)),
            "rule": "cell / candidate / event centroid within the OSM district polygon"}
    return table + [total], info


def cmd_districts(cfg, args) -> int:
    table, info = district_table(cfg)
    path = cfg.path(cfg.paths.outputs.district_stats)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        for r in table:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})
    _summary(cfg, "districts", {"table": cfg.rel(path), **info})
    for r in table:
        print(", ".join(f"{k}={v:.4f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))
    print(json.dumps(info))
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase5b", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("edges", "budget", "seeded"):
        sub.add_parser(name).add_argument("--jobs", type=int, default=1)
    sub.add_parser("districts")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"edges": cmd_edges, "budget": cmd_budget, "seeded": cmd_seeded, "districts": cmd_districts}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
