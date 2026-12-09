"""Phase 6d: one-parameter sensitivity analyses on the 4 base instances (descriptive; no tests).

    python -m wfo.experiments.phase6d prepare      reproduce the main inputs (checks), build the changed inputs,
                                                   greedy / existing layout, normalisation bounds and gates per
                                                   scenario and instance; grid 2 km: cost estimate only
    python -m wfo.experiments.phase6d run --jobs N every runnable scenario x instance x method x seed (resumable)
    python -m wfo.experiments.phase6d report       rankings, gains over the existing layout, Jaccard, regret, figure

Design pre-registered in configs/phase6.yaml (phase6d) and docs/decisions.md (2026-12-10, Phase 6d) before any
computation. Each scenario changes one parameter of the main setting:

* matrices - T_h = setup + distance / speed, recomputed from the reference instance's coordinates;
* rebuild  - T_a recomputed on the cached road network with another speed column (same graph and candidates);
* weights  - w recomputed on the same grid from the same training events (or detections), then sliced and
             renormalised per sub-region (as the Phase 6 instances);
* rerun    - a model parameter (slope cap, delta_none), same instance;
* reevaluate - threshold T: only threshold metrics change; the main Phase 6 runs are re-evaluated, nothing is rerun;
* rebuild_all - grid 2 km: cost estimate only.

Every rebuilt input is first recomputed with the main setting and must reproduce the main instance (prepare checks).
Run files: results/runs/phase6d/<scenario>/<instance>/<method>[__seed<k>].json (not committed).
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import json
import logging
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from wfo.config import default_config_dir, load_all
from wfo.experiments.phase5 import _update_summary
from wfo.experiments.phase6a import _to_builtin
from wfo.model.problem import ENGINE, HELI, TOWER, TYPES

log = logging.getLogger(__name__)

MAIN = "main"                       # reference row: the Phase 6 runs (20 seeds) of the main setting
INSTANCE_KINDS = ("matrices", "rebuild", "weights")   # scenarios with their own instance files
REPRO_ATOL = {"w": 1e-12, "T_h": 1e-9, "T_a": 1e-9}   # reproduction checks (float noise only)
RANK_ALGS = ("ga", "pso", "nsga2", "random_search")
COMPLETE = "complete"


def _summary(cfg, key: str, value) -> None:
    _update_summary(cfg, key, _to_builtin(value), cfg.paths.outputs.phase6d_summary)


def _read_summary(cfg) -> dict:
    path = cfg.path(cfg.paths.outputs.phase6d_summary)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_csv(path: Path, rows: list[dict]) -> None:
    from wfo.experiments.phase6c import _write_csv as w

    w(path, rows)


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- scenario model


def scenario_cfg(cfg, name: str):
    """The project config with the scenario's model parameter changed (rerun / reevaluate kinds); else cfg."""
    if name == MAIN:
        return cfg
    sc = cfg.phase6.phase6d.scenarios[name]
    m = cfg.scenarios.model
    if sc.parameter == "slope_cap_deg":
        m = dataclasses.replace(m, burned_area=dataclasses.replace(m.burned_area, slope_cap_deg=sc.value))
    elif sc.parameter == "delta_none_min":
        m = dataclasses.replace(m, detection_delay_min=dataclasses.replace(m.detection_delay_min,
                                                                            without_tower=float(sc.value)))
    elif sc.parameter == "threshold_min":
        m = dataclasses.replace(m, coverage_threshold_min=float(sc.value))
    else:
        return cfg
    return dataclasses.replace(cfg, scenarios=dataclasses.replace(cfg.scenarios, model=m))


def runnable(cfg) -> list[str]:
    return [n for n, s in cfg.phase6.phase6d.scenarios.items() if s.run and s.kind != "reevaluate"]


# ---------------------------------------------------------------- province-level inputs


def _reference(cfg):
    from wfo.model.instance import load_instance

    return load_instance(cfg.path(cfg.scenarios.scenarios[cfg.phase6.construction.reference_scenario].instance))


def _province(cfg):
    import geopandas as gpd

    from wfo.data.boundary import PROVINCE_LAYER

    return gpd.read_file(cfg.path(cfg.paths.outputs.admin), layer=PROVINCE_LAYER).to_crs(cfg.region.crs).geometry.union_all()


