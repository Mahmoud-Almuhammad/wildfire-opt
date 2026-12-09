"""Phase 6c: out-of-sample validation, existing-layout comparison, uniform-w control, scale case, sequential timing.

    python -m wfo.experiments.phase6c uniform-instances [--check] [--write-config]
                                         uniform-w instance files, greedy / existing layout, normalisation bounds
    python -m wfo.experiments.phase6c run --jobs N
                                         make_all for the uniform-w control and the scale case (+ their greedy runs)
    python -m wfo.experiments.phase6c report
                                         validation metrics, existing-layout table, paired and uniform-w tests,
                                         scale case, figures
    python -m wfo.experiments.phase6c timing
                                         sequential timing (one worker; run it with nothing else running)

The design was pre-registered in configs/phase6.yaml (section phase6c; arms nsga2_uniform_w, scale, scale_existing)
and docs/decisions.md (2026-12-09, Phase 6c) before any Phase 6c computation. Results: results/summary/phase6c_*.csv,
phase6c_summary.json (one key per command) and results/figures/phase6c_*.png.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import logging
import math
import platform
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from wfo.config import DETERMINISTIC_METHODS, default_config_dir, load_all
from wfo.experiments.phase5 import _update_summary
from wfo.experiments.phase6a import _to_builtin
from wfo.model.problem import ENGINE, HELI, TOWER, TYPES

log = logging.getLogger(__name__)

UW = "_uw"                      # scenario suffix of the uniform-w control (scenarios.yaml)
UW_ARM = "nsga2_uniform_w"
SCALE_ARMS = ("scale", "scale_existing")
PROVINCE = "province"           # event group of the scale case (mugla_ref)
SELECTIONS = {"min_f1": ("f1", "f2"), "min_f2": ("f2", "f1")}   # sort keys (ties by the other objective)
METRICS = ("mean_t", "median_t", "share_within_threshold", "mean_A")
K_KEYS = {HELI: "K_h", ENGINE: "K_a", TOWER: "K_t"}


def _summary(cfg, key: str, value) -> None:
    _update_summary(cfg, key, _to_builtin(value), cfg.paths.outputs.phase6c_summary)


def _read_summary(cfg) -> dict:
    path = cfg.path(cfg.paths.outputs.phase6c_summary)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_csv(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    """CSV with floats to 8 significant digits (p-values keep their magnitude)."""
    columns = columns or (list(rows[0]) if rows else [])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (float(f"{v:.8g}") if isinstance(v, float) else v) for k, v in r.items()})


def risk_scenario(name: str) -> str:
    """The risk-w scenario of a uniform-w scenario (R1_low_uw -> R1_low); other names unchanged."""
    return name[:-len(UW)] if name.endswith(UW) else name


def uw_scenarios(cfg) -> list[str]:
    return list(cfg.phase6.arm_instances(UW_ARM))


def _level(cfg, scenario: str) -> tuple[str, str]:
    """(sub_region, level) of a Phase 6 scenario (or its uniform-w twin); (PROVINCE, '') for mugla_ref."""
    name = risk_scenario(scenario)
    for ic in cfg.phase6.instances:
        if ic.name == name:
            return ic.sub_region, ic.level
    return PROVINCE, ""


# ---------------------------------------------------------------- uniform-w instances


def uniform_instance(inst, name: str):
    """The same instance with w = 1/N on its demand cells; every other array unchanged."""
    from wfo.model.instance import Instance

    kw = {f.name: getattr(inst, f.name) for f in dataclasses.fields(inst)}
    kw["w"] = np.full(inst.n_cells, 1.0 / inst.n_cells)
    kw["meta"] = {**inst.meta, "name": name, "w_form": "uniform",
                  "source": f"{inst.meta['name']} with w = 1/N on its {inst.n_cells} demand cells "
                            "(Phase 6c uniform-w control; decisions.md 2026-12-09, Phase 6c)",
                  "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return Instance(**kw)


def _same_but_w(a, b) -> bool:
    from wfo.model.instance import ARRAY_KINDS, OPTIONAL_KINDS

    keys = [k for k in list(ARRAY_KINDS) + list(OPTIONAL_KINDS) if k != "w"]
    return all(np.array_equal(getattr(a, k), getattr(b, k)) for k in keys)


def build_uniform(cfg, write: bool = True) -> list[dict]:
    """Uniform-w instance files (one per sub-region) and, per uniform-w scenario, c, greedy / existing layout and
    the normalisation bounds by the Phase 6b reference-set procedure (fixed before any uniform-w run)."""
    from wfo.algorithms import baselines
    from wfo.algorithms.normalisation import existing_defined, reference_bounds
    from wfo.experiments.phase6b import instance_gates
    from wfo.model.instance import load_instance, save_instance
    from wfo.model.problem import EvaluationCounter, Problem, problem_params

    c6 = cfg.phase6.construction
    rows, files = [], {}
    for name in uw_scenarios(cfg):
        sc, risk = cfg.scenarios.scenarios[name], cfg.scenarios.scenarios[risk_scenario(name)]
        path = cfg.path(sc.instance)
        if path not in files:
            src = load_instance(cfg.path(risk.instance))
            if write:
                inst = uniform_instance(src, path.stem)
                save_instance(path, inst)
            inst = load_instance(path)
            if not _same_but_w(inst, src) or not np.allclose(inst.w, 1.0 / inst.n_cells, rtol=0, atol=1e-15):
                raise RuntimeError(f"{path} is not {risk.instance} with uniform w; rebuild it (without --check)")
            files[path] = (inst, src)
        inst, src = files[path]
        params = problem_params(cfg, name)
        problem = Problem(inst, params, counter=EvaluationCounter(), name=name)
        risk_problem = Problem(src, problem_params(cfg, risk_scenario(name)), counter=EvaluationCounter())
        g = baselines.greedy(problem)
        ex = baselines.existing_anchored(problem) if existing_defined(problem) else None
        b = reference_bounds(cfg, name, inst, params, n_tower_anchored=c6.normalisation_n_tower_anchored,
                             tower_anchored_seed=c6.normalisation_tower_anchored_seed)
        sub, level = _level(cfg, name)
        row = {"instance": name, "risk_instance": risk_scenario(name), "sub_region": sub, "level": level,
               "file": cfg.rel(path), "demand_cells": inst.n_cells, **{K_KEYS[t]: problem.K[t] for t in TYPES},
               "c": problem.coverage_min, "c_risk_w": risk_problem.coverage_min,
               "greedy_f1": g["f1"], "greedy_f2": g["f2"], "greedy_coverage": g["coverage"],
               "greedy_feasible": g["feasible"], "greedy_evaluations": g["evaluations"],
               "existing_defined": ex is not None, "existing_f1": ex["f1"] if ex else None,
               "existing_f2": ex["f2"] if ex else None, "existing_feasible": ex["feasible"] if ex else None,
               "ideal_f1": b["ideal"][0], "ideal_f2": b["ideal"][1], "nadir_f1": b["nadir"][0],
               "nadir_f2": b["nadir"][1], "n_feasible_reference": b["n_feasible"],
               "random_feasible": b["sources"]["random_feasible"],
               "tower_anchored_feasible": b["sources"].get("tower_anchored_feasible"),
               "reference_evaluations": b["evaluations"]}
        row["gates"] = instance_gates(cfg, row)
        rows.append(row)
        log.info("%s: c %.4f (risk-w c %.4f), greedy feasible %s, feasible reference %d", name, row["c"],
                 row["c_risk_w"], g["feasible"], b["n_feasible"])
    return rows


def _normalisation_line(r: dict) -> str:
    return (f"    # {r['n_feasible_reference']} feasible reference solutions ({r['random_feasible']}/1000 uniform + "
            f"{r['tower_anchored_feasible']}/1000 tower-anchored + greedy"
            f"{' + existing layout' if r['existing_defined'] else ''})\n"
            f"    normalisation: {{ideal: [{r['ideal_f1']!r}, {r['ideal_f2']!r}], "
            f"nadir: [{r['nadir_f1']!r}, {r['nadir_f2']!r}]}}\n")


def write_normalisation(cfg, rows: list[dict]) -> None:
    """Replace the uniform-w scenarios' 'normalisation: null  # TODO(Phase 6c)' lines in scenarios.yaml."""
    from wfo.config import SCENARIOS_FILE

    path = cfg.config_dir / SCENARIOS_FILE
    s = path.read_text(encoding="utf-8")
    for r in rows:
        pat = re.compile(rf"(\n  {re.escape(r['instance'])}:\n(?:    (?!normalisation).*\n)*)"
                         r"    normalisation: null[^\n]*\n")
        s, n = pat.subn(lambda m: m.group(1) + _normalisation_line(r), s, count=1)
        if n != 1:
            raise RuntimeError(f"{r['instance']}: no 'normalisation: null' line to replace in {SCENARIOS_FILE}")
    path.write_text(s, encoding="utf-8")


