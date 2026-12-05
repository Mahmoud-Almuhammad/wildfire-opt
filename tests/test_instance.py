import json

import numpy as np
import pytest

from wfo.model.instance import (
    FORMAT_VERSION,
    Instance,
    InstanceError,
    load_instance,
    make_meta,
    save_instance,
)


def make_arrays(n=6, n_heli=2, n_engine=3, n_tower=2, seed=0):
    rng = np.random.default_rng(seed)
    w = rng.random(n)
    return dict(
        w=w / w.sum(),
        cell_xy=rng.random((n, 2)) * 1000,
        T_h=rng.random((n, n_heli)) * 60,
        T_a=rng.random((n, n_engine)) * 60,
        V=rng.random((n_tower, n)) > 0.5,
        heli_xy=rng.random((n_heli, 2)) * 1000,
        engine_xy=rng.random((n_engine, 2)) * 1000,
        tower_xy=rng.random((n_tower, 2)) * 1000,
        cell_id=np.arange(n) + 100,
        heli_id=np.arange(n_heli),
        engine_id=np.arange(n_engine),
        tower_id=np.arange(n_tower),
        meta=make_meta("test", "EPSG:32635", "unit-test", seed, note=[1, 2]),
    )


def test_valid_instance_properties_and_dtypes():
    inst = Instance(**make_arrays())
    assert (inst.n_cells, inst.n_heli, inst.n_engine, inst.n_tower) == (6, 2, 3, 2)
    assert inst.w.dtype == np.float64 and inst.V.dtype == np.bool_
    assert inst.cell_id.dtype == np.int64
    assert not inst.T_h.flags.writeable
    with pytest.raises(ValueError):
        inst.T_h[0, 0] = 1.0


def test_constructor_copies_inputs():
    arrays = make_arrays()
    inst = Instance(**arrays)
    arrays["T_h"][0, 0] = 999.0
    arrays["meta"]["name"] = "changed"
    assert inst.T_h[0, 0] != 999.0
    assert inst.meta["name"] == "test"


def test_round_trip(tmp_path):
    inst = Instance(**make_arrays())
    path = save_instance(tmp_path / "sub" / "inst.npz", inst)
    loaded = load_instance(path)
    assert loaded.equals(inst)
    assert loaded.meta == inst.meta
    assert not loaded.w.flags.writeable


def test_round_trip_without_towers(tmp_path):
    inst = Instance(**make_arrays(n_tower=0))
    assert inst.V.shape == (0, inst.n_cells)
    assert inst.tower_xy.shape == (0, 2)
    assert inst.tower_id.shape == (0,)
    loaded = load_instance(save_instance(tmp_path / "no_tower.npz", inst))
    assert loaded.equals(inst)
    assert loaded.n_tower == 0


@pytest.mark.parametrize("zero", [{"n_heli": 0}, {"n_engine": 0}])
def test_one_vehicle_type_may_be_empty(zero, tmp_path):
    inst = Instance(**make_arrays(**zero))
    assert load_instance(save_instance(tmp_path / "x.npz", inst)).equals(inst)


def test_no_heli_and_no_engine_rejected():
    with pytest.raises(InstanceError, match="n_heli \\+ n_engine"):
        Instance(**make_arrays(n_heli=0, n_engine=0))


def _with(**changes):
    arrays = make_arrays()
    arrays.update(changes)
    return arrays


def _bad(field, value):
    arrays = make_arrays()
    arrays[field] = value(arrays[field]) if callable(value) else value
    return arrays