def weight_inputs(cfg, ref) -> dict:
    """Training events and detections, and the grid attributes of the reference instance's cells."""
    import geopandas as gpd

    from wfo.grid.build import GRID_LAYER

    out = cfg.paths.outputs
    grid = gpd.read_file(cfg.path(out.grid), layer=GRID_LAYER, ignore_geometry=True,
                         columns=["cell_id", "is_demand", "slope_mean", "slope_max", "veg_score"]).set_index("cell_id")
    g = grid.loc[ref.cell_id]
    if not g["is_demand"].astype(bool).all() or int(grid["is_demand"].astype(bool).sum()) != ref.n_cells:
        raise RuntimeError("the reference instance's cells are not exactly the grid's demand cells")
    ev = gpd.read_file(cfg.path(out.firms_events), layer="events").to_crs(cfg.region.crs)
    det = gpd.read_file(cfg.path(out.firms_filtered), layer="firms").to_crs(cfg.region.crs)
    ev, det = ev[ev["split"] == "train"], det[det["split"] == "train"]
    return {"events": np.column_stack([ev.geometry.x, ev.geometry.y]),
            "detections": np.column_stack([det.geometry.x, det.geometry.y]),
            "slope_mean": g["slope_mean"].to_numpy(float), "slope_max": g["slope_max"].to_numpy(float),
            "veg": g["veg_score"].to_numpy(float)}


def province_w(cfg, ref, inp: dict, form=None, h=None, eps=None, unit=None) -> np.ndarray:
    """w over the reference instance's cells (= the demand cells) with the given settings (None = config)."""
    from wfo.grid.risk import density_background_weights, kde_gaussian, risk_weights

    r = cfg.risk
    form = form or r.weights.form
    h = h or r.density.kde_bandwidth_m
    eps = r.weights.background_share if eps is None else eps
    unit = unit or r.density.unit
    pts = inp["events"] if unit == "events" else inp["detections"]
    x, y = ref.cell_xy[:, 0], ref.cell_xy[:, 1]
    d = kde_gaussian(pts[:, 0], pts[:, 1], x, y, h)
    demand = np.ones(ref.n_cells, dtype=bool)
    if form == "density_background":
        return density_background_weights(d, demand, eps)
    wc = r.weights
    slope = inp["slope_mean"] if wc.slope_stat == "mean" else inp["slope_max"]
    w, _ = risk_weights(d, slope, inp["veg"], demand, wc.fire_density, wc.slope, wc.vegetation)
    return w


def province_T_h(cfg, ref, speed_kmh: float) -> np.ndarray:
    from wfo.candidates import travel

    return travel.heli_minutes(ref.cell_xy, ref.heli_xy, cfg.resources.helicopter.setup_min, speed_kmh)


def province_T_a(cfg, ref, condition: str) -> np.ndarray:
    """T_a on the cached road network with the speed column ``condition`` (same graph, same candidates)."""
    import geopandas as gpd
    import pandas as pd

    from wfo.candidates import roads, travel

    ec = dataclasses.replace(cfg.resources.engine, speed_condition=condition)
    nodes, edges, _ = roads.load_graph(cfg, _province(cfg), offline=True)
    edges = roads.classify_edges(edges, ec)
    edges["minutes"] = roads.edge_minutes(edges["length"], edges["speed_kmh"])
    graph = roads.routing_graph(nodes, edges)
    eng = gpd.read_file(cfg.path(cfg.paths.outputs.candidates), layer="engine")
    if not np.array_equal(eng["id"].to_numpy(), ref.engine_id):
        raise RuntimeError("candidates.gpkg engine ids do not match the reference instance")
    index = pd.Series(np.arange(graph.n), index=graph.node_id)
    cand_nodes = index.reindex(eng["node"].to_numpy(np.int64)).to_numpy()
    if np.isnan(cand_nodes.astype(float)).any():
        raise RuntimeError("an engine candidate node is not in the routing graph")
    ge = roads.graph_edges(graph, edges)
    rv = travel.road_vertices(graph.xy, ge["start"].to_numpy(), ge["minutes"].to_numpy(), ge.geometry.to_numpy())
    snap = travel.snap_cells(ref.cell_xy, rv)
    return travel.engine_minutes(graph.minutes, cand_nodes.astype(np.int64), snap, ec.offroad_speed_kmh, ec.setup_min)


def province_change(cfg, ref, name: str, inp: dict | None) -> dict:
    """The changed reference arrays of a scenario with its own instance files."""
    sc = cfg.phase6.phase6d.scenarios[name]
    if sc.parameter == "helicopter_speed_kmh":
        return {"T_h": province_T_h(cfg, ref, float(sc.value))}
    if sc.parameter == "engine_speed_condition":
        return {"T_a": province_T_a(cfg, ref, sc.value)}
    kw = {"kde_bandwidth_m": {"h": sc.value}, "background_share": {"eps": sc.value}, "weights_form": {"form": sc.value},
          "density_unit": {"unit": sc.value}}[sc.parameter]
    return {"w": province_w(cfg, ref, inp, **kw)}