def check_normalisation(cfg, rows: list[dict]) -> list[str]:
    bad = []
    for r in rows:
        sc = cfg.scenarios.scenarios[r["instance"]]
        want = [r["ideal_f1"], r["ideal_f2"], r["nadir_f1"], r["nadir_f2"]]
        have = None if sc.normalisation is None else [*sc.normalisation.ideal, *sc.normalisation.nadir]
        if have is None or not np.allclose(want, have, rtol=1e-12):
            bad.append(f"{r['instance']}: normalisation {have} != {want}")
    return bad


def cmd_uniform_instances(cfg, args) -> int:
    rows = build_uniform(cfg, write=not args.check)
    gates = {r["instance"]: r["gates"] for r in rows}
    all_pass = all(all(g.values()) for g in gates.values())
    if args.write_config:
        if not all_pass:
            print("a gate failed; scenarios.yaml not changed")
            return 1
        write_normalisation(cfg, rows)
        cfg = load_all(cfg.config_dir)
    mismatch = check_normalisation(cfg, rows)
    _summary(cfg, "uniform_instances", {
        "rows": rows, "gates_all_pass": all_pass, "scenarios_yaml_matches": not mismatch, "mismatch": mismatch,
        "note": "w = 1/N on the instance's demand cells everywhere w enters (f1, f2, f2_alt, tower coverage; "
                "c = the existing towers' coverage under uniform w); reference set as in Phase 6b"})
    for r in rows:
        print(f"{r['instance']:<12} c {r['c']:.4f} (risk-w {r['c_risk_w']:.4f}) greedy feasible {r['greedy_feasible']} "
              f"existing {r['existing_feasible']} reference feasible {r['n_feasible_reference']} gates "
              f"{'pass' if all(r['gates'].values()) else r['gates']}")
    if mismatch:
        print("scenarios.yaml differs:\n  " + "\n  ".join(mismatch))
    return 0 if all_pass and not mismatch else 1


