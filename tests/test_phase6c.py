"""Phase 6c: validation helpers, uniform-w instances, tests' building blocks, config of the Phase 6c arms."""

from pathlib import Path

import numpy as np
import pytest

from wfo.config import ConfigError, load_all, load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.experiments import phase6c as C
from wfo.model.problem import ENGINE, HELI, TOWER, EvaluationCounter, Problem, problem_params

SCENARIO = "synthetic_medium"


@pytest.fixture(scope="module")
def cfg():
    return load_all()


@pytest.fixture(scope="module")
def medium():
    return generate_instance(load_synthetic(), "medium")


def test_select_breaks_ties_by_the_other_objective():
    archive = [{"f1": 1.0, "f2": 5.0, "id": 0}, {"f1": 1.0, "f2": 4.0, "id": 1}, {"f1": 2.0, "f2": 4.0, "id": 2},
               {"f1": 3.0, "f2": 1.0, "id": 3}]
    assert C.select(archive, "min_f1")["id"] == 1
    assert C.select(archive, "min_f2")["id"] == 3
    archive.append({"f1": 0.5, "f2": 1.0, "id": 4})
    assert C.select(archive, "min_f2")["id"] == 4


def test_holm_and_a12():
    adj = C.holm([0.01, 0.04, 0.03, None])
    assert adj[:3] == pytest.approx([0.03, 0.06, 0.06]) and adj[3] is None
    assert C.holm([0.5, 0.6]) == pytest.approx([1.0, 1.0])
    assert C.a12([3, 4], [1, 2]) == 1.0 and C.a12([1, 2], [3, 4]) == 0.0 and C.a12([1, 2], [1, 2]) == 0.5


def test_median_run_is_the_lower_median_with_seed_ties():
    rows = [{"seed": s, "mean_t": t} for s, t in zip(range(100, 120), [5.0] * 20)]
    assert C.median_run(rows)["seed"] == 109          # 10th of 20, ties by lower seed
    rows = [{"seed": 100 + k, "mean_t": float(20 - k)} for k in range(20)]
    assert C.median_run(rows)["mean_t"] == 10.0        # sorted 1..20 -> 10th = 10
    assert C.median_run(rows[:3])["mean_t"] == 19.0    # odd n: the median


def test_cell_response_matches_the_objectives_and_is_counted(cfg, medium):
    problem = Problem(medium, problem_params(cfg, SCENARIO), counter=EvaluationCounter())
    seen = []
    problem.observers.append(lambda s, e: seen.append(1))
    X = np.random.default_rng(3).random((1, problem.n_var))
    sel = problem.decode(X)
    ev = problem.evaluate(X)
    n0 = problem.counter.n_evaluations
    t, A = problem.cell_response(sel.heli[0], sel.engine[0], sel.tower[0])
    assert problem.counter.n_evaluations == n0 + 1 and len(seen) == 1
    assert t @ problem.w == pytest.approx(ev.f1[0], rel=1e-12)
    assert A @ problem.w == pytest.approx(ev.f2[0], rel=1e-12)
    assert ((t > problem.params.threshold_min) @ problem.w) == pytest.approx(ev.f2_alt[0])
    with pytest.raises(ValueError):
        problem.cell_response(sel.heli[0][:-1], sel.engine[0], sel.tower[0])   # partial selections are refused


def test_validation_metrics():
    m = C.validation_metrics(np.array([10.0, 15.0, 20.0, 30.0]), np.array([1.0, 2.0, 3.0, 6.0]), 15.0)
    assert m == {"mean_t": 18.75, "median_t": 17.5, "share_within_threshold": 0.5, "mean_A": 3.0}
    assert C.validation_metrics(np.zeros(0), np.zeros(0), 15.0)["mean_t"] is None


def test_uniform_instance_changes_only_w(cfg, medium):
    u = C.uniform_instance(medium, "medium_uw")
    assert np.allclose(u.w, 1.0 / medium.n_cells) and u.meta["name"] == "medium_uw" and u.meta["w_form"] == "uniform"
    assert C._same_but_w(u, medium)
    p = Problem(u, problem_params(cfg, SCENARIO))
    seen = p._V[u.tower_existing].any(axis=0)
    assert p.coverage_min == pytest.approx(seen.mean())   # c = share of cells the existing towers see


def test_instance_events_reasons(medium):
    cell_id = medium.cell_id
    other = int(cell_id.max()) + 1
    ev = {"events": {"cell_id": np.array([cell_id[0], cell_id[3], -1, other, other + 1, cell_id[3]]),
                     "in_grid": np.array([True, True, False, True, True, True]),
                     "in_demand": np.array([True, True, False, False, True, True])},
          "validation": np.array([True, True, True, True, True, False]),
          "groups": {"R": np.ones(6, dtype=bool)}}
    m = C.instance_events(ev, "R", medium)
    assert m["rows"].tolist() == [0, 3] and m["event_index"].tolist() == [0, 1]
    assert m["n_in_group"] == 5 and m["n_used"] == 2 and m["n_distinct_cells"] == 2
    assert m["excluded"] == {"outside_grid": 1, "non_demand_cell": 1, "demand_cell_of_another_sub_region": 1}