def reproduce_main(cfg, ref, inp: dict) -> dict:
    """Recompute w, T_h and T_a with the main settings; each must match the reference instance."""
    out = {}
    for key, arr in (("w", province_w(cfg, ref, inp)),
                     ("T_h", province_T_h(cfg, ref, cfg.resources.helicopter.speed_kmh)),
                     ("T_a", province_T_a(cfg, ref, cfg.resources.engine.speed_condition))):
        diff = float(np.max(np.abs(arr - getattr(ref, key))))
        out[key] = {"max_abs_diff": diff, "ok": diff <= REPRO_ATOL[key]}
    return out


def sub_instance(sub, ref, change: dict, name: str):
    """The sub-region instance with the changed arrays sliced from the reference (w renormalised)."""
    from wfo.model.instance import Instance

    rows = np.searchsorted(ref.cell_id, sub.cell_id) if np.all(np.diff(ref.cell_id) > 0) else \
        np.array([np.flatnonzero(ref.cell_id == c)[0] for c in sub.cell_id])
    if not np.array_equal(ref.cell_id[rows], sub.cell_id):
        raise RuntimeError("sub-region cells not found in the reference instance")
    col = {t: np.array([np.flatnonzero(getattr(ref, f"{t}_id") == i)[0] for i in getattr(sub, f"{t}_id")])
           for t in (HELI, ENGINE)}
    kw = {f.name: getattr(sub, f.name) for f in dataclasses.fields(sub)}
    if "w" in change:
        w = change["w"][rows]
        kw["w"] = w / w.sum()
    if "T_h" in change:
        kw["T_h"] = change["T_h"][np.ix_(rows, col[HELI])]
    if "T_a" in change:
        kw["T_a"] = change["T_a"][np.ix_(rows, col[ENGINE])]
    kw["meta"] = {**sub.meta, "name": name, "phase6d_scenario": name.split("__")[0],
                  "source": f"{sub.meta['name']} with {sorted(change)} from the Phase 6d scenario"}
    return Instance(**kw)


def instance_file(cfg, scenario: str, instance: str) -> Path:
    """Instance file of a scenario-instance (the Phase 6 file where the scenario changes no input)."""
    base = cfg.path(cfg.scenarios.scenarios[instance].instance)
    if scenario != MAIN and cfg.phase6.phase6d.scenarios[scenario].kind in INSTANCE_KINDS:
        return cfg.path(cfg.paths.outputs.phase6d_instances) / scenario / base.name
    return base


# ---------------------------------------------------------------- prepare


def grid_2km_estimate(cfg, prepare_s_per_instance: float | None) -> dict:
    """Cost of the grid 2 km scenario from recorded times only (no rebuild). Unrecorded steps are marked so."""
    p3 = json.loads(cfg.path(cfg.paths.outputs.phase3_summary).read_text(encoding="utf-8"))["summary"]["timings_s"]
    timing = _read_summary_c(cfg).get("timing", {}).get("rows", [])
    seq = {(r["instance"], r["method"]): r["wall_time_s_median"] for r in timing}
    d6 = cfg.phase6.phase6d
    # sequential seconds per run at 1 km on the largest timed sub-region instance (upper bound for a 2 km run)
    per_run = {a: seq.get(("R4_high", a)) for a in d6.algorithms}
    runs_s = None if None in per_run.values() else len(d6.instances) * len(d6.seeds) * sum(per_run.values())
    return {
        "steps": [
            "config-directory variant with region grid.cell_size_m = 2000 and every derived output path redirected, "
            "so no 1 km file is overwritten",
            "Phase 2 grid on the 2 km lattice (CORINE aggregation, slope, KDE w, demand cells)",
            "Phase 3 candidates and matrices: helibase rule candidates are cells and change; engine nodes and tower "
            "peaks keep their sites; viewsheds re-aggregated to 2 km cells; T_h, T_a",
            "Phase 6 sub-region instances (cells reassigned by centroid; K_a = round(30 x share of w) may change; "
            "c recomputed), reference sets, gates",
            f"{len(d6.instances) * (len(d6.algorithms) * len(d6.seeds) + len(d6.deterministic))} runs",
            "validation events mapped to 2 km cells: the pre-registered 'mapping unchanged' cannot hold",
        ],
        "compute_s": {
            "phase2_grid": "not recorded (Phase 2 build time was not logged)",
            "phase3_candidates_matrices_1km": p3["total"],
            "phase3_viewsheds_1km": p3["viewsheds"],
            "prepare_per_instance_1km_measured": prepare_s_per_instance,
            "runs_upper_bound_sequential": runs_s,
            "runs_basis": "sequential medians (Phase 6c timing) on R4_high at 1 km, the largest timed sub-region; "
                          "a 2 km instance has about a quarter of the cells, so runs should be faster",
        },
        "code_effort": "a config-directory variant of the Phase 2, 3 and 6 builders with redirected outputs and a "
                       "check that the 1 km files stay untouched; this is the main cost, not computing",
        "comparability": "the helibase candidate set differs from the 1 km instances, so Jaccard and regret against "
                         "the main solution are not defined for helibases; rankings, gains over the existing layout "
                         "and validation stay comparable, with the event mapping changed",
    }