# ---------------------------------------------------------------- runs


def phase6c_run_arms() -> list[str]:
    return ["greedy", UW_ARM, *SCALE_ARMS]


def cmd_run(cfg, args) -> int:
    from wfo.experiments import make_all

    u = _read_summary(cfg).get("uniform_instances")
    if not u or not u["gates_all_pass"]:
        print("uniform-w gates have not passed (phase6c uniform-instances); not running")
        return 1
    if check_normalisation(cfg, u["rows"]):
        print("scenarios.yaml differs from the uniform-w bounds; rerun phase6c uniform-instances --check")
        return 1
    instances = uw_scenarios(cfg) + list(cfg.phase6.arm_instances("scale"))
    t0 = time.perf_counter()
    res = make_all.run_all(cfg, cfg.path(cfg.paths.outputs.phase6_runs), instances=instances,
                           arms=phase6c_run_arms(), jobs=args.jobs)
    _summary(cfg, "run", {"jobs": args.jobs, "runs_returned": len(res), "instances": instances,
                          "arms": phase6c_run_arms(), "runs_dir": cfg.rel(cfg.path(cfg.paths.outputs.phase6_runs)),
                          "note": "wall time of parallel runs is not reported (decisions.md 2026-12-09, Phase 6c)"})
    log.info("phase6c run: %d runs (%.1f min)", len(res), (time.perf_counter() - t0) / 60)
    return 0


# ---------------------------------------------------------------- validation events


def validation_events(cfg) -> dict:
    """Validation events per event group (sub-region name, or PROVINCE for mugla_ref), with their lattice cell and
    whether / why they are excluded (pre-registered rule, phase6.yaml phase6c.validation)."""
    import geopandas as gpd
    import shapely

    from wfo.data.boundary import PROVINCE_LAYER
    from wfo.experiments.phase6a import assignment
    from wfo.grid.build import GRID_LAYER, make_lattice

    a = assignment(cfg)
    ref, ev = a["ref"], a["events"]
    out = cfg.paths.outputs
    province = gpd.read_file(cfg.path(out.admin), layer=PROVINCE_LAYER).to_crs(ref.meta["crs"]).geometry.union_all()
    lattice = make_lattice(province, cfg)
    cx, cy = lattice.centres()
    if not np.allclose(np.column_stack([cx[ref.cell_id], cy[ref.cell_id]]), ref.cell_xy):
        raise RuntimeError("the reference instance's cell ids are not lattice ids of the configured grid")
    grid = gpd.read_file(cfg.path(out.grid), layer=GRID_LAYER, columns=["cell_id", "is_demand"], ignore_geometry=True)
    grid_ids = grid["cell_id"].to_numpy()
    demand_ids = grid_ids[grid["is_demand"].astype(bool).to_numpy()]
    x, y = ev.geometry.x.to_numpy(), ev.geometry.y.to_numpy()
    cell, inside = lattice.locate(x, y)
    cell = np.where(inside, cell, -1)
    val = (ev["split"] == cfg.phase6.phase6c.validation.split).to_numpy()
    base = {"event_id": ev["event_id"].to_numpy(), "year": ev["year"].to_numpy(), "x": x, "y": y, "cell_id": cell,
            "district": a["event_district"], "in_grid": np.isin(cell, grid_ids),
            "in_demand": np.isin(cell, demand_ids), "in_province": shapely.contains_xy(province, x, y)}
    groups = {s.name: np.isin(a["event_district"], list(s.districts)) for s in cfg.region.sub_regions}
    groups[PROVINCE] = base["in_province"]
    return {"events": base, "validation": val, "groups": groups, "province": province,
            "districts": a["districts"]}


