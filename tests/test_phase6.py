"""Phase 6a: sub-region construction, archive snapshots, make_all bookkeeping and the Phase 6 config."""

import csv
import json
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from wfo.config import ConfigError, load_all, load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.model import subregion as sr
from wfo.model.problem import ENGINE, HELI, TOWER, Problem, problem_params

SCENARIO = "synthetic_medium"
SMALL = {"pop_size": 20, "mutation_prob_var_per_n": 1.0}


@pytest.fixture(scope="module")
def cfg():
    return load_all()


@pytest.fixture(scope="module")
def medium():
    return generate_instance(load_synthetic(), "medium")


# ---------------------------------------------------------------- resource counts


LEVELS = {"low": {HELI: 0.5, ENGINE: 0.5, TOWER: 1.0}, "base": {HELI: 1.0, ENGINE: 1.0, TOWER: 1.0},
          "high": {HELI: 1.5, ENGINE: 1.5, TOWER: 1.5}}
UNIFORM = {lv: {t: f for t in (HELI, ENGINE, TOWER)} for lv, f in (("low", 0.5), ("base", 1.0), ("high", 1.5))}


def test_count_anchors():
    a = sr.count_anchors({HELI: "existing", ENGINE: "reference_share", TOWER: "existing"},
                         {HELI: 2, ENGINE: 0, TOWER: 3}, {HELI: 12, ENGINE: 30, TOWER: 28}, 0.2928)
    assert a == {HELI: 2.0, ENGINE: pytest.approx(8.784), TOWER: 3.0}
    with pytest.raises(ValueError):
        sr.count_anchors({HELI: "other", ENGINE: "existing", TOWER: "existing"}, {HELI: 1, ENGINE: 1, TOWER: 1},
                         {HELI: 1, ENGINE: 1, TOWER: 1}, 0.5)


def test_scale_counts_phase6b_rule_reproduces_the_expected_table():
    # (existing heli, existing tower, share of w) per sub-region -> expected K_h/K_a/K_t at low, base, high
    cases = {(2, 3, 0.29285): [(1, 4, 3), (2, 9, 3), (3, 13, 5)], (3, 8, 0.22571): [(2, 3, 8), (3, 7, 8), (5, 10, 12)],
             (3, 10, 0.21061): [(2, 3, 10), (3, 6, 10), (5, 9, 15)], (4, 7, 0.27087): [(2, 4, 7), (4, 8, 7), (6, 12, 11)]}
    for (eh, et, share), want in cases.items():
        anchor = {HELI: float(eh), ENGINE: 30 * share, TOWER: float(et)}
        K, notes = sr.scale_counts(anchor, LEVELS, {HELI: 40, ENGINE: 100, TOWER: 40})
        assert [(K[lv][HELI], K[lv][ENGINE], K[lv][TOWER]) for lv in LEVELS] == want
        assert notes == []  # the designed K_t tie between low and base is kept, not separated
    assert sr.round_half_up(2.5) == 3 and sr.round_half_up(0.5) == 1  # not banker's rounding


def test_scale_counts_minimum_cap_and_separation():
    one = {HELI: 1.0, ENGINE: 1.0, TOWER: 1.0}
    # raw 0.3 / 0.6 / 0.9 -> 1 (minimum), 1, 1 -> separated upwards: 1, 2, 3
    K, notes = sr.scale_counts({t: 0.6 for t in one}, UNIFORM, {HELI: 5, ENGINE: 5, TOWER: 5})
    assert [K[lv][HELI] for lv in UNIFORM] == [1, 2, 3]
    assert {n["reason"] for n in notes} >= {"minimum 1", "raised by 1 to separate it from the level below"}
    # at the candidate limit levels are lowered: raw 5, 10, 15 with 6 candidates -> 5, 6, 6 -> 4, 5, 6
    K, _ = sr.scale_counts({t: 10.0 for t in one}, UNIFORM, {HELI: 6, ENGINE: 6, TOWER: 6})
    assert [K[lv][HELI] for lv in UNIFORM] == [4, 5, 6]
    # equal factors keep equal counts: towers 4, 4, 6 capped at 4 -> base lowered below high, low follows base
    K, _ = sr.scale_counts({t: 4.0 for t in one}, LEVELS, {HELI: 9, ENGINE: 9, TOWER: 4})
    assert [K[lv][TOWER] for lv in LEVELS] == [3, 3, 4]
    with pytest.raises(ValueError):
        sr.scale_counts({HELI: 10.0, ENGINE: 1.0, TOWER: 1.0}, UNIFORM, {HELI: 2, ENGINE: 5, TOWER: 5})


