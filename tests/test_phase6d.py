"""Phase 6d: scenario model changes, sub-region slicing of changed inputs, Jaccard, the run design (no network)."""

import dataclasses

import numpy as np
import pytest

from wfo.config import load_all, load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.experiments import phase6d as D
from wfo.model.instance import Instance


@pytest.fixture(scope="module")
def cfg():
    return load_all()


@pytest.fixture(scope="module")
def medium():
    return generate_instance(load_synthetic(), "medium")


def _sub(inst: Instance, rows: np.ndarray, heli: np.ndarray, engine: np.ndarray) -> Instance:
    """A sub-instance of ``inst``: the given cells and helibase/engine candidates, w renormalised."""
    kw = {f.name: getattr(inst, f.name) for f in dataclasses.fields(inst)}
    w = inst.w[rows]
    kw |= {"cell_id": inst.cell_id[rows], "cell_xy": inst.cell_xy[rows], "w": w / w.sum(),
           "T_h": inst.T_h[np.ix_(rows, heli)], "T_a": inst.T_a[np.ix_(rows, engine)],
           "heli_id": inst.heli_id[heli], "heli_xy": inst.heli_xy[heli], "heli_existing": inst.heli_existing[heli],
           "engine_id": inst.engine_id[engine], "engine_xy": inst.engine_xy[engine],
           "engine_existing": inst.engine_existing[engine], "meta": {**inst.meta, "name": "sub"}}
    kw["V"] = inst.V[:, rows]  # (towers, cells)
    for name in ("cell_slope_deg", "cell_veg_score"):
        if getattr(inst, name) is not None:
            kw[name] = getattr(inst, name)[rows]
    return Instance(**kw)


def test_runnable_scenarios_exclude_reevaluation_and_grid(cfg):
    names = D.runnable(cfg)
    sc = cfg.phase6.phase6d.scenarios
    assert "threshold_20" not in names and "grid_2km" not in names
    assert all(sc[n].run and sc[n].kind != "reevaluate" for n in names)
    assert len(names) == 11


def test_scenario_cfg_changes_only_its_parameter(cfg):
    m = cfg.scenarios.model
    nc = D.scenario_cfg(cfg, "slope_no_cap").scenarios.model
    assert nc.burned_area.slope_cap_deg is None and m.burned_area.slope_cap_deg is not None
    assert dataclasses.replace(nc, burned_area=m.burned_area) == m
    d5 = D.scenario_cfg(cfg, "delta_none_5").scenarios.model
    assert d5.detection_delay_min.without_tower == 5.0
    assert dataclasses.replace(d5, detection_delay_min=m.detection_delay_min) == m
    t20 = D.scenario_cfg(cfg, "threshold_20").scenarios.model
    assert t20.coverage_threshold_min == 20.0
    for name in ("kde_h3", "heli_225", "engine_good", D.MAIN):    # input scenarios keep the model
        assert D.scenario_cfg(cfg, name) is cfg


def test_instance_files_only_for_changed_inputs(cfg):
    main = cfg.path(cfg.scenarios.scenarios["R1_base"].instance)
    assert D.instance_file(cfg, D.MAIN, "R1_base") == main
    assert D.instance_file(cfg, "slope_no_cap", "R1_base") == main
    assert D.instance_file(cfg, "threshold_20", "R1_base") == main
    p = D.instance_file(cfg, "kde_h3", "R1_base")
    assert p != main and p.name == main.name and p.parent.name == "kde_h3"


def test_sub_instance_slices_changed_arrays_and_renormalises_w(medium):
    rng = np.random.default_rng(0)
    rows = np.sort(rng.choice(medium.n_cells, 40, replace=False))
    heli = np.sort(rng.choice(len(medium.heli_id), 5, replace=False))
    engine = np.sort(rng.choice(len(medium.engine_id), 7, replace=False))
    sub = _sub(medium, rows, heli, engine)
    # unchanged province arrays reproduce the sub-instance exactly
    same = D.sub_instance(sub, medium, {"w": medium.w, "T_h": medium.T_h, "T_a": medium.T_a}, "x")
    assert np.allclose(same.w, sub.w) and np.array_equal(same.T_h, sub.T_h) and np.array_equal(same.T_a, sub.T_a)
    # changed arrays: sliced by cell and candidate id, w renormalised, everything else untouched
    w2 = rng.random(medium.n_cells)
    T_h2, T_a2 = medium.T_h * 2.0, medium.T_a + 1.0
    ch = D.sub_instance(sub, medium, {"w": w2, "T_h": T_h2, "T_a": T_a2}, "R_test__kde")
    assert ch.w.sum() == pytest.approx(1.0) and np.allclose(ch.w, w2[rows] / w2[rows].sum())
    assert np.array_equal(ch.T_h, sub.T_h * 2.0) and np.array_equal(ch.T_a, sub.T_a + 1.0)
    assert np.array_equal(ch.cell_id, sub.cell_id) and np.array_equal(ch.V, sub.V)
    assert ch.meta["name"] == "R_test__kde" and ch.meta["phase6d_scenario"] == "R_test"
    only_w = D.sub_instance(sub, medium, {"w": w2}, "y")
    assert np.array_equal(only_w.T_h, sub.T_h) and np.array_equal(only_w.T_a, sub.T_a)


def test_jaccard():
    assert D.jaccard([1, 2, 3], [2, 3, 4]) == pytest.approx(0.5)
    assert D.jaccard([1, 2], [1, 2]) == 1.0
    assert D.jaccard([], []) == 1.0
    assert D.jaccard([1], [2]) == 0.0


def test_heli_minutes_scale_with_speed(cfg, medium):
    a = D.province_T_h(cfg, medium, 100.0)
    b = D.province_T_h(cfg, medium, 200.0)
    setup = cfg.resources.helicopter.setup_min
    assert np.allclose(a - setup, 2.0 * (b - setup))


def test_pct():
    assert D._pct(110.0, 100.0) == pytest.approx(10.0)
    assert D._pct(None, 1.0) is None