def instance_events(ev: dict, group: str, inst) -> dict:
    """The group's validation events mapped to the instance's demand cells; excluded events counted by reason."""
    e = ev["events"]
    sel = np.flatnonzero(ev["validation"] & ev["groups"][group])
    pos = {int(c): k for k, c in enumerate(inst.cell_id)}
    rows, reasons = [], {"outside_grid": 0, "non_demand_cell": 0, "demand_cell_of_another_sub_region": 0}
    used = []
    for k in sel:
        c = int(e["cell_id"][k])
        if not e["in_grid"][k]:
            reasons["outside_grid"] += 1
        elif not e["in_demand"][k]:
            reasons["non_demand_cell"] += 1
        elif c not in pos:
            reasons["demand_cell_of_another_sub_region"] += 1
        else:
            rows.append(pos[c])
            used.append(k)
    return {"rows": np.array(rows, dtype=np.int64), "event_index": np.array(used, dtype=np.int64),
            "n_in_group": int(sel.size), "n_used": len(rows), "excluded": reasons,
            "n_distinct_cells": int(np.unique(rows).size) if rows else 0}


def validation_metrics(t_ev: np.ndarray, A_ev: np.ndarray, threshold: float) -> dict:
    if t_ev.size == 0:
        return dict.fromkeys(METRICS)
    return {"mean_t": float(t_ev.mean()), "median_t": float(np.median(t_ev)),
            "share_within_threshold": float((t_ev <= threshold).mean()), "mean_A": float(A_ev.mean())}


def select(archive: list[dict], how: str) -> dict:
    """The archive point with the minimum f1 (ties: lower f2) or minimum f2 (ties: lower f1)."""
    a, b = SELECTIONS[how]
    return min(archive, key=lambda r: (r[a], r[b]))


# ---------------------------------------------------------------- validation of every run


def validate_runs(cfg, ev: dict) -> tuple[list[dict], dict, dict]:
    """One row per complete run x selection (deterministic runs: the same solution under both selections), the
    per-event t of each (key: scenario, arm, algorithm, seed, selection) and the event mapping per scenario."""
    from wfo.experiments import make_all
    from wfo.experiments.phase5 import _context
    from wfo.model.problem import EvaluationCounter, Problem, problem_params

    runs_dir = cfg.path(cfg.paths.outputs.phase6_runs)
    T = cfg.scenarios.model.coverage_threshold_min
    specs = [s for s in make_all.build_specs(cfg, runs_dir) if not s["blocked"] and not s["not_defined"]]
    problems, mapping, rows, per_event, missing = {}, {}, [], {}, []
    for s in specs:
        sc = s["instance"]
        if make_all.status(s, None) != make_all.COMPLETE:
            missing.append(s["out"])
            continue
        if sc not in problems:
            _, inst = _context(str(cfg.config_dir), sc)
            problems[sc] = Problem(inst, problem_params(cfg, sc), counter=EvaluationCounter(), name=sc)
            sub, _ = _level(cfg, sc)
            mapping[sc] = instance_events(ev, sub, inst)
        problem, m = problems[sc], mapping[sc]
        rec = json.loads(Path(s["out"]).read_text(encoding="utf-8"))
        sub, level = _level(cfg, sc)
        det = s["algorithm"] in DETERMINISTIC_METHODS
        sol = {}
        for how in SELECTIONS:
            sol[how] = rec["archive"][0] if det else select(rec["archive"], how)
        cache = {}
        for how, point in sol.items():
            key = json.dumps(point["selection"], sort_keys=True)
            if key not in cache:
                sel = point["selection"]
                t, A = problem.cell_response(sel[HELI], sel[ENGINE], sel[TOWER])
                cache[key] = (t[m["rows"]], A[m["rows"]])
            t_ev, A_ev = cache[key]
            per_event[(sc, s["arm"], s["algorithm"], s["seed"], how)] = t_ev
            rows.append({"instance": risk_scenario(sc), "scenario": sc, "w": "uniform" if sc.endswith(UW) else "risk",
                         "sub_region": sub, "level": level, "arm": s["arm"], "algorithm": s["algorithm"],
                         "seed": s["seed"], "selection": how, "f1": point["f1"], "f2": point["f2"],
                         "n_events": int(m["n_used"]), **validation_metrics(t_ev, A_ev, T)})
    if missing:
        raise RuntimeError(f"{len(missing)} runs of the design are not complete, e.g. {missing[:3]}")
    return rows, per_event, mapping