# ---------------------------------------------------------------- geometry


def _boxes():
    import geopandas as gpd
    from shapely.geometry import box

    return gpd.GeoDataFrame({"name": ["a", "b", "c", "d"]},
                            geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10), box(20, 0, 30, 10), box(50, 0, 60, 10)])


def test_points_nearest_and_adjacency():
    d = _boxes()
    xy = np.array([[5, 5], [15, 5], [40, 5], [-3, 5]])
    names = sr.points_in_districts(xy, d)
    assert list(names) == ["a", "b", sr.UNASSIGNED, sr.UNASSIGNED]
    near, dist = sr.nearest_district(xy[2:], d)
    assert list(near) == ["c", "a"] and list(dist) == [10.0, 3.0]
    adj = sr.adjacency(d, 1.0)
    assert adj["a"] == {"b"} and adj["b"] == {"a", "c"} and adj["d"] == set()
    assert sr.components(["a", "b", "c"], adj) == [["a", "b", "c"]]
    assert sr.components(["a", "c"], adj) == [["a"], ["c"]]
    assert len(sr.components(["a", "b", "d"], adj)) == 2


# ---------------------------------------------------------------- slicing


def test_slice_instance_keeps_values_and_renormalises_w(cfg, medium):
    rng = np.random.default_rng(0)
    cells = rng.random(medium.n_cells) < 0.4
    cand = {HELI: rng.random(medium.n_heli) < 0.6, ENGINE: rng.random(medium.n_engine) < 0.6,
            TOWER: rng.random(medium.n_tower) < 0.6}
    sub = sr.slice_instance(medium, cells, cand, "sub", "test")
    assert sub.w.sum() == pytest.approx(1.0) and np.allclose(sub.w, medium.w[cells] / medium.w[cells].sum())
    assert np.array_equal(sub.T_h, medium.T_h[np.ix_(cells, cand[HELI])])
    assert np.array_equal(sub.V, medium.V[np.ix_(cand[TOWER], cells)])
    assert np.array_equal(sub.cell_id, medium.cell_id[cells]) and np.array_equal(sub.tower_id, medium.tower_id[cand[TOWER]])
    assert np.array_equal(sub.tower_existing, medium.tower_existing[cand[TOWER]])
    assert np.array_equal(sub.cell_slope_deg, medium.cell_slope_deg[cells])
    assert sub.meta["w_share_of_parent"] == pytest.approx(medium.w[cells].sum())
    # c = coverage of the sub-instance's own existing towers, with the renormalised w
    p = Problem(sub, problem_params(cfg, SCENARIO).__class__(**{**problem_params(cfg, SCENARIO).__dict__,
                                                                 "K_h": 1, "K_a": 1, "K_t": 1}))
    seen = sub.V[sub.tower_existing].any(axis=0) if sub.tower_existing.any() else np.zeros(sub.n_cells, bool)
    assert p.coverage_min == pytest.approx(sub.w[seen].sum())


def test_exact_max_coverage_matches_brute_force(medium):
    sub = sr.slice_instance(medium, np.ones(medium.n_cells, bool),
                            {HELI: np.ones(medium.n_heli, bool), ENGINE: np.ones(medium.n_engine, bool),
                             TOWER: np.arange(medium.n_tower) < 9}, "sub", "test")
    for k in (1, 2, 3):
        brute = max(float(sub.w[sub.V[list(c)].any(axis=0)].sum()) for c in combinations(range(sub.n_tower), k))
        assert sr.max_tower_coverage_exact(sub, k, 10**6) == pytest.approx(brute)
        assert sr.max_tower_coverage(sub, k) <= brute + 1e-12
    assert sr.max_tower_coverage_exact(sub, 4, 10) is None


