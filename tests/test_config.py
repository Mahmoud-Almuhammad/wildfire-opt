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
    "resources.yaml": C.load_resources,
    "phase6.yaml": C.load_phase6,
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
    p6 = C.load_phase6()
    assert p6.statistics.alpha is None
    with pytest.raises(ConfigError) as exc:
        C.require(p6.statistics.alpha, "phase6.yaml", "statistics.alpha")
    assert "phase6.yaml" in str(exc.value)
    assert "statistics.alpha" in str(exc.value)
    scen = C.load_scenarios()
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


def test_phase3_values_loaded():
    cfg = C.load_all()
    r = cfg.resources
    assert (r.helicopter.speed_kmh, r.helicopter.setup_min, r.helicopter.sensitivity_speeds_kmh) == (148.0, 10.0, (225.0,))
    assert (r.engine.setup_min, r.engine.offroad_speed_kmh, r.engine.speed_condition) == (5.0, 4.0, "medium")
    assert [r.engine.speed(c) for c in ("asphalt", "gravel", "forest")] == [50.0, 40.0, 25.0]
    assert r.engine.speeds_kmh["forest"] == {"good": 30.0, "medium": 25.0, "poor": 20.0}
    assert "path" in r.engine.exclude_highway and "footway" in r.engine.exclude_highway
    assert (r.tower.observer_height_m, r.tower.target_height_m, r.tower.max_distance_m) == (10.0, 100.0, 20000.0)
    assert r.candidates.helibase.max_slope_pct == 25.0 and r.candidates.helibase.max_elevation_m == 750.0
    m = cfg.scenarios.model
    assert (m.detection_delay_min.with_tower, m.detection_delay_min.without_tower) == (2.0, 10.0)
    assert m.detection_delay_min.without_tower_sensitivity == (5.0, 15.0)
    assert (m.coverage_threshold_min, m.coverage_threshold_sensitivity_min) == (15.0, (20.0,))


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
    ("region.yaml", "sub_regions", [{"name": "a", "label": "A"}], "sub_regions[0].districts"),
    ("region.yaml", "sub_regions", [{"name": "a", "label": "A", "districts": ["x", "x"]}], "sub_regions[0].districts"),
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
    ("algorithms.yaml", "encoding", "binary", "encoding"),
    ("algorithms.yaml", "nsga2.pop_size", 1, "nsga2.pop_size"),
    ("algorithms.yaml", "pso.velocity_init", "random", "pso.velocity_init"),
    ("algorithms.yaml", "tuning.grid.pso", {"inertia": [0.5]}, "tuning.grid.pso"),
    ("algorithms.yaml", "tuning.grid.ga", {"pop_size": []}, "tuning.grid.ga.pop_size"),
    ("algorithms.yaml", "budget_study.tolerance", 2.0, "budget_study.tolerance"),
    ("algorithms.yaml", "phase5b.budget_check.algorithms", ["ga", "sa"], "phase5b.budget_check.algorithms"),
    ("algorithms.yaml", "phase5b.budget_check.report_at", [10000, 200000], "phase5b.budget_check.report_at"),
    ("algorithms.yaml", "phase5b.budget_check.report_at", [10250], "phase5b.budget_check.report_at"),
    ("algorithms.yaml", "phase5b.seeded_pilot.algorithms", ["pso"], "phase5b.seeded_pilot.algorithms"),
    ("algorithms.yaml", "phase5b.edge_check.nsga2", {"swarm_size": [200]}, "phase5b.edge_check.nsga2"),
    ("scenarios.yaml", "scenarios.mugla_ref.normalisation", {"ideal": [1.0, 2.0], "nadir": [3.0, 1.0]},
     "scenarios.mugla_ref.normalisation.nadir"),
    ("synthetic.yaml", "instances.small.n_rows", "14", "instances.small.n_rows"),
    ("synthetic.yaml", "instances.small.seed", None, "instances.small.seed"),
    ("synthetic.yaml", "instances.small.n_rows", True, "instances.small.n_rows"),
    ("synthetic.yaml", "instances.small.n_heli", 0, None),  # set n_engine below too
    ("synthetic.yaml", "travel.engine_detour_factor", 0.9, "travel.engine_detour_factor"),
    ("synthetic.yaml", "instances.tiny.hotspots.sigma_m", [3.0, 1.0], "instances.tiny.hotspots.sigma_m"),
    ("synthetic.yaml", "instances.tiny.hotspots.sigma_m", [1.0], "instances.tiny.hotspots.sigma_m"),
    ("synthetic.yaml", "instances", {}, "instances"),
    ("resources.yaml", "helicopter.speed_kmh", 0, "helicopter.speed_kmh"),
    ("resources.yaml", "engine.speed_condition", "average", "engine.speed_condition"),
    ("resources.yaml", "engine.speeds_kmh.gravel", {"good": 50, "medium": 40}, "engine.speeds_kmh.gravel"),
    ("resources.yaml", "engine.speeds_kmh.forest.poor", -1, "engine.speeds_kmh.forest.poor"),
    ("resources.yaml", "engine.highway_classes.track", "dirt", "engine.highway_classes"),
    ("resources.yaml", "engine.exclude_highway", ["path", "track"], "engine.exclude_highway"),
    ("resources.yaml", "tower.min_visible_frac", 1.5, "tower.min_visible_frac"),
    ("resources.yaml", "candidates.helibase.road_classes", ["highway"], "candidates.helibase.road_classes"),
    ("resources.yaml", "candidates.helibase.excluded_classes", [111, 311], "candidates.helibase.excluded_classes"),
    ("resources.yaml", "candidates.engine.spacing_m", 0, "candidates.engine.spacing_m"),
    ("resources.yaml", "existing.helipad_regex", "(unclosed", "existing.helipad_regex"),
    ("resources.yaml", "roads.max_retries", 0, "roads.max_retries"),
    ("resources.yaml", "candidates.tower.selection", "best", "candidates.tower.selection"),
    ("scenarios.yaml", "model.burned_area.form", "linear", "model.burned_area.form"),
    ("scenarios.yaml", "model.burned_area.slope_cap_sensitivity", [None, -5.0], "model.burned_area.slope_cap_sensitivity[1]"),
    ("scenarios.yaml", "model.tower_constraint.reference", "half", "model.tower_constraint.reference"),
    ("scenarios.yaml", "scenarios.mugla_ref.K_a", -1, "scenarios.mugla_ref.K_a"),
    ("scenarios.yaml", "scenarios.mugla_ref.tower_coverage_min", 1.5, "scenarios.mugla_ref.tower_coverage_min"),
    ("scenarios.yaml", "phase4.scenarios", ["nowhere"], "phase4.scenarios"),
    ("scenarios.yaml", "phase4.top_frac", 0.0, "phase4.top_frac"),
    ("scenarios.yaml", "model.detection_delay_min.without_tower_sensitivity", [-5], 
     "model.detection_delay_min.without_tower_sensitivity[0]"),
    ("paths.yaml", "outputs.instance", _DELETE, "outputs.instance"),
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