def _q(v, q):
    v = [x for x in v if x is not None]
    return float(np.quantile(v, q)) if v else None


def _arm_label(r: dict) -> str:
    return f"{r['arm']}_uniform_w" if r["w"] == "uniform" and r["arm"] == "greedy" else r["arm"]


def validation_table(cfg, rows: list[dict]) -> list[dict]:
    """Long table on the 12 Phase 6 instances: per instance x arm x algorithm x selection x metric the median and
    IQR over seeds, greedy's and the existing layout's values and the differences (arm median - reference)."""
    names = [i.name for i in cfg.phase6.instances]
    ref = {}
    for r in rows:
        if r["w"] == "risk" and r["algorithm"] in DETERMINISTIC_METHODS:
            ref[(r["instance"], r["algorithm"], r["selection"])] = r
    groups: dict = {}
    for r in rows:
        if r["instance"] in names:
            groups.setdefault((r["instance"], _arm_label(r), r["algorithm"], r["selection"]), []).append(r)
    out = []
    for (inst, arm, alg, how), rs in groups.items():
        g, e = ref.get((inst, "greedy", how)), ref.get((inst, "existing_anchored", how))
        for m in METRICS:
            v = [r[m] for r in rs]
            med = _q(v, 0.5)
            row = {"instance": inst, "sub_region": rs[0]["sub_region"], "level": rs[0]["level"], "arm": arm,
                   "algorithm": alg, "selection": how, "metric": m, "n_runs": len(rs), "n_events": rs[0]["n_events"],
                   "median": med, "q25": _q(v, 0.25), "q75": _q(v, 0.75),
                   "greedy": g[m] if g else None, "existing": e[m] if e else None}
            row["diff_vs_greedy"] = None if g is None or med is None else med - g[m]
            row["diff_vs_existing"] = None if e is None or med is None else med - e[m]
            out.append(row)
    return out


# ---------------------------------------------------------------- tests


def holm(p: list[float | None]) -> list[float | None]:
    """Holm-adjusted p-values (None stays None and is left out of the family)."""
    idx = [k for k, v in enumerate(p) if v is not None]
    order = sorted(idx, key=lambda k: p[k])
    m, out, run = len(order), [None] * len(p), 0.0
    for rank, k in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[k]))
        out[k] = run
    return out


def a12(x, y) -> float:
    """Vargha-Delaney A12 = P(X > Y) + 0.5 P(X = Y)."""
    x, y = np.asarray(x, dtype=float)[:, None], np.asarray(y, dtype=float)[None, :]
    return float(((x > y).sum() + 0.5 * (x == y).sum()) / (x.size * y.size))


def _wilcoxon(d: np.ndarray, pc) -> dict:
    from scipy.stats import wilcoxon

    nz = d[d != 0]
    out = {"n_events": int(d.size), "n_nonzero": int(nz.size), "n_zero": int(d.size - nz.size),
           "n_nsga2_faster": int((d < 0).sum()), "n_existing_faster": int((d > 0).sum()),
           "median_diff_min": float(np.median(d)) if d.size else None,
           "mean_diff_min": float(d.mean()) if d.size else None, "statistic": None, "p": None, "significant": None}
    if nz.size:
        res = wilcoxon(d, zero_method=pc.zero_method, alternative=pc.alternative)
        out |= {"statistic": float(res.statistic), "p": float(res.pvalue), "significant": bool(res.pvalue < pc.alpha)}
    return out