def _read_summary_c(cfg) -> dict:
    p = cfg.path(cfg.paths.outputs.phase6c_summary)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def cmd_prepare(cfg, args) -> int:
    from wfo.algorithms import baselines
    from wfo.algorithms.normalisation import existing_defined, reference_bounds
    from wfo.experiments.phase6b import instance_gates
    from wfo.model.instance import load_instance, save_instance
    from wfo.model.problem import EvaluationCounter, Problem, problem_params

    d6, c6 = cfg.phase6.phase6d, cfg.phase6.construction
    ref = _reference(cfg)
    inp = weight_inputs(cfg, ref)
    checks = reproduce_main(cfg, ref, inp)
    log.info("reproduction of the main inputs: %s", checks)
    if not all(c["ok"] for c in checks.values()):
        _summary(cfg, "prepare", {"reproduction": checks, "error": "main inputs not reproduced; nothing built"})
        print("main inputs not reproduced:", checks)
        return 1
    prepared, t_start = {}, time.perf_counter()
    for name in runnable(cfg):
        sc = d6.scenarios[name]
        change = province_change(cfg, ref, name, inp) if sc.kind in INSTANCE_KINDS else {}
        cfg_s = scenario_cfg(cfg, name)
        prepared[name] = {}
        for inst_name in d6.instances:
            path = instance_file(cfg, name, inst_name)
            if change:
                sub = load_instance(cfg.path(cfg.scenarios.scenarios[inst_name].instance))
                inst = sub_instance(sub, ref, change, f"{path.stem}__{name}")
                path.parent.mkdir(parents=True, exist_ok=True)
                save_instance(path, inst)
            inst = load_instance(path)
            params = problem_params(cfg_s, inst_name)
            problem = Problem(inst, params, counter=EvaluationCounter())
            g = baselines.greedy(problem)
            ex = baselines.existing_anchored(problem) if existing_defined(problem) else None
            b = reference_bounds(cfg_s, inst_name, inst, params, n_tower_anchored=c6.normalisation_n_tower_anchored,
                                 tower_anchored_seed=c6.normalisation_tower_anchored_seed)
            row = {"file": cfg.rel(path), "instance_sha256": _sha(path), "c": problem.coverage_min,
                   "greedy_f1": g["f1"], "greedy_f2": g["f2"], "greedy_feasible": g["feasible"],
                   "greedy_evaluations": g["evaluations"], "existing_defined": ex is not None,
                   "existing_f1": ex["f1"] if ex else None, "existing_f2": ex["f2"] if ex else None,
                   "existing_feasible": ex["feasible"] if ex else None,
                   "ideal_f1": b["ideal"][0], "ideal_f2": b["ideal"][1], "nadir_f1": b["nadir"][0],
                   "nadir_f2": b["nadir"][1], "n_feasible_reference": b["n_feasible"],
                   "random_feasible": b["sources"]["random_feasible"],
                   "tower_anchored_feasible": b["sources"].get("tower_anchored_feasible")}
            row["gates"] = instance_gates(cfg, row)
            row["gates_pass"] = all(row["gates"].values())
            prepared[name][inst_name] = row
            log.info("%s %s: c %.4f, greedy feasible %s, feasible reference %d, gates %s", name, inst_name, row["c"],
                     g["feasible"], b["n_feasible"], "pass" if row["gates_pass"] else row["gates"])
    elapsed = time.perf_counter() - t_start
    n_inst = sum(len(r) for r in prepared.values())
    not_run = {n: {"kind": s.kind, "parameter": s.parameter, "value": s.value}
               for n, s in d6.scenarios.items() if not s.run}
    _summary(cfg, "prepare", {"reproduction": checks, "scenarios": prepared, "not_run": not_run,
                              "grid_2km_estimate": grid_2km_estimate(cfg, elapsed / n_inst if n_inst else None),
                              "prepare_s": elapsed,
                              "note": "bounds fixed here, before any Phase 6d run; preprocessing evaluations count "
                                      "toward no budget"})
    failing = [(n, i) for n, r in prepared.items() for i, x in r.items() if not x["gates_pass"]]
    print(f"prepared {len(prepared)} scenarios x {len(d6.instances)} instances; failing gates: {failing or 'none'}")
    return 0