BAD_CASES = [
    # (field, change, expected text in the error)
    ("w", lambda a: a[:-1], "cell_xy"),
    ("w", lambda a: a.reshape(-1, 1), "w"),
    ("cell_xy", lambda a: a[:, :1], "cell_xy"),
    ("T_h", lambda a: a[:-1], "T_h"),
    ("T_h", lambda a: a[:, 0], "T_h"),
    ("T_a", lambda a: a.T, "T_a"),
    ("V", lambda a: a.T, "V"),
    ("heli_xy", lambda a: a[:-1], "heli_xy"),
    ("engine_xy", lambda a: a[:, :1], "engine_xy"),
    ("tower_xy", lambda a: a[:-1], "tower_xy"),
    ("T_h", lambda a: np.where(np.arange(a.size).reshape(a.shape) == 0, np.nan, a), "T_h: contains NaN"),
    ("T_a", lambda a: np.where(np.arange(a.size).reshape(a.shape) == 0, np.inf, a), "T_a: contains NaN or inf"),
    ("cell_xy", lambda a: np.where(np.arange(a.size).reshape(a.shape) == 0, np.nan, a), "cell_xy"),
    ("T_h", lambda a: a - 1000, "T_h: travel times must be >= 0"),
    ("T_a", lambda a: np.where(np.arange(a.size).reshape(a.shape) == 0, -1e-9, a), "T_a: travel times"),
    ("w", lambda a: a * 2, "sum to 1"),
    ("w", lambda a: np.where(np.arange(a.size) == 0, -a[1], a + a[1] / (a.size - 1)), "w: risk weights must be >= 0"),
    ("V", lambda a: a.astype(float), "V: expected a bool array"),
    ("T_h", lambda a: a.astype(str), "T_h: expected a numeric array"),
    ("cell_id", lambda a: a.astype(float), "cell_id: expected an integer array"),
    ("cell_id", lambda a: np.zeros_like(a), "cell_id: IDs must be unique"),
    ("heli_id", lambda a: a[:-1], "heli_id"),
    ("tower_id", lambda a: a.reshape(-1, 1), "tower_id"),
    ("engine_id", lambda a: np.append(a, 99), "engine_id"),
]


@pytest.mark.parametrize("field, change, expected", BAD_CASES)
def test_validation_rejects(field, change, expected):
    with pytest.raises(InstanceError, match=expected.replace("+", "\\+")):
        Instance(**_bad(field, change))


@pytest.mark.parametrize(
    "meta, expected",
    [
        ({"name": "x"}, "missing keys"),
        ("not a dict", "expected a dict"),
        ({**make_arrays()["meta"], "seed": 1.5}, "meta.seed"),
        ({**make_arrays()["meta"], "seed": True}, "meta.seed"),
        ({**make_arrays()["meta"], "created": "yesterday"}, "meta.created"),
        ({**make_arrays()["meta"], "name": ""}, "meta.name"),
        ({**make_arrays()["meta"], "extra": object()}, "not JSON-serialisable"),
    ],
)
def test_meta_validation(meta, expected):
    with pytest.raises(InstanceError, match=expected):
        Instance(**_with(meta=meta))


def test_seed_may_be_null_for_real_data():
    meta = make_meta("real", "EPSG:32635", "phase3", None)
    assert Instance(**_with(meta=meta)).meta["seed"] is None


def test_save_requires_npz_suffix(tmp_path):
    with pytest.raises(InstanceError, match=".npz"):
        save_instance(tmp_path / "inst.bin", Instance(**make_arrays()))


def test_load_rejects_wrong_version_and_missing_keys(tmp_path):
    inst = Instance(**make_arrays())
    arrays = inst.arrays()
    meta_json = np.array(json.dumps(inst.meta))

    p1 = tmp_path / "v99.npz"
    np.savez(p1, **arrays, meta_json=meta_json, format_version=np.array(FORMAT_VERSION + 98))
    with pytest.raises(InstanceError, match="v99.npz.*format_version"):
        load_instance(p1)

    p2 = tmp_path / "missing.npz"
    arrays.pop("cell_id")
    np.savez(p2, **arrays, meta_json=meta_json, format_version=np.array(FORMAT_VERSION))
    with pytest.raises(InstanceError, match="missing.npz.*cell_id"):
        load_instance(p2)


def test_load_validates_contents(tmp_path):
    inst = Instance(**make_arrays())
    arrays = {k: np.array(v) for k, v in inst.arrays().items()}
    arrays["T_a"][0, 0] = -5.0
    path = tmp_path / "bad.npz"
    np.savez(path, **arrays, meta_json=np.array(json.dumps(inst.meta)), format_version=np.array(FORMAT_VERSION))
    with pytest.raises(InstanceError, match="bad.npz.*T_a"):
        load_instance(path)


def test_load_refuses_pickled_objects(tmp_path):
    inst = Instance(**make_arrays())
    arrays = inst.arrays()
    path = tmp_path / "pickled.npz"
    np.savez(path, **arrays, meta_json=np.array([{"a": 1}], dtype=object), format_version=np.array(FORMAT_VERSION))
    with pytest.raises(InstanceError, match="pickled.npz"):
        load_instance(path)


def test_load_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_instance(tmp_path / "nope.npz")


# ---- format version 2: existing-facility flags --------------------------------