def median_run(rows: list[dict]) -> dict:
    """Pre-registered median run: ascending validation mean t, ties by lower seed; the lower median."""
    rs = sorted(rows, key=lambda r: (r["mean_t"], r["seed"]))
    return rs[(len(rs) - 1) // 2]


def paired_test(cfg, rows: list[dict], per_event: dict) -> dict:
    pc = cfg.phase6.phase6c.validation.paired
    insts = [i.name for i in cfg.phase6.instances if i.level == pc.level]
    per, pooled = {}, []
    for inst in insts:
        cand = [r for r in rows if r["scenario"] == inst and r["arm"] == pc.arm and r["algorithm"] == pc.algorithm
                and r["selection"] == "min_f1"]
        mr = median_run(cand)
        t_alg = per_event[(inst, pc.arm, pc.algorithm, mr["seed"], "min_f1")]
        t_ex = per_event[(inst, pc.against, "existing_anchored", None, "min_f1")]
        d = t_alg - t_ex
        pooled.append(d)
        per[inst] = {"median_run_seed": mr["seed"], "median_run_mean_t": mr["mean_t"], **_wilcoxon(d, pc)}
    return {"design": dataclasses.asdict(pc), "difference": "t(NSGA-II median run) - t(existing layout), per event [min]",
            "per_instance": per, "pooled": _wilcoxon(np.concatenate(pooled), pc),
            "note": "per-instance n is small (one sub-region's 2022-2025 events)"}


def uniform_w_test(cfg, rows: list[dict]) -> list[dict]:
    from scipy.stats import mannwhitneyu

    uc = cfg.phase6.phase6c.validation.uniform_w
    out = []
    for ic in cfg.phase6.instances:
        def vals(arm, sc, metric):
            return [r[metric] for r in rows if r["scenario"] == sc and r["arm"] == arm and r["algorithm"] == uc.algorithm
                    and r["selection"] == uc.selection]
        x, y = vals(uc.against_arm, ic.name, uc.metric), vals(uc.arm, ic.name + UW, uc.metric)
        row = {"instance": ic.name, "sub_region": ic.sub_region, "level": ic.level, "n_risk": len(x),
               "n_uniform": len(y), "n_events": next((r["n_events"] for r in rows if r["scenario"] == ic.name), None)}
        for m in METRICS:
            xr, yr = vals(uc.against_arm, ic.name, m), vals(uc.arm, ic.name + UW, m)
            row |= {f"risk_{m}_median": _q(xr, 0.5), f"uniform_{m}_median": _q(yr, 0.5)}
        row |= {"risk_mean_t_q25": _q(x, 0.25), "risk_mean_t_q75": _q(x, 0.75), "uniform_mean_t_q25": _q(y, 0.25),
                "uniform_mean_t_q75": _q(y, 0.75),
                "median_diff_risk_minus_uniform": _q(x, 0.5) - _q(y, 0.5), "A12_risk_vs_uniform": a12(x, y)}
        if len(set(x) | set(y)) == 1:
            row |= {"U": None, "p": None, "note": "all values equal"}
        else:
            res = mannwhitneyu(x, y, alternative=uc.alternative)
            row |= {"U": float(res.statistic), "p": float(res.pvalue), "note": ""}
        out.append(row)
    adj = holm([r["p"] for r in out])
    for r, p in zip(out, adj):
        r["p_holm"] = p
        r["significant"] = None if p is None else bool(p < uc.alpha)
    return out


# ---------------------------------------------------------------- existing layout and scale case


def existing_table(cfg, rows: list[dict]) -> list[dict]:
    """Per base and high instance: existing layout vs greedy and vs the medians of the main arms (best f1 / best f2
    in-sample; validation metrics of the selected solutions). diff = comparator - existing; pct = 100 diff / existing."""
    from wfo.experiments.phase6b import sanity_table

    main = cfg.phase6.arms["main"].algorithms
    sanity = {(r["instance"], r["arm"], r["algorithm"]): r for r in sanity_table(cfg)}
    by = {}
    for r in rows:
        if r["w"] == "risk":
            by.setdefault((r["instance"], r["algorithm"], r["arm"], r["selection"]), []).append(r)
    out = []
    for ic in cfg.phase6.instances:
        ex = by.get((ic.name, "existing_anchored", "existing", "min_f1"))
        if not ex:
            continue
        ex = ex[0]
        g = by[(ic.name, "greedy", "greedy", "min_f1")][0]

        def add(comparator, metric, basis, value, existing):
            d = None if value is None else value - existing
            out.append({"instance": ic.name, "sub_region": ic.sub_region, "level": ic.level, "comparator": comparator,
                        "metric": metric, "basis": basis, "existing": existing, "comparator_value": value,
                        "diff": d, "pct": None if d is None else 100.0 * d / existing})

        for obj in ("f1", "f2"):
            add("greedy", obj, "in-sample (training w), single solution", g[obj], ex[obj])
            for alg in main:
                add(alg, obj, f"in-sample, median over runs of the archive's best {obj}",
                    sanity[(ic.name, "main", alg)][f"{obj}_min_median"], ex[obj])
        for m in METRICS:
            add("greedy", f"val_{m}", "validation, single solution", g[m], ex[m])
            for alg in main:
                for how in SELECTIONS:
                    add(alg, f"val_{m}", f"validation, median over runs of the {how} solution",
                        _q([r[m] for r in by[(ic.name, alg, "main", how)]], 0.5), ex[m])
    return out


def scale_table(cfg, rows: list[dict]) -> list[dict]:
    from wfo.experiments.phase6b import sanity_table

    inst = list(cfg.phase6.arm_instances("scale"))
    sanity = sanity_table(cfg, arms=["greedy", *SCALE_ARMS], instances=inst)
    out = []
    for s in sanity:
        r = {k: v for k, v in s.items() if k != "wall_time_s_median"}
        rs = [x for x in rows if x["scenario"] == s["instance"] and x["arm"] == s["arm"] and x["algorithm"] == s["algorithm"]]
        for how in SELECTIONS:
            for m in METRICS:
                r[f"val_{m}_{how}_median"] = _q([x[m] for x in rs if x["selection"] == how], 0.5)
        r["n_events"] = rs[0]["n_events"] if rs else None
        r["descriptive_only"] = True
        out.append(r)
    return out


# ---------------------------------------------------------------- report


def cmd_report(cfg, args) -> int:
    from wfo.viz import phase6c as viz

    out = cfg.paths.outputs
    ev = validation_events(cfg)
    rows, per_event, mapping = validate_runs(cfg, ev)
    _write_csv(cfg.path(out.phase6c_validation_runs), rows)
    vt = validation_table(cfg, rows)
    _write_csv(cfg.path(out.phase6c_validation), vt)
    ext = existing_table(cfg, rows)
    _write_csv(cfg.path(out.phase6c_existing), ext)
    uw = uniform_w_test(cfg, rows)
    _write_csv(cfg.path(out.phase6c_uniform_w), uw)
    sc = scale_table(cfg, rows)
    _write_csv(cfg.path(out.phase6c_scale), sc)
    paired = paired_test(cfg, rows, per_event)

    events = {}
    for scn, m in mapping.items():
        if scn.endswith(UW):
            continue
        sub, _ = _level(cfg, scn)
        events.setdefault(sub, {"n_validation_events_in_group": m["n_in_group"], "n_used": m["n_used"],
                                "n_distinct_cells": m["n_distinct_cells"], "excluded": m["excluded"],
                                "instances": []})["instances"].append(scn)
    figs = {"validation": cfg.rel(cfg.path(out.phase6c_fig_validation)),
            "uniform_w": cfg.rel(cfg.path(out.phase6c_fig_uniform_w)), "maps": []}
    viz.validation_boxes(cfg, rows, cfg.path(out.phase6c_fig_validation))
    viz.uniform_w_figure(cfg, rows, uw, cfg.path(out.phase6c_fig_uniform_w))
    for inst, p in paired["per_instance"].items():
        path = cfg.path(out.phase6c_fig_map.format(instance=inst))
        viz.layout_map(cfg, inst, p["median_run_seed"], ev, mapping[inst], path)
        figs["maps"].append(cfg.rel(path))
    _summary(cfg, "report", {
        "events": events, "threshold_min": cfg.scenarios.model.coverage_threshold_min,
        "runs_validated": len({(r["scenario"], r["arm"], r["algorithm"], r["seed"]) for r in rows}),
        "tables": {k: cfg.rel(cfg.path(getattr(out, k))) for k in
                   ("phase6c_validation", "phase6c_validation_runs", "phase6c_existing", "phase6c_uniform_w",
                    "phase6c_scale")},
        "paired": paired, "uniform_w": uw, "scale_case": {"rows": sc, "note": "DESCRIPTIVE ONLY: mugla_ref was used "
                                                                             "to set B (Phase 5b); not part of any test"},
        "figures": figs})
    print(json.dumps(_to_builtin({"events": events, "paired": paired}), indent=1)[:4000])
    for r in uw:
        print(f"{r['instance']:<8} risk {r['risk_mean_t_median']:.3f} uniform {r['uniform_mean_t_median']:.3f} "
              f"p {r['p']} p_holm {r['p_holm']} A12 {r['A12_risk_vs_uniform']:.3f}")
    return 0


# ---------------------------------------------------------------- timing


def machine_info() -> dict:
    import numpy
    import pymoo
    import scipy

    info = {"os": platform.platform(), "python": platform.python_version(), "numpy": numpy.__version__,
            "scipy": scipy.__version__, "pymoo": pymoo.__version__, "logical_cpus": None, "physical_cores": None,
            "cpu": platform.processor(), "ram_gb": None}
    import os

    info["logical_cpus"] = os.cpu_count()
    if sys.platform == "win32":
        import ctypes
        import subprocess
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                info["cpu"] = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        ms = MemoryStatus()
        ms.dwLength = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            info["ram_gb"] = round(ms.ullTotalPhys / 2**30, 1)
        try:
            res = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum"],
                                 capture_output=True, text=True, timeout=60)
            info["physical_cores"] = int(res.stdout.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    try:
        from threadpoolctl import threadpool_info

        info["thread_pools"] = [{k: p.get(k) for k in ("user_api", "internal_api", "num_threads")}
                                for p in threadpool_info()]
    except ImportError:
        info["thread_pools"] = None
    return info


def cmd_timing(cfg, args) -> int:
    from wfo.algorithms.runner import run
    from wfo.experiments import make_all
    from wfo.experiments.phase5 import _context

    tc = cfg.phase6.phase6c.timing
    B = cfg.scenarios.experiment.budget_evaluations
    runs_dir = cfg.path(cfg.paths.outputs.phase6c_timing_runs)
    p6_runs = cfg.path(cfg.paths.outputs.phase6_runs)
    machine = machine_info()
    rows = []
    for inst_name in tc.instances:
        _, inst = _context(str(cfg.config_dir), inst_name)
        g = json.loads(make_all.greedy_file(p6_runs, inst_name).read_text(encoding="utf-8"))["run_info"]["result"]
        for method in tc.methods:
            for seed in tc.seeds:
                det = method in DETERMINISTIC_METHODS
                t0 = time.perf_counter()
                rec = run(method, inst, inst_name, seed, None if det else B, cfg,
                          reference_points=None if det else {"greedy": [g["f1"], g["f2"]]},
                          snapshot_at=() if det else list(cfg.phase6.snapshot_at))
                wall = time.perf_counter() - t0
                path = runs_dir / inst_name / f"{method}__seed{seed}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(rec), encoding="utf-8")
                rows.append({"instance": inst_name, "method": method, "seed": seed, "wall_time_s": wall,
                             "runner_wall_time_s": rec["wall_time_s"], "evaluations": rec["evaluations"],
                             "demand_cells": inst.n_cells, "n_var": inst.n_heli + inst.n_engine + inst.n_tower})
                log.info("timing %s %s seed %d: %.1f s", inst_name, method, seed, wall)
    table = []
    for inst_name in tc.instances:
        for method in tc.methods:
            rs = [r for r in rows if r["instance"] == inst_name and r["method"] == method]
            w = [r["wall_time_s"] for r in rs]
            table.append({"instance": inst_name, "method": method, "runs": len(rs), "wall_time_s_median": float(np.median(w)),
                          "wall_time_s_min": min(w), "wall_time_s_max": max(w),
                          "evaluations": rs[0]["evaluations"], "demand_cells": rs[0]["demand_cells"],
                          "n_var": rs[0]["n_var"], "seeds": " ".join(str(r["seed"]) for r in rs)})
    _write_csv(cfg.path(cfg.paths.outputs.phase6c_timing), table)
    _summary(cfg, "timing", {"machine": machine, "workers": 1, "rows": table, "runs": rows,
                             "note": "sequential: one run at a time in one process, started with no other "
                                     "experiment running; instance loading excluded; numpy's BLAS thread pool "
                                     "left at its default (thread_pools); greedy is deterministic (the seed is "
                                     "ignored); timing runs are not used elsewhere"})
    for r in table:
        print(f"{r['instance']:<10} {r['method']:<14} median {r['wall_time_s_median']:.2f} s "
              f"({r['wall_time_s_min']:.2f}-{r['wall_time_s_max']:.2f})")
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase6c", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("uniform-instances")
    p.add_argument("--check", action="store_true", help="recompute from the existing files; write nothing")
    p.add_argument("--write-config", action="store_true", help="write the bounds into scenarios.yaml")
    sub.add_parser("run").add_argument("--jobs", type=int, default=1)
    sub.add_parser("report")
    sub.add_parser("timing")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    cmd = {"uniform-instances": cmd_uniform_instances, "run": cmd_run, "report": cmd_report, "timing": cmd_timing}
    return cmd[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