# ---------------------------------------------------------------- snapshots


def test_archive_snapshots_and_offset(cfg, medium):
    from wfo.algorithms.runner import run

    rec = run("nsga2", medium, SCENARIO, 0, 1203, cfg, overrides=SMALL, snapshot_at=[500, 777, 1203, 5000])
    assert list(rec["archive_snapshots"]) == ["500", "777", "1203"] and rec["snapshots_not_reached"] == [5000]
    assert rec["archive_snapshots"]["1203"] == rec["archive"]
    assert [c["evaluations"] for c in rec["convergence"]] == [500, 1000, 1203]
    same = run("nsga2", medium, SCENARIO, 0, 1203, cfg, overrides=SMALL)
    assert same["archive"] == rec["archive"]  # snapshots do not change the run
    # offset: the snapshot at total 1000 is taken after 1000 - 300 evaluations of this run
    off = run("nsga2", medium, SCENARIO, 0, 900, cfg, overrides=SMALL, snapshot_at=[200, 1000, 1500],
              evaluation_offset=300)
    short = run("nsga2", medium, SCENARIO, 0, 700, cfg, overrides=SMALL)
    assert off["archive_snapshots"]["1000"] == short["archive"]
    assert off["snapshots_not_reached"] == [200, 1500] and off["evaluation_offset"] == 300
    assert run("greedy", medium, SCENARIO, 0, None, cfg, snapshot_at=[500])["archive_snapshots"] == {}


# ---------------------------------------------------------------- make_all


def test_make_all_run_one_status_and_metrics(cfg, tmp_path):
    from wfo.algorithms.runner import dominating
    from wfo.experiments import make_all as M

    if not cfg.path(cfg.scenarios.scenarios[SCENARIO].instance).exists():
        pytest.skip("synthetic_medium.npz not generated (python -m wfo.data.synthetic)")
    spec = {"arm": "main", "algorithm": "random_search", "instance": SCENARIO, "seed": 3, "budget": 1200,
            "config_dir": str(cfg.config_dir), "snapshot_at": [1000, 1200], "budget_rule": "B", "seeded_with": None,
            "reference_points": {"greedy": [25.0, 700.0]}, "evaluation_offset": 0, "seed_selection": None,
            "out": str(tmp_path / "main" / SCENARIO / "random_search__seed3.json")}
    assert M.status(spec, "x") == "missing"
    spec["hash"] = M.spec_hash(cfg, spec)
    short = M.run_one(spec)
    rec = json.loads(Path(spec["out"]).read_text(encoding="utf-8"))
    assert rec["status"] == "complete" and rec["spec_hash"] == spec["hash"] and short["evaluations"] == 1200
    assert M.status(spec, spec["hash"]) == "complete" and M.status(spec, "other") == "stale"
    m = rec["metrics"]["final"]
    F = np.array([[a["f1"], a["f2"]] for a in rec["archive"]])
    assert m["hv"] == pytest.approx(rec["hv"]) and m["archive_size"] == len(F)
    assert m["dominating_greedy"] == int(dominating(F, (25.0, 700.0)).sum())
    assert m["f2_alt_min"] == min(a["f2_alt"] for a in rec["archive"])
    assert set(rec["metrics"]["at"]) == {"1000", "1200"}
    assert not list(Path(spec["out"]).parent.glob("*.tmp"))
    Path(spec["out"]).write_text("{not json", encoding="utf-8")  # an unreadable file counts as missing
    assert M.status(spec, spec["hash"]) == "missing"
    # the hash depends on the budget, the seed and the method settings
    assert M.spec_hash(cfg, {**spec, "budget": 1300}) != spec["hash"]
    assert M.spec_hash(cfg, {**spec, "seed": 4}) != spec["hash"]


def _phase6_ready(cfg) -> bool:
    return all(cfg.path(cfg.scenarios.scenarios[i.name].instance).exists() for i in cfg.phase6.instances)