# ---------------------------------------------------------------- runs


def build_specs(cfg) -> list[dict]:
    d6 = cfg.phase6.phase6d
    prep = _read_summary(cfg).get("prepare", {}).get("scenarios")
    if not prep:
        raise RuntimeError("run `python -m wfo.experiments.phase6d prepare` first")
    runs = cfg.path(cfg.paths.outputs.phase6d_runs)
    specs = []
    for name in runnable(cfg):
        for inst in d6.instances:
            p = prep[name][inst]
            if not p["gates_pass"]:
                continue
            base = {"scenario": name, "instance": inst, "config_dir": str(cfg.config_dir), "file": p["file"],
                    "instance_sha256": p["instance_sha256"],
                    "normalisation": [[p["ideal_f1"], p["ideal_f2"]], [p["nadir_f1"], p["nadir_f2"]]]}
            for alg in d6.deterministic:
                if alg == "existing_anchored" and not p["existing_defined"]:
                    continue
                specs.append({**base, "algorithm": alg, "seed": None, "budget": None,
                              "out": str(runs / name / inst / f"{alg}.json")})
            for alg in d6.algorithms:
                for s in d6.seeds:
                    specs.append({**base, "algorithm": alg, "seed": int(s),
                                  "budget": cfg.scenarios.experiment.budget_evaluations,
                                  "out": str(runs / name / inst / f"{alg}__seed{s}.json")})
    return specs


def spec_hash(cfg, spec: dict) -> str:
    alg = spec["algorithm"]
    cfg_s = scenario_cfg(cfg, spec["scenario"])
    payload = {k: spec.get(k) for k in ("scenario", "instance", "algorithm", "seed", "budget", "instance_sha256",
                                        "normalisation", "reference_points")}
    payload |= {"definition": dataclasses.asdict(cfg.phase6.phase6d.scenarios[spec["scenario"]]),
                "model": dataclasses.asdict(cfg_s.scenarios.model),
                "scenario_K": dataclasses.asdict(cfg.scenarios.scenarios[spec["instance"]]),
                "algorithm_config": (dataclasses.asdict(getattr(cfg.algorithms, alg))
                                     if alg in ("ga", "nsga2", "pso") else None),
                "common": dataclasses.asdict(cfg.algorithms.common), "snapshot_at": list(cfg.phase6.snapshot_at),
                "n_weight_vectors": cfg.scenarios.experiment.n_weight_vectors}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:20]


def _status(spec: dict) -> str:
    p = Path(spec["out"])
    if not p.exists():
        return "missing"
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "missing"
    if rec.get("status") != COMPLETE:
        return "missing"
    return COMPLETE if rec.get("spec_hash") == spec["hash"] else "stale"


