import dataclasses
import subprocess
import sys

import numpy as np
import pytest

from wfo.config import load_synthetic
from wfo.data.synthetic import generate_instance, main
from wfo.model.instance import ARRAY_KINDS, load_instance
from wfo.units import travel_minutes

from conftest import REPO_ROOT


@pytest.fixture(scope="module")
def cfg():
    return load_synthetic()


def _with_seed(cfg, name, seed):
    spec = dataclasses.replace(cfg.instances[name], seed=seed)
    return dataclasses.replace(cfg, instances={**cfg.instances, name: spec})


def _arrays_equal(a, b):
    return all(np.array_equal(getattr(a, k), getattr(b, k)) for k in ARRAY_KINDS)


@pytest.mark.parametrize("name", ["small", "tiny"])
def test_same_seed_identical(cfg, name):
    assert _arrays_equal(generate_instance(cfg, name), generate_instance(cfg, name))


@pytest.mark.parametrize("name", ["small", "tiny"])
def test_different_seed_differs(cfg, name):
    a = generate_instance(cfg, name)
    b = generate_instance(_with_seed(cfg, name, cfg.instances[name].seed + 1), name)
    for key in ("w", "T_h", "T_a", "heli_xy", "engine_xy", "tower_xy"):
        assert not np.array_equal(getattr(a, key), getattr(b, key)), key
    # the grid itself does not depend on the seed
    assert np.array_equal(a.cell_xy, b.cell_xy)


@pytest.mark.parametrize("name", ["small", "tiny"])
def test_shapes_match_config(cfg, name):
    spec = cfg.instances[name]
    inst = generate_instance(cfg, name)
    n = spec.n_rows * spec.n_cols
    assert inst.w.shape == (n,)
    assert inst.cell_xy.shape == (n, 2)
    assert inst.T_h.shape == (n, spec.n_heli)
    assert inst.T_a.shape == (n, spec.n_engine)
    assert inst.V.shape == (spec.n_tower, n)
    assert inst.heli_xy.shape == (spec.n_heli, 2)
    assert inst.engine_xy.shape == (spec.n_engine, 2)
    assert inst.tower_xy.shape == (spec.n_tower, 2)
    for key, size in (("cell_id", n), ("heli_id", spec.n_heli), ("engine_id", spec.n_engine), ("tower_id", spec.n_tower)):
        assert np.array_equal(getattr(inst, key), np.arange(size))
    assert inst.meta["seed"] == spec.seed
    assert inst.meta["crs"] == cfg.crs


def test_default_sizes_as_planned(cfg):
    small, tiny = cfg.instances["small"], cfg.instances["tiny"]
    assert small.n_rows * small.n_cols == 196
    assert small.n_heli + small.n_engine + small.n_tower == 30
    assert tiny.n_rows * tiny.n_cols == 20
    assert tiny.n_heli + tiny.n_engine + tiny.n_tower == 8


def test_travel_time_formulas(cfg):
    t = cfg.travel
    inst = generate_instance(cfg, "small")
    d_h = np.linalg.norm(inst.cell_xy[:, None] - inst.heli_xy[None], axis=-1)
    d_a = np.linalg.norm(inst.cell_xy[:, None] - inst.engine_xy[None], axis=-1)
    np.testing.assert_allclose(inst.T_h, t.heli_setup_min + travel_minutes(d_h, t.heli_speed_kmh))
    np.testing.assert_allclose(
        inst.T_a, t.engine_setup_min + travel_minutes(d_a * t.engine_detour_factor, t.engine_speed_kmh)
    )
    assert inst.T_h.min() >= t.heli_setup_min
    assert inst.T_a.min() >= t.engine_setup_min


def test_visibility_respects_radius(cfg):
    inst = generate_instance(cfg, "small")
    d = np.linalg.norm(inst.tower_xy[:, None] - inst.cell_xy[None], axis=-1)
    assert not inst.V[d > cfg.visibility.tower_radius_m].any()
    assert inst.V.any()


def test_risk_is_clustered(cfg):
    w = generate_instance(cfg, "small").w
    assert w.max() > 2 * w.mean()  # hotspots make some cells clearly riskier