def test_rel_paths_have_no_user_or_drive(tmp_path):
    cfg = C.load_all()
    assert cfg.rel(cfg.path("data/raw/kaggle")) == "data/raw/kaggle"
    assert cfg.rel("results/summary/x.json") == "results/summary/x.json"
    outside = tmp_path / "elsewhere.txt"
    assert cfg.rel(outside) == str(outside)  # outside the repo: unchanged


def test_phase4_values_loaded():
    scen = C.load_scenarios()
    ba = scen.model.burned_area
    assert (ba.form, ba.slope_coeff_per_deg, ba.slope_cap_deg, ba.slope_cap_sensitivity) == (
        "elliptical_slope_fuel", 0.069, 20.0, (None,))
    ref = scen.scenarios["mugla_ref"]
    assert (ref.K_h, ref.K_a, ref.K_t, ref.tower_coverage_min) == (12, 30, 28, None)
    assert scen.model.tower_constraint.reference == "existing"
    assert scen.phase4.pilot_seeds == (0, 1, 2) and scen.phase4.random_search_evaluations == 10000
    assert C.load_algorithms().encoding == "random_key"


def test_scenario_needs_a_vehicle(config_dir):
    path = config_dir / "scenarios.yaml"
    _mutate(path, "scenarios.mugla_ref.K_h", 0)
    _mutate(path, "scenarios.mugla_ref.K_a", 0)
    with pytest.raises(ConfigError, match="K_h \+ K_a must be at least 1") as exc:
        C.load_scenarios(path)
    assert exc.value.key == "scenarios.mugla_ref.K_h"


def test_phase5_values_loaded():
    alg = C.load_algorithms()
    assert alg.common.log_every_evaluations == 500 and alg.common.hv_reference == (1.1, 1.1)
    assert (alg.pso.chi, alg.pso.c1, alg.pso.c2) == (0.7298, 1.49618, 1.49618)
    assert alg.tuning.scenario == "synthetic_medium" and len(alg.tuning.seeds) == 10
    assert alg.tuning.grid.ga == {"pop_size": (50.0, 100.0, 200.0), "mutation_prob_var_per_n": (1.0, 5.0)}
    assert alg.budget_study.max_evaluations == 100000
    assert C.load_scenarios().experiment.n_weight_vectors == 5


def test_algorithms_scenarios_must_exist(config_dir):
    _mutate(config_dir / "algorithms.yaml", "tuning.scenario", "nowhere")
    with pytest.raises(ConfigError, match="tuning.scenario"):
        C.load_all(config_dir)


def test_phase5b_scenarios_must_exist(config_dir):
    _mutate(config_dir / "algorithms.yaml", "phase5b.seeded_pilot.scenario", "nowhere")
    with pytest.raises(ConfigError, match="phase5b.seeded_pilot.scenario"):
        C.load_all(config_dir)