def test_make_all_plan_counts_the_design(cfg, tmp_path):
    from wfo.experiments import make_all as M

    if not _phase6_ready(cfg):
        pytest.skip("Phase 6 instance files not built (python -m wfo.experiments.phase6a instances)")
    p = M.plan(cfg, tmp_path)
    p6 = cfg.phase6
    every = M.design_instances(cfg)
    expected = 0
    for name, a in p6.arms.items():
        n_inst = len(every) if a.algorithms == ("greedy",) else len(p6.arm_instances(name))
        per = len(p6.arm_seeds(name)) if a.budget != "none" else 1
        expected += len(a.algorithms) * n_inst * per
    t = p["totals"]
    assert t["runs"] + t["blocked"] + t["not_defined"] == expected
    assert t["complete"] == 0 and t["missing"] == t["runs"]
    blocked = [i for i in every if cfg.scenarios.scenarios[i].normalisation is None]
    assert p["blocked_instances"] == sorted(blocked)


def test_stored_phase6_counts_follow_the_rule(cfg):
    """scenarios.yaml K of every Phase 6 instance = the count rule applied to the committed instance table."""
    path = cfg.path(cfg.paths.outputs.phase6b_instances)
    if not path.exists():
        pytest.skip("phase6b_instances.csv not written")
    rows = {r["instance"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}
    c6 = cfg.phase6.construction
    ref = cfg.scenarios.scenarios[c6.reference_scenario]
    ref_K = {HELI: ref.K_h, ENGINE: ref.K_a, TOWER: ref.K_t}
    levels = {lv: dict(f) for lv, f in c6.resource_levels.items()}
    base_sum = {HELI: 0, ENGINE: 0, TOWER: 0}
    for ic in cfg.phase6.instances:
        r = rows[ic.name]
        existing = {t: int(r[f"existing_{t}"]) for t in (HELI, ENGINE, TOWER)}
        n_cand = {t: int(r[f"{t}_candidates"]) for t in (HELI, ENGINE, TOWER)}
        anchor = sr.count_anchors(dict(c6.count_anchors), existing, ref_K, float(r["w_share"]))
        K, _ = sr.scale_counts(anchor, levels, n_cand)
        sc = cfg.scenarios.scenarios[ic.name]
        assert (sc.K_h, sc.K_a, sc.K_t) == (K[ic.level][HELI], K[ic.level][ENGINE], K[ic.level][TOWER]), ic.name
        assert sc.tower_coverage_min is None and sc.normalisation is not None
        assert sc.K_t >= existing[TOWER]  # c is defined by the existing network
        if ic.level == "base":
            for t in base_sum:
                base_sum[t] += K["base"][t]
    assert base_sum == ref_K  # base levels add up to mugla_ref's counts (12 / 30 / 28)


def test_coverage_tolerance_makes_the_existing_tower_set_feasible(cfg, medium):
    from wfo.model.problem import COVERAGE_ATOL

    p = Problem(medium, problem_params(cfg, SCENARIO))
    ex = np.flatnonzero(medium.tower_existing)
    assert len(ex) == p.K[TOWER]
    x = p.encode(np.arange(p.K[HELI]), np.arange(p.K[ENGINE]), ex)
    ev = p.evaluate(x[None, :])
    assert ev.feasible[0] and ev.g[0] <= 0.0
    p.coverage_min += COVERAGE_ATOL / 2   # a float-noise shortfall still counts as feasible
    assert p.evaluate(x[None, :]).g[0] == 0.0
    p.coverage_min += 10 * COVERAGE_ATOL  # a real shortfall does not
    assert not p.evaluate(x[None, :]).feasible[0]


def test_tower_anchored_reference_solutions(cfg, medium):
    from wfo.algorithms.normalisation import reference_bounds, tower_anchored_keys

    p = Problem(medium, problem_params(cfg, SCENARIO))
    X = tower_anchored_keys(p, 50, 1)
    sel = p.decode(X)
    ex = np.flatnonzero(medium.tower_existing)
    assert all(sel.row(k)[TOWER] == sorted(ex.tolist()) for k in range(len(X)))
    assert len({sel.key(k) for k in range(len(X))}) > 1  # helibase / engine parts vary
    assert np.array_equal(X, tower_anchored_keys(p, 50, 1))
    b0 = reference_bounds(cfg, SCENARIO, medium)
    b1 = reference_bounds(cfg, SCENARIO, medium, n_tower_anchored=200, tower_anchored_seed=1)
    assert b1["n_feasible"] == b0["n_feasible"] + b1["sources"]["tower_anchored_feasible"]
    assert b1["evaluations"] == b0["evaluations"] + 200
    with pytest.raises(ValueError):
        reference_bounds(cfg, SCENARIO, medium, n_tower_anchored=10)


# ---------------------------------------------------------------- config


def _set(path: Path, dotted: str, value):
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    *parents, last = dotted.split(".")
    node = data
    for p in parents:
        node = node[int(p)] if isinstance(node, list) else node[p]
    node[last] = value
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def test_phase6_config_values(cfg):
    p6 = cfg.phase6
    assert cfg.scenarios.experiment.budget_evaluations == 50000
    assert len(p6.instances) == 12 and p6.seeds == tuple(range(100, 120)) and p6.snapshot_at == (10000, 25000, 50000)
    assert p6.arms["main"].algorithms == ("ga", "pso", "nsga2") and p6.arms["main"].main_tests
    assert p6.arms["nsga2_greedy_seeded"].budget == "B_minus_greedy"
    assert p6.statistics.alpha == 0.05 and p6.construction.min_feasible_reference == 500
    assert p6.construction.normalisation_tower_anchored_seed != cfg.algorithms.common.normalisation_seed
    assert [s.name for s in cfg.region.sub_regions] == ["R1", "R2", "R3", "R4"]
    assert sum(len(s.districts) for s in cfg.region.sub_regions) == 13


@pytest.mark.parametrize("file, dotted, value, key", [
    ("phase6.yaml", "seeds", list(range(20, 40)), "seeds"),                       # overlaps tuning/check seeds
    ("phase6.yaml", "seeds", [100, 101], "seeds"),                                # != experiment.n_runs
    ("phase6.yaml", "snapshot_at", [10000, 60000], "snapshot_at"),                # > B
    ("phase6.yaml", "snapshot_at", [25000, 10000], "snapshot_at"),
    ("phase6.yaml", "arms.nsga2_greedy_seeded.algorithms", ["pso"], "arms.nsga2_greedy_seeded.algorithms"),
    ("phase6.yaml", "arms.nsga2_greedy_seeded.budget", "B", "arms.nsga2_greedy_seeded.budget"),
    ("phase6.yaml", "arms.greedy.budget", "B", "arms.greedy.budget"),
    ("phase6.yaml", "arms.random.main_tests", True, "arms"),
    ("phase6.yaml", "construction.resource_levels", {"low": {"heli": 1.0, "engine": 1.0, "tower": 1.0},
                                                     "high": {"heli": 0.5, "engine": 1.5, "tower": 1.5}},
     "construction.resource_levels"),
    ("phase6.yaml", "construction.resource_levels.low", {"heli": 0.5, "engine": 0.5}, "construction.resource_levels.low"),
    ("phase6.yaml", "construction.count_anchors.heli", "half", "construction.count_anchors.heli"),
    ("phase6.yaml", "statistics.alpha", 1.5, "statistics.alpha"),
    ("phase6.yaml", "instances.0.level", "medium", "instances"),
    ("phase6.yaml", "instances.0.sub_region", "R9", "instances"),
    ("phase6.yaml", "construction.reference_scenario", "nowhere", "construction.reference_scenario"),
    ("region.yaml", "sub_regions.1.districts", ["Bodrum"], "sub_regions"),       # Bodrum also in R1
])
def test_invalid_phase6_config(config_dir, file, dotted, value, key):
    _set(config_dir / file, dotted, value)
    with pytest.raises(ConfigError) as exc:
        load_all(config_dir)
    assert file in str(exc.value) and exc.value.key == key