def test_zero_towers_supported(cfg):
    spec = dataclasses.replace(cfg.instances["tiny"], n_tower=0)
    inst = generate_instance(dataclasses.replace(cfg, instances={"tiny": spec}, default_instance="tiny"), "tiny")
    assert inst.n_tower == 0 and inst.V.shape == (0, inst.n_cells)


def test_main_writes_single_instance(tmp_path, capsys):
    out = tmp_path / "small.npz"
    assert main(["--out", str(out)]) == 0
    inst = load_instance(out)
    assert inst.meta["name"] == "small"
    assert "wrote" in capsys.readouterr().out


def test_cli_all_instances(config_dir, tmp_path):
    # point the configured outputs into tmp_path
    import yaml

    cfg_path = config_dir / "synthetic.yaml"
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    for name, spec in data["instances"].items():
        spec["out"] = str(tmp_path / f"{name}.npz")
    cfg_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-m", "wfo.data.synthetic", "--config", str(cfg_path), "--instance", "all"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert result.returncode == 0, result.stderr
    small, tiny = load_instance(tmp_path / "small.npz"), load_instance(tmp_path / "tiny.npz")
    assert small.n_cells == 196 and tiny.n_cells == 20


def test_cli_rejects_unknown_instance_and_out_with_all(tmp_path):
    with pytest.raises(SystemExit):
        main(["--instance", "huge"])
    with pytest.raises(SystemExit):
        main(["--instance", "all", "--out", str(tmp_path / "x.npz")])


# ---- Phase 4: medium instance, per-instance overrides, cell attributes, existing flags ----


def test_medium_instance_shape_overrides_and_flags(cfg):
    spec = cfg.instances["medium"]
    inst = generate_instance(cfg, "medium")
    assert (inst.n_cells, inst.n_heli, inst.n_engine, inst.n_tower) == (2500, 30, 80, 40)
    assert spec.n_cols * spec.cell_size_m == 100_000.0
    assert inst.heli_existing.tolist() == [True] * 4 + [False] * 26
    assert not inst.engine_existing.any() and inst.tower_existing.sum() == 8 and inst.tower_existing[:8].all()
    tr, vis = spec.travel, spec.visibility
    d = np.linalg.norm(inst.cell_xy[:, None] - inst.heli_xy[None], axis=-1)
    assert np.allclose(inst.T_h, tr.heli_setup_min + travel_minutes(d, tr.heli_speed_kmh))  # override used
    d = np.linalg.norm(inst.cell_xy[:, None] - inst.engine_xy[None], axis=-1)
    assert np.allclose(inst.T_a, tr.engine_setup_min + travel_minutes(d * tr.engine_detour_factor, tr.engine_speed_kmh))
    d = np.linalg.norm(inst.tower_xy[:, None] - inst.cell_xy[None], axis=-1)
    assert not inst.V[d > vis.tower_radius_m].any()
    assert _arrays_equal(inst, generate_instance(cfg, "medium"))


@pytest.mark.parametrize("name", ["small", "tiny", "medium"])
def test_cell_attributes_span_the_configured_ranges(cfg, name):
    inst = generate_instance(cfg, name)
    ca = cfg.cell_attributes
    assert inst.has_cell_attributes
    assert inst.cell_slope_deg.min() == pytest.approx(ca.slope_deg_range[0])
    assert inst.cell_slope_deg.max() == pytest.approx(ca.slope_deg_range[1])
    assert inst.cell_veg_score.min() == pytest.approx(ca.veg_score_range[0])
    assert inst.cell_veg_score.max() == pytest.approx(ca.veg_score_range[1])


def test_cell_attributes_do_not_change_other_arrays(cfg):
    # Same instance without the attribute draws: other arrays must be identical (drawn last).
    a = generate_instance(cfg, "small")
    ca = dataclasses.replace(cfg.cell_attributes, n_bumps=1)
    b = generate_instance(dataclasses.replace(cfg, cell_attributes=ca), "small")
    assert _arrays_equal(a, b)
    assert not np.array_equal(a.cell_slope_deg, b.cell_slope_deg)