def _set(path: Path, dotted: str, value):
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    *parents, last = dotted.split(".")
    node = data
    for p in parents:
        node = node[int(p)] if isinstance(node, list) else node[p]
    node[last] = value
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def test_write_normalisation_replaces_only_the_named_block(cfg, config_dir):
    from wfo.config import SCENARIOS_FILE

    _set(config_dir / SCENARIOS_FILE, "scenarios.R1_low_uw.normalisation", None)
    cfg2 = load_all(config_dir)
    assert cfg2.scenarios.scenarios["R1_low_uw"].normalisation is None
    row = {"instance": "R1_low_uw", "n_feasible_reference": 7, "random_feasible": 1, "tower_anchored_feasible": 5,
           "existing_defined": False, "ideal_f1": 1.0, "ideal_f2": 2.0, "nadir_f1": 3.0, "nadir_f2": 4.0}
    C.write_normalisation(cfg2, [row])
    new = load_all(config_dir).scenarios.scenarios
    assert new["R1_low_uw"].normalisation.ideal == (1.0, 2.0) and new["R1_low_uw"].normalisation.nadir == (3.0, 4.0)
    assert new["R1_low"].normalisation == cfg.scenarios.scenarios["R1_low"].normalisation
    assert new["R1_base_uw"].normalisation == cfg.scenarios.scenarios["R1_base_uw"].normalisation
    with pytest.raises(RuntimeError):
        C.write_normalisation(load_all(config_dir), [row])     # nothing left to replace


def test_phase6c_arms_in_the_design(cfg, tmp_path):
    from wfo.experiments import make_all as M
    from wfo.experiments.phase6b import phase6b_arms

    p6 = cfg.phase6
    assert p6.arm_seeds("nsga2_uniform_w") == tuple(range(400, 420)) and p6.arm_seeds("scale") == tuple(range(300, 320))
    assert p6.arm_instances("scale") == ("mugla_ref",) and p6.phase6c.timing.seeds == (500, 501, 502)
    assert all(i.endswith(C.UW) and C.risk_scenario(i) in [x.name for x in p6.instances]
               for i in p6.arm_instances("nsga2_uniform_w"))
    assert set(phase6b_arms(cfg)) == {"main", "random", "greedy", "existing", "nsga2_greedy_seeded"}
    v = p6.phase6c.validation
    assert v.paired.alpha == 0.05 and v.uniform_w.alpha == 0.05 and v.paired.zero_method == "wilcox"
    specs = M.build_specs(cfg, tmp_path, arms=["greedy", "nsga2_uniform_w"], instances=["R2_base_uw", "mugla_ref"])
    assert sorted((s["arm"], s["instance"]) for s in specs if s["arm"] == "greedy") == [
        ("greedy", "R2_base_uw"), ("greedy", "mugla_ref")]
    assert sorted(s["seed"] for s in specs if s["arm"] == "nsga2_uniform_w") == list(range(400, 420))
    for a in ("main", "random", "nsga2_greedy_seeded"):
        assert p6.arm_seeds(a) == p6.seeds


@pytest.mark.parametrize("dotted, value, key", [
    ("arms.scale.seeds", list(range(100, 120)), "arms.scale.seeds"),                 # overlaps the Phase 6 seeds
    ("arms.scale.seeds", list(range(20, 40)), "arms.scale.seeds"),                   # overlaps tuning/check seeds
    ("arms.scale.seeds", [300, 301], "arms.scale.seeds"),                            # != experiment.n_runs
    ("arms.scale.instances", ["nowhere"], "arms.scale.instances"),
    ("phase6c.timing.seeds", [300, 501], "arms.scale.seeds"),                         # overlap named at the later group
    ("phase6c.timing.methods", ["existing_anchored"], "phase6c.timing.methods"),
    ("phase6c.validation.paired.zero_method", "drop", "phase6c.validation.paired.zero_method"),
    ("phase6c.validation.uniform_w.alpha", 0.0, "phase6c.validation.uniform_w.alpha"),
    ("phase6c.validation.uniform_w.arm", "nowhere", "phase6c.validation.uniform_w.arm"),
    ("phase6c.validation.metrics", ["mean_t", "max_t"], "phase6c.validation.metrics"),
])
def test_invalid_phase6c_config(config_dir, dotted, value, key):
    _set(config_dir / "phase6.yaml", dotted, value)
    with pytest.raises(ConfigError) as exc:
        load_all(config_dir)
    assert "phase6.yaml" in str(exc.value) and exc.value.key == key
