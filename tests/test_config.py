import dataclasses
from pathlib import Path

import pytest
import yaml

from wfo import config as C
from wfo.config import ConfigError

LOADERS = {
    "region.yaml": C.load_region,
    "risk.yaml": C.load_risk,
    "scenarios.yaml": C.load_scenarios,
    "algorithms.yaml": C.load_algorithms,
    "synthetic.yaml": C.load_synthetic,
    "paths.yaml": C.load_paths,
}

_DELETE = object()


def _mutate(path: Path, dotted: str, value) -> None:
    """Set (or delete, with _DELETE) a dotted key in a YAML file."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    *parents, last = dotted.split(".")
    node = data
    for p in parents:
        node = node[p]
    if value is _DELETE:
        del node[last]
    else:
        node[last] = value
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_all_real_configs_load():
    cfg = C.load_all()
    assert cfg.region.crs == "EPSG:32635"
    assert cfg.scenarios.experiment.n_runs == 20
    assert set(cfg.synthetic.instances) >= {"small", "tiny"}


def test_load_all_respects_env_var(config_dir, monkeypatch):
    monkeypatch.setenv(C.CONFIG_DIR_ENV, str(config_dir))
    assert C.default_config_dir() == config_dir
    C.load_all()


def test_lists_become_tuples_and_configs_are_frozen():
    syn = C.load_synthetic()
    assert isinstance(syn.instances["small"].hotspots.sigma_m, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        syn.travel.heli_speed_kmh = 1.0


def test_todo_placeholders_are_none_and_require_raises():
    scen = C.load_scenarios()
    assert scen.model.coverage_threshold_min is None
    with pytest.raises(ConfigError) as exc:
        C.require(scen.model.coverage_threshold_min, "scenarios.yaml", "model.coverage_threshold_min")
    assert "scenarios.yaml" in str(exc.value)
    assert "model.coverage_threshold_min" in str(exc.value)
    assert C.require(scen.experiment.n_runs, "scenarios.yaml", "experiment.n_runs") == 20


def test_phase2_values_loaded():
    cfg = C.load_all()
    assert cfg.region.name == "mugla"
    assert cfg.region.grid.cell_size_m == 1000.0
    assert cfg.risk.firms.years == range(2012, 2026)
    assert cfg.risk.landcover.class_scores[312] == 1.0
    assert set(cfg.risk.landcover.class_scores) <= set(cfg.risk.landcover.forest_classes)
    assert cfg.path(cfg.paths.outputs.grid) == cfg.root / "data/processed/grid.gpkg"
    assert cfg.risk.density.unit == "events"
    assert cfg.risk.density.kde_bandwidth_m == 5000.0
    assert (cfg.risk.weights.form, cfg.risk.weights.background_share) == ("density_background", 0.5)
    assert (cfg.risk.events.link_distance_m, cfg.risk.events.max_day_gap_days) == (1000.0, 1)
    assert cfg.risk.landcover.gee.asset == "COPERNICUS/CORINE/V20/100m/2018"


def test_cell_size_must_be_multiple_of_landcover_resolution(config_dir):
    _mutate(config_dir / "region.yaml", "grid.cell_size_m", 1050.0)
    with pytest.raises(ConfigError) as exc:
        C.load_all(config_dir)
    assert "region.yaml" in str(exc.value) and exc.value.key == "grid.cell_size_m"


INVALID_CASES = [
    # (file, dotted key to change, new value, key expected in the error)
    ("region.yaml", "crs", _DELETE, "crs"),
    ("region.yaml", "grid.cell_size_m", -5, "grid.cell_size_m"),
    ("region.yaml", "grid.cel_size_m", 1000, "grid.cel_size_m"),
    ("region.yaml", "crs", "EPSG:4326", "crs"),
    ("region.yaml", "crs", "not-a-crs", "crs"),
    ("region.yaml", "sub_regions", [{"name": "a"}], "sub_regions[0].admin_name"),
    ("risk.yaml", "firms.train_years", [2021, 2012], "firms.train_years"),
    ("risk.yaml", "weights", {"form": "weighted", "background_share": 0.5, "fire_density": 0, "slope": 0,
                              "vegetation": 0, "slope_stat": "mean"}, "weights.fire_density"),
    ("risk.yaml", "weights.form", "linear", "weights.form"),
    ("risk.yaml", "weights.background_share", 1.5, "weights.background_share"),
    ("risk.yaml", "weights.slope_stat", "median", "weights.slope_stat"),
    ("risk.yaml", "landcover.class_scores", {999: 0.5}, "landcover.class_scores"),
    ("risk.yaml", "landcover.sea_classes", [523, 312], "landcover.sea_classes"),
    ("risk.yaml", "landcover.pixel_values", "rgb", "landcover.pixel_values"),
    ("risk.yaml", "firms.url_template", "https://example.org/x.csv", "firms.url_template"),
    ("risk.yaml", "firms.validation_years", [2020, 2025], "firms.validation_years"),
    ("risk.yaml", "dem.url_template", "https://example.org/x.tif", "dem.url_template"),
    ("risk.yaml", "density.unit", "pixels", "density.unit"),
    ("risk.yaml", "calibration.test_years", [2018, 2022], "calibration.test_years"),
    ("risk.yaml", "calibration.fit_years", [2011, 2017], "calibration.fit_years"),
    ("risk.yaml", "calibration.test_years", [2017, 2021], "calibration.test_years"),
    ("risk.yaml", "calibration.hazard_variants", ["wind"], "calibration.hazard_variants"),
    ("risk.yaml", "calibration.background_shares", [1.5], "calibration.background_shares[0]"),
    ("risk.yaml", "events.link_distance_m", 0, "events.link_distance_m"),
    ("risk.yaml", "events.max_day_gap_days", -1, "events.max_day_gap_days"),
    ("risk.yaml", "events.max_day_gap_days", 1.5, "events.max_day_gap_days"),
    ("risk.yaml", "landcover.gee.project", "", "landcover.gee.project"),
    ("risk.yaml", "landcover.gee.asset", _DELETE, "landcover.gee.asset"),
    ("region.yaml", "boundary.osm_relation_id", -1, "boundary.osm_relation_id"),
    ("region.yaml", "boundary.osm_api_relation_url", "https://example.org/x", "boundary.osm_api_relation_url"),
    ("region.yaml", "grid.min_land_frac", 1.5, "grid.min_land_frac"),
    ("region.yaml", "grid.cell_size_m", None, "grid.cell_size_m"),
    ("paths.yaml", "outputs.grid", "", "outputs.grid"),
    ("paths.yaml", "raw.dem", _DELETE, "raw.dem"),
    ("risk.yaml", "landcover.class_scores", {311: 1.5}, "landcover.class_scores.311"),
    ("scenarios.yaml", "experiment.n_runs", _DELETE, "experiment.n_runs"),
    ("scenarios.yaml", "experiment.n_runs", 0, "experiment.n_runs"),
    ("scenarios.yaml", "experiment.n_runs", None, "experiment.n_runs"),
    ("scenarios.yaml", "experiment.budget_evaluations", 1.5, "experiment.budget_evaluations"),
    ("algorithms.yaml", "ga.crossover_prob", 1.5, "ga.crossover_prob"),
    ("algorithms.yaml", "pso", "x", "pso"),
    ("synthetic.yaml", "instances.small.n_rows", "14", "instances.small.n_rows"),
    ("synthetic.yaml", "instances.small.seed", None, "instances.small.seed"),
    ("synthetic.yaml", "instances.small.n_rows", True, "instances.small.n_rows"),
    ("synthetic.yaml", "instances.small.n_heli", 0, None),  # set n_engine below too
    ("synthetic.yaml", "travel.engine_detour_factor", 0.9, "travel.engine_detour_factor"),
    ("synthetic.yaml", "instances.tiny.hotspots.sigma_m", [3.0, 1.0], "instances.tiny.hotspots.sigma_m"),
    ("synthetic.yaml", "instances.tiny.hotspots.sigma_m", [1.0], "instances.tiny.hotspots.sigma_m"),
    ("synthetic.yaml", "instances", {}, "instances"),
]


@pytest.mark.parametrize("filename, dotted, value, expected_key", INVALID_CASES)
def test_invalid_config_names_file_and_key(config_dir, filename, dotted, value, expected_key):
    path = config_dir / filename
    _mutate(path, dotted, value)
    if expected_key is None:  # n_heli + n_engine == 0
        _mutate(path, "instances.small.n_engine", 0)
        expected_key = "instances.small.n_heli"
    with pytest.raises(ConfigError) as exc:
        LOADERS[filename](path)
    msg = str(exc.value)
    assert filename in msg
    assert f"key '{expected_key}'" in msg
    assert exc.value.key == expected_key


def test_invalid_yaml_names_file(config_dir):
    path = config_dir / "region.yaml"
    path.write_text("crs: [unclosed\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"region\.yaml.*invalid YAML"):
        C.load_region(path)


def test_missing_file_names_file(tmp_path):
    with pytest.raises(ConfigError, match=r"nope\.yaml.*not found"):
        C.load_region(tmp_path / "nope.yaml")


def test_top_level_must_be_mapping(config_dir):
    path = config_dir / "risk.yaml"
    path.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"risk\.yaml.*expected a mapping"):
        C.load_risk(path)