def run_spec(spec: dict) -> dict:
    from wfo.algorithms.runner import run
    from wfo.experiments.make_all import _metrics
    from wfo.model.instance import load_instance

    cfg = load_all(spec["config_dir"])
    cfg_s = scenario_cfg(cfg, spec["scenario"])
    inst = load_instance(cfg.path(spec["file"]))
    ideal, nadir = spec["normalisation"]
    det = spec["budget"] is None
    rec = run(spec["algorithm"], inst, spec["instance"], spec["seed"] or 0, spec["budget"], cfg_s,
              normalisation=(np.asarray(ideal, float), np.asarray(nadir, float)),
              reference_points=spec.get("reference_points"),
              snapshot_at=() if det else list(cfg.phase6.snapshot_at))
    nm = rec["normalisation"]
    gp = (spec.get("reference_points") or {}).get("greedy")
    rec["metrics"] = {"final": _metrics(rec["archive"], nm["ideal"], nm["nadir"], nm["hv_reference"], gp),
                      "at": {s: _metrics(a, nm["ideal"], nm["nadir"], nm["hv_reference"], gp)
                             for s, a in rec["archive_snapshots"].items()}}
    rec |= {"phase6d_scenario": spec["scenario"], "spec_hash": spec["hash"], "status": COMPLETE}
    out = Path(spec["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, out)
    return {"out": spec["out"], "hv": rec["metrics"]["final"]["hv"]}


def _execute(specs: list[dict], jobs: int) -> list[tuple[dict, str]]:
    failed, t0 = [], time.perf_counter()
    if jobs <= 1:
        for s in specs:
            try:
                run_spec(s)
            except Exception as exc:  # noqa: BLE001
                failed.append((s, repr(exc)))
        return failed
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        futures = {ex.submit(run_spec, s): s for s in specs}
        for i, f in enumerate(as_completed(futures), 1):
            try:
                f.result()
            except Exception as exc:  # noqa: BLE001
                failed.append((futures[f], repr(exc)))
            if i % max(1, len(specs) // 20) == 0 or i == len(specs):
                log.info("%d/%d done (%.0f s)", i, len(specs), time.perf_counter() - t0)
    return failed


def cmd_run(cfg, args) -> int:
    specs = build_specs(cfg)
    counts = {}
    for stage in ("deterministic", "stochastic"):
        todo = []
        for s in specs:
            if (s["budget"] is None) != (stage == "deterministic"):
                continue
            if stage == "stochastic":
                g = json.loads((Path(s["out"]).parent / "greedy.json").read_text(encoding="utf-8"))
                r = g["run_info"]["result"]
                s["reference_points"] = {"greedy": [r["f1"], r["f2"]]}
            s["hash"] = spec_hash(cfg, s)
            st = _status(s)
            if st == "stale" and not args.overwrite_stale:
                raise RuntimeError(f"{s['out']} was produced by another specification; use --overwrite-stale")
            if st != COMPLETE:
                todo.append(s)
        n_cells = {}
        for s in todo:
            n_cells.setdefault(s["file"], np.load(cfg.path(s["file"]))["w"].size)
        todo.sort(key=lambda s: -n_cells[s["file"]])
        log.info("%s: %d to run, %d complete", stage, len(todo), sum(1 for s in specs if (s["budget"] is None) ==
                                                                         (stage == "deterministic")) - len(todo))
        failed = _execute(todo, args.jobs)
        if failed:
            for s, err in failed:
                log.error("FAILED %s %s %s seed %s: %s", s["scenario"], s["instance"], s["algorithm"], s["seed"], err)
            raise RuntimeError(f"{len(failed)} runs failed")
        counts[stage] = len(todo)
    _summary(cfg, "run", {"runs_in_design": len(specs), "runs_executed": counts, "jobs": args.jobs,
                          "runs_dir": cfg.rel(cfg.path(cfg.paths.outputs.phase6d_runs)),
                          "note": "wall times of parallel runs are not reported (decisions.md 2026-12-09, Phase 6c)"})
    return 0


# ---------------------------------------------------------------- report


def _records(cfg, scenario: str, instance: str) -> dict:
    """{algorithm: [records]} of a scenario-instance; MAIN and reevaluate scenarios use the Phase 6 runs."""
    if scenario != MAIN and cfg.phase6.phase6d.scenarios[scenario].kind != "reevaluate":
        root = cfg.path(cfg.paths.outputs.phase6d_runs) / scenario / instance
        out = {}
        for p in sorted(root.glob("*.json")):
            rec = json.loads(p.read_text(encoding="utf-8"))
            if rec.get("status") == COMPLETE:
                out.setdefault(rec["algorithm"], []).append(rec)
        return out
    root = cfg.path(cfg.paths.outputs.phase6_runs)
    out = {}
    for arm, algs in (("main", ("ga", "pso", "nsga2")), ("random", ("random_search",)), ("greedy", ("greedy",)),
                      ("existing", ("existing_anchored",))):
        for alg in algs:
            for p in sorted((root / arm / instance).glob(f"{alg}*.json")):
                out.setdefault(alg, []).append(json.loads(p.read_text(encoding="utf-8")))
    return out


def jaccard(a, b) -> float:
    a, b = set(map(int, a)), set(map(int, b))
    return len(a & b) / len(a | b) if a | b else 1.0


def _pct(new, ref):
    return None if new is None or ref is None else 100.0 * (new - ref) / ref


def analyse(cfg, ev: dict) -> tuple[list[dict], list[dict], dict]:
    from scipy.stats import kendalltau

    from wfo.experiments.phase6c import instance_events, median_run, select, validation_metrics
    from wfo.model.instance import load_instance
    from wfo.model.problem import EvaluationCounter, Problem, problem_params

    d6 = cfg.phase6.phase6d
    scen = [MAIN] + [n for n, s in d6.scenarios.items() if s.run]
    rows, regret, main_sel = [], [], {}
    main_medians = {}
    for name in scen:
        sc = None if name == MAIN else d6.scenarios[name]
        cfg_s = scenario_cfg(cfg, name)
        T = cfg_s.scenarios.model.coverage_threshold_min
        for inst_name in d6.instances:
            ic = next(i for i in cfg.phase6.instances if i.name == inst_name)
            inst = load_instance(instance_file(cfg, name, inst_name))
            problem = Problem(inst, problem_params(cfg_s, inst_name), counter=EvaluationCounter())
            m = instance_events(ev, ic.sub_region, inst)

            def val(sel):
                t, A = problem.cell_response(sel[HELI], sel[ENGINE], sel[TOWER])
                return validation_metrics(t[m["rows"]], A[m["rows"]], T)

            def insample(sel):
                e = problem.evaluate_selection(sel[HELI], sel[ENGINE], sel[TOWER])
                return {"f1": float(e.f1[0]), "f2": float(e.f2[0]), "f2_alt": float(e.f2_alt[0]),
                        "feasible": bool(e.feasible[0])}

            recs = _records(cfg, name, inst_name)
            row = {"scenario": name, "threshold_min": T, "kind": "main" if sc is None else sc.kind,
                   "parameter": None if sc is None else sc.parameter, "value": None if sc is None else sc.value,
                   "instance": inst_name, "n_events": m["n_used"],
                   "seeds": len(recs.get("nsga2", []))}
            hv = {}
            for alg in RANK_ALGS:
                v = [r["metrics"]["final"]["hv"] for r in recs.get(alg, [])]
                hv[alg] = float(np.median(v)) if v else None
                row[f"hv_{alg}"] = hv[alg]
            for alg in ("greedy", "existing_anchored"):
                row[f"hv_{alg}"] = recs[alg][0]["metrics"]["final"]["hv"] if recs.get(alg) else None
            order = sorted(RANK_ALGS, key=lambda a: -hv[a])
            row["ranking"] = " > ".join(order)
            row["nsga2_first"] = order[0] == "nsga2"
            if name == MAIN:
                main_medians[inst_name] = hv
            tau = kendalltau([hv[a] for a in RANK_ALGS], [main_medians[inst_name][a] for a in RANK_ALGS])
            row["kendall_tau_vs_main"] = float(tau.statistic)

            # median-run NSGA-II min-f1 solution (lower median of validation mean t, ties by lower seed)
            cand = []
            for r in recs["nsga2"]:
                p = select(r["archive"], "min_f1")
                cand.append({"seed": r["seed"], "selection": p["selection"], **val(p["selection"])})
            mr = median_run(cand)
            sols = {"nsga2": mr["selection"], "greedy": recs["greedy"][0]["archive"][0]["selection"],
                    "existing": recs["existing_anchored"][0]["archive"][0]["selection"]}
            row["nsga2_median_run_seed"] = mr["seed"]
            res = {k: {**insample(s), **val(s)} for k, s in sols.items()}
            for k, r in res.items():
                for key in ("f1", "f2", "f2_alt", "mean_t", "share_within_threshold"):
                    row[f"{k}_{key}"] = r[key]
            for k in ("greedy", "nsga2"):
                for key in ("f1", "f2", "mean_t"):
                    gain = res["existing"][key] - res[k][key]          # > 0: faster / lower than the existing layout
                    row[f"{k}_gain_{key}"] = gain
                    row[f"{k}_gain_{key}_pct"] = 100.0 * gain / res["existing"][key]
                # threshold metrics (T of the scenario's model), in percentage points; > 0: better than existing
                row[f"{k}_gain_share_within_T_pp"] = 100.0 * (res[k]["share_within_threshold"]
                                                              - res["existing"]["share_within_threshold"])
                row[f"{k}_gain_f2_alt_pp"] = 100.0 * (res["existing"]["f2_alt"] - res[k]["f2_alt"])
            if name == MAIN:
                main_sel[inst_name] = {"seed": mr["seed"], "selection": mr["selection"]}
            for t in TYPES:
                row[f"jaccard_{t}"] = jaccard(main_sel[inst_name]["selection"][t], mr["selection"][t])
            # regret of the main solution under the scenario's model
            ms = main_sel[inst_name]["selection"]
            mres = {**insample(ms), **val(ms)}
            reg = {"scenario": name, "instance": inst_name, "main_seed": main_sel[inst_name]["seed"],
                   "scenario_seed": mr["seed"], "main_solution_feasible": mres["feasible"],
                   "main_f1": mres["f1"], "scenario_f1": res["nsga2"]["f1"],
                   "regret_f1_pct": _pct(mres["f1"], res["nsga2"]["f1"]),
                   "main_f2": mres["f2"], "scenario_f2": res["nsga2"]["f2"],
                   "regret_f2_pct": _pct(mres["f2"], res["nsga2"]["f2"]),
                   "main_val_mean_t": mres["mean_t"], "scenario_val_mean_t": res["nsga2"]["mean_t"],
                   "regret_val_mean_t_pct": _pct(mres["mean_t"], res["nsga2"]["mean_t"])}
            row |= {k: reg[k] for k in ("main_solution_feasible", "regret_f1_pct", "regret_val_mean_t_pct")}
            rows.append(row)
            regret.append(reg)
            log.info("%s %s: %s, tau %.2f, NSGA-II gain f1 %.1f %% val %.1f %%", name, inst_name, row["ranking"],
                     row["kendall_tau_vs_main"], row["nsga2_gain_f1_pct"], row["nsga2_gain_mean_t_pct"])
    sens = [r for r in rows if r["scenario"] != MAIN]
    summary = {"scenario_instance_pairs": len(sens),
               "nsga2_first": sum(r["nsga2_first"] for r in sens),
               "nsga2_first_main": sum(r["nsga2_first"] for r in rows if r["scenario"] == MAIN),
               "kendall_tau_min": min(r["kendall_tau_vs_main"] for r in sens),
               "kendall_tau_median": float(np.median([r["kendall_tau_vs_main"] for r in sens])),
               "rankings_identical_to_main": sum(r["kendall_tau_vs_main"] == 1.0 for r in sens),
               "nsga2_val_gain_pct_range": [min(r["nsga2_gain_mean_t_pct"] for r in sens),
                                            max(r["nsga2_gain_mean_t_pct"] for r in sens)],
               "greedy_val_gain_pct_range": [min(r["greedy_gain_mean_t_pct"] for r in sens),
                                             max(r["greedy_gain_mean_t_pct"] for r in sens)],
               "nsga2_val_gain_negative": [(r["scenario"], r["instance"]) for r in sens if r["nsga2_gain_mean_t"] < 0],
               "greedy_val_gain_negative": [(r["scenario"], r["instance"]) for r in sens if r["greedy_gain_mean_t"] < 0],
               "jaccard_median": {t: float(np.median([r[f"jaccard_{t}"] for r in sens])) for t in TYPES},
               "jaccard_min": {t: min(r[f"jaccard_{t}"] for r in sens) for t in TYPES},
               "regret_f1_pct_range": [min(x["regret_f1_pct"] for x in regret if x["scenario"] != MAIN),
                                       max(x["regret_f1_pct"] for x in regret if x["scenario"] != MAIN)],
               "regret_val_mean_t_pct_range": [min(x["regret_val_mean_t_pct"] for x in regret if x["scenario"] != MAIN),
                                               max(x["regret_val_mean_t_pct"] for x in regret if x["scenario"] != MAIN)],
               "nsga2_val_faster_than_greedy": sum(r["nsga2_mean_t"] < r["greedy_mean_t"] for r in sens),
               "regret_note": "the scenario's median run is chosen by validation mean t, not by in-sample f1, so "
                              "an f1 regret can be negative; a negative validation regret means the main solution "
                              "is faster on the validation events than the scenario's own solution",
               "main_solution_infeasible": [(x["scenario"], x["instance"]) for x in regret
                                            if not x["main_solution_feasible"]]}
    return rows, regret, summary


def cmd_report(cfg, args) -> int:
    from wfo.experiments.phase6c import validation_events
    from wfo.viz import phase6d as viz

    out = cfg.paths.outputs
    specs = build_specs(cfg)
    missing = [s["out"] for s in specs if not Path(s["out"]).exists()]
    if missing:
        print(f"{len(missing)} runs missing, e.g. {missing[:3]}; run `phase6d run` first")
        return 1
    ev = validation_events(cfg)
    rows, regret, summary = analyse(cfg, ev)
    _write_csv(cfg.path(out.phase6d_sensitivity), rows)
    _write_csv(cfg.path(out.phase6d_regret), regret)
    viz.sensitivity_figure(cfg, rows, cfg.path(out.phase6d_figure))
    _summary(cfg, "report", {"summary": summary, "rows": rows, "regret": regret,
                             "tables": {"sensitivity": cfg.rel(cfg.path(out.phase6d_sensitivity)),
                                        "regret": cfg.rel(cfg.path(out.phase6d_regret))},
                             "figure": cfg.rel(cfg.path(out.phase6d_figure)),
                             "note": "descriptive only, no tests. main = the Phase 6 runs (20 seeds 100-119); "
                                     "scenarios: 10 seeds 600-609; threshold_20 re-evaluates the main runs. "
                                     "gain = existing - method (> 0: lower than the existing layout); regret = 100 x "
                                     "(main solution under the scenario - scenario's own solution) / scenario's"})
    print(json.dumps(_to_builtin(summary), indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase6d", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    p = sub.add_parser("run")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--overwrite-stale", action="store_true")
    sub.add_parser("report")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"prepare": cmd_prepare, "run": cmd_run, "report": cmd_report}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