def test_flags_default_to_false_and_round_trip(tmp_path):
    inst = Instance(**make_arrays())
    assert inst.heli_existing.dtype == np.bool_ and not inst.heli_existing.any()
    assert inst.engine_existing.shape == (3,) and inst.tower_existing.shape == (2,)
    flagged = Instance(**make_arrays(), heli_existing=[True, False], tower_existing=np.array([False, True]))
    loaded = load_instance(save_instance(tmp_path / "v2.npz", flagged))
    assert loaded.equals(flagged)
    assert loaded.heli_existing.tolist() == [True, False] and loaded.tower_existing.tolist() == [False, True]
    with np.load(tmp_path / "v2.npz") as z:
        assert int(z["format_version"]) == FORMAT_VERSION == 3


def test_version_1_file_still_loads(tmp_path):
    inst = Instance(**make_arrays())
    v1 = {k: v for k, v in inst.arrays().items() if not k.endswith("_existing")}
    path = tmp_path / "v1.npz"
    np.savez(path, **v1, meta_json=np.array(json.dumps(inst.meta)), format_version=np.array(1))
    loaded = load_instance(path)
    assert loaded.equals(inst)
    assert not loaded.heli_existing.any() and loaded.engine_existing.shape == (3,)


def test_version_1_file_with_flags_is_rejected(tmp_path):
    inst = Instance(**make_arrays())
    path = tmp_path / "v1flags.npz"
    np.savez(path, **inst.arrays(), meta_json=np.array(json.dumps(inst.meta)), format_version=np.array(1))
    with pytest.raises(InstanceError, match="unexpected.*heli_existing"):
        load_instance(path)


@pytest.mark.parametrize("name, value, expected", [
    ("heli_existing", [True], "heli_existing: expected shape"),
    ("engine_existing", [1, 0, 1], "engine_existing: expected a bool array"),
    ("tower_existing", [[True, False]], "tower_existing: expected shape"),
])  # fmt: skip
def test_flag_validation(name, value, expected):
    with pytest.raises(InstanceError, match=expected):
        Instance(**make_arrays(), **{name: value})


# ---- format version 3: optional per-cell slope and vegetation -----------------


def test_cell_attributes_round_trip_and_default_none(tmp_path):
    plain = Instance(**make_arrays())
    assert plain.cell_slope_deg is None and plain.cell_veg_score is None and not plain.has_cell_attributes
    assert load_instance(save_instance(tmp_path / "plain.npz", plain)).equals(plain)
    inst = Instance(**make_arrays(), cell_slope_deg=np.arange(6.0), cell_veg_score=np.full(6, 0.5))
    loaded = load_instance(save_instance(tmp_path / "v3.npz", inst))
    assert loaded.equals(inst) and loaded.has_cell_attributes
    assert loaded.cell_slope_deg.tolist() == list(range(6)) and not loaded.cell_slope_deg.flags.writeable
    assert not loaded.equals(plain)


def test_version_2_file_loads_without_cell_attributes(tmp_path):
    inst = Instance(**make_arrays(), heli_existing=[True, False])
    path = tmp_path / "v2.npz"
    np.savez(path, **inst.arrays(), meta_json=np.array(json.dumps(inst.meta)), format_version=np.array(2))
    loaded = load_instance(path)
    assert loaded.equals(inst) and loaded.cell_slope_deg is None


def test_version_2_file_with_cell_attributes_is_rejected(tmp_path):
    inst = Instance(**make_arrays(), cell_slope_deg=np.ones(6), cell_veg_score=np.ones(6))
    path = tmp_path / "v2attrs.npz"
    np.savez(path, **inst.arrays(), meta_json=np.array(json.dumps(inst.meta)), format_version=np.array(2))
    with pytest.raises(InstanceError, match="unexpected.*cell_slope_deg"):
        load_instance(path)


@pytest.mark.parametrize("extra, expected", [
    ({"cell_slope_deg": np.ones(6)}, "both or neither"),
    ({"cell_slope_deg": np.ones(5), "cell_veg_score": np.ones(6)}, "cell_slope_deg: expected shape"),
    ({"cell_slope_deg": np.ones(6), "cell_veg_score": -np.ones(6)}, "cell_veg_score: values must be >= 0"),
    ({"cell_slope_deg": np.full(6, np.nan), "cell_veg_score": np.ones(6)}, "cell_slope_deg: contains NaN"),
])  # fmt: skip
def test_cell_attribute_validation(extra, expected):
    with pytest.raises(InstanceError, match=expected):
        Instance(**make_arrays(), **extra)
