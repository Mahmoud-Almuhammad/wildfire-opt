"""YAML configuration -> frozen dataclasses with validation.

Every file in configs/ has a schema here. Loading checks that

* every key in the schema is present (missing key -> error),
* no key outside the schema is present (typo -> error),
* every value has the declared type and passes its field check,
* cross-field rules in ``__post_init__`` hold.

Errors are :class:`ConfigError` and name the file and the dotted key, e.g.
``configs/region.yaml: key 'grid.cell_size_m': expected a number > 0, got -5``.

TODO convention: a value that is not known yet is written as ``null`` with a
``# TODO(Phase N)`` comment. Only fields typed ``Optional`` accept null. Code
that needs such a value calls :func:`require`, which raises if it is still null.

YAML lists become tuples so that configs are immutable; mappings stay dicts.
"""

from __future__ import annotations

import dataclasses
import os
import types
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional, Union, get_args, get_origin, get_type_hints

import yaml

CONFIG_DIR_ENV = "WFO_CONFIG_DIR"

REGION_FILE = "region.yaml"
RISK_FILE = "risk.yaml"
SCENARIOS_FILE = "scenarios.yaml"
ALGORITHMS_FILE = "algorithms.yaml"
SYNTHETIC_FILE = "synthetic.yaml"
PATHS_FILE = "paths.yaml"
RESOURCES_FILE = "resources.yaml"
PHASE6_FILE = "phase6.yaml"


# --------------------------------------------------------------------------
# Errors and field checks
# --------------------------------------------------------------------------


class ConfigError(ValueError):
    """Invalid or missing configuration. The message names the file and key."""

    def __init__(self, file: str | os.PathLike, key: str | None, message: str):
        self.file = str(file)
        self.key = key
        where = f"{self.file}: key '{key}'" if key else self.file
        super().__init__(f"{where}: {message}")


class _Invalid(Exception):
    """Raised inside ``__post_init__``; key is relative to the dataclass."""

    def __init__(self, key: str, message: str):
        self.key = key
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class Rule:
    description: str
    test: Callable[[Any], bool]


POSITIVE = Rule("a number > 0", lambda v: v > 0)
NON_NEGATIVE = Rule("a number >= 0", lambda v: v >= 0)
UNIT_INTERVAL = Rule("a number in [0, 1]", lambda v: 0 <= v <= 1)
AT_LEAST_ONE = Rule("a number >= 1", lambda v: v >= 1)
NON_EMPTY = Rule("a non-empty string", lambda v: len(v.strip()) > 0)


def checked(rule: Rule) -> Any:
    """Dataclass field with a value check (applied element-wise to sequences)."""
    return field(metadata={"check": rule})


def require(value: Any, file: str, key: str) -> Any:
    """Return ``value``; raise if it is a TODO placeholder (None)."""
    if value is None:
        raise ConfigError(
            file, key, "is a TODO placeholder (null); set it in the config before use"
        )
    return value


# --------------------------------------------------------------------------
# Generic builder
# --------------------------------------------------------------------------


def _join(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name


def _type_name(tp: Any) -> str:
    return {bool: "a boolean", int: "an integer", float: "a number", str: "a string"}.get(
        tp, getattr(tp, "__name__", str(tp))
    )


def _is_optional(tp: Any) -> bool:
    return get_origin(tp) in (Union, types.UnionType) and type(None) in get_args(tp)


def _convert(tp: Any, value: Any, file: str, key: str) -> Any:
    origin = get_origin(tp)

    if origin in (Union, types.UnionType):
        args = [a for a in get_args(tp) if a is not type(None)]
        if value is None:
            if _is_optional(tp):
                return None
        if len(args) != 1:
            raise TypeError(f"unsupported union type {tp} for {key}")
        return _convert(args[0], value, file, key)

    if value is None:
        raise ConfigError(
            file, key, "is null, but this key is required (only optional keys may be TODO)"
        )

    if tp is Any:
        return value

    if dataclasses.is_dataclass(tp):
        return _build(tp, value, file, key)

    if tp is bool:
        if not isinstance(value, bool):
            raise ConfigError(file, key, f"expected a boolean, got {value!r}")
        return value

    if tp is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(file, key, f"expected an integer, got {value!r}")
        return value

    if tp is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigError(file, key, f"expected a number, got {value!r}")
        return float(value)

    if tp is str:
        if not isinstance(value, str):
            raise ConfigError(file, key, f"expected a string, got {value!r}")
        return value

    if origin is tuple:
        if not isinstance(value, (list, tuple)):
            raise ConfigError(file, key, f"expected a list, got {value!r}")
        args = get_args(tp)
        if len(args) == 2 and args[1] is Ellipsis:
            item_types = [args[0]] * len(value)
        else:
            if len(value) != len(args):
                raise ConfigError(
                    file, key, f"expected a list of {len(args)} items, got {len(value)}"
                )
            item_types = list(args)
        return tuple(
            _convert(t, v, file, f"{key}[{i}]") for i, (t, v) in enumerate(zip(item_types, value))
        )

    if origin is dict:
        if not isinstance(value, dict):
            raise ConfigError(file, key, f"expected a mapping, got {value!r}")
        key_type, value_type = get_args(tp)
        return {
            _convert(key_type, k, file, f"{key}.{k}"): _convert(value_type, v, file, f"{key}.{k}")
            for k, v in value.items()
        }

    raise TypeError(f"unsupported type {tp} for {key}")


def _apply_rule(rule: Rule, value: Any, file: str, key: str) -> None:
    if value is None:
        return
    if isinstance(value, tuple):
        for i, v in enumerate(value):
            _apply_rule(rule, v, file, f"{key}[{i}]")
        return
    if isinstance(value, dict):
        for k, v in value.items():
            _apply_rule(rule, v, file, f"{key}.{k}")
        return
    if not rule.test(value):
        raise ConfigError(file, key, f"expected {rule.description}, got {value!r}")


def _build(cls: type, data: Any, file: str, path: str = "") -> Any:
    if not isinstance(data, dict):
        raise ConfigError(file, path or None, f"expected a mapping, got {data!r}")
    hints = get_type_hints(cls)
    fields = {f.name: f for f in dataclasses.fields(cls)}

    unknown = sorted(set(data) - set(fields), key=str)
    if unknown:
        raise ConfigError(file, _join(path, str(unknown[0])), "unknown key (typo?)")

    kwargs = {}
    for name, f in fields.items():
        key = _join(path, name)
        if name not in data:
            raise ConfigError(file, key, "missing key")
        value = _convert(hints[name], data[name], file, key)
        rule = f.metadata.get("check")
        if rule is not None:
            _apply_rule(rule, value, file, key)
        kwargs[name] = value

    try:
        return cls(**kwargs)
    except _Invalid as exc:
        raise ConfigError(file, _join(path, exc.key), exc.message) from None


def _load_yaml(path: Path) -> Any:
    if not path.is_file():
        raise ConfigError(path, None, "config file not found")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(path, None, f"invalid YAML: {exc}") from None
    return {} if data is None else data


def _check_range(rng: tuple | None, key: str) -> None:
    if rng is not None and rng[0] > rng[1]:
        raise _Invalid(key, f"range start {rng[0]} is greater than end {rng[1]}")


# --------------------------------------------------------------------------
# region.yaml
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class BoundaryConfig:
    source: str = checked(NON_EMPTY)
    admin_name: str = checked(NON_EMPTY)
    osm_query: str = checked(NON_EMPTY)
    osm_relation_id: int = checked(POSITIVE)
    osm_api_relation_url: str = checked(NON_EMPTY)
    district_role: str = checked(NON_EMPTY)
    expected_districts: int = checked(POSITIVE)
    http_user_agent: str = checked(NON_EMPTY)
    max_retries: int = checked(AT_LEAST_ONE)
    retry_backoff_s: float = checked(NON_NEGATIVE)

    def __post_init__(self) -> None:
        if "{id}" not in self.osm_api_relation_url:
            raise _Invalid("osm_api_relation_url", "must contain the placeholder {id}")


@dataclass(frozen=True)
class SubRegionConfig:
    """A group of districts (names as in admin.gpkg, layer districts) that forms one Phase 6 planning unit."""

    name: str = checked(NON_EMPTY)
    label: str = checked(NON_EMPTY)
    districts: tuple[str, ...] = checked(NON_EMPTY)

    def __post_init__(self) -> None:
        if not self.districts or len(set(self.districts)) != len(self.districts):
            raise _Invalid("districts", f"needs at least one district, no duplicates (got {list(self.districts)})")


@dataclass(frozen=True)
class GridConfig:
    cell_size_m: float = checked(POSITIVE)
    min_forest_frac: float = checked(UNIT_INTERVAL)
    min_land_frac: float = checked(UNIT_INTERVAL)


@dataclass(frozen=True)
class RegionConfig:
    name: str = checked(NON_EMPTY)
    crs: str
    boundary: BoundaryConfig
    sub_regions: tuple[SubRegionConfig, ...]
    grid: GridConfig

    def __post_init__(self) -> None:
        from pyproj import CRS
        from pyproj.exceptions import CRSError

        try:
            crs = CRS.from_user_input(self.crs)
        except CRSError as exc:
            raise _Invalid("crs", f"not a valid CRS ({exc})") from None
        if not crs.is_projected:
            raise _Invalid("crs", f"{self.crs} is not a projected CRS (distances must be metres)")
        names = [s.name for s in self.sub_regions]
        if len(names) != len(set(names)):
            raise _Invalid("sub_regions", f"duplicate sub-region names in {names}")
        districts = [d for s in self.sub_regions for d in s.districts]
        if len(districts) != len(set(districts)):
            raise _Invalid("sub_regions", f"a district is in more than one sub-region: {districts}")


# --------------------------------------------------------------------------
# risk.yaml
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class FirmsConfig:
    products: tuple[str, ...]
    satellites: tuple[str, ...] = checked(NON_EMPTY)
    train_years: tuple[int, int]
    validation_years: tuple[int, int]
    keep_types: tuple[int, ...]
    drop_low_confidence: bool
    low_confidence_values: tuple[str, ...] = checked(NON_EMPTY)
    url_template: str = checked(NON_EMPTY)
    file_glob: str = checked(NON_EMPTY)
    buffer_bandwidths: float = checked(NON_NEGATIVE)
    wildland_radius_m: float = checked(POSITIVE)
    wildland_min_frac: float = checked(UNIT_INTERVAL)
    persistence_bin_m: float = checked(POSITIVE)
    persistence_top_n: int = checked(POSITIVE)

    def __post_init__(self) -> None:
        _check_range(self.train_years, "train_years")
        _check_range(self.validation_years, "validation_years")
        if self.train_years[1] >= self.validation_years[0]:
            raise _Invalid("validation_years", "validation years must start after the training years")
        if "{year}" not in self.url_template:
            raise _Invalid("url_template", "must contain the placeholder {year}")

    @property
    def years(self) -> range:
        """All years from the first training year to the last validation year."""
        return range(self.train_years[0], self.validation_years[1] + 1)


@dataclass(frozen=True)
class EventsConfig:
    link_distance_m: float = checked(POSITIVE)
    max_day_gap_days: int = checked(NON_NEGATIVE)
    report_top_n: int = checked(POSITIVE)


PIXEL_VALUE_ENCODINGS = ("grid_code", "clc_code")


@dataclass(frozen=True)
class GeeConfig:
    project: str = checked(NON_EMPTY)
    asset: str = checked(NON_EMPTY)
    version: str = checked(NON_EMPTY)
    band: str = checked(NON_EMPTY)
    max_split_depth: int = checked(NON_NEGATIVE)


@dataclass(frozen=True)
class LandcoverConfig:
    source: str = checked(NON_EMPTY)
    path: str = checked(NON_EMPTY)
    pixel_values: str
    resolution_m: float = checked(POSITIVE)
    forest_classes: tuple[int, ...]
    sea_classes: tuple[int, ...]
    class_scores: dict[int, float] = checked(UNIT_INTERVAL)
    gee: GeeConfig

    def __post_init__(self) -> None:
        if self.pixel_values not in PIXEL_VALUE_ENCODINGS:
            raise _Invalid("pixel_values", f"must be one of {PIXEL_VALUE_ENCODINGS}, got {self.pixel_values!r}")
        if not self.forest_classes:
            raise _Invalid("forest_classes", "at least one class is required")
        overlap = set(self.forest_classes) & set(self.sea_classes)
        if overlap:
            raise _Invalid("sea_classes", f"classes {sorted(overlap)} are also in forest_classes")
        extra = set(self.class_scores) - set(self.forest_classes)
        if extra:
            raise _Invalid("class_scores", f"classes {sorted(extra)} are not in forest_classes")


@dataclass(frozen=True)
class DemConfig:
    source: str = checked(NON_EMPTY)
    url_template: str = checked(NON_EMPTY)
    resolution_m: float = checked(POSITIVE)
    resampling: str = checked(NON_EMPTY)

    def __post_init__(self) -> None:
        if "{name}" not in self.url_template:
            raise _Invalid("url_template", "must contain the placeholder {name}")


DENSITY_UNITS = ("events", "detections")


@dataclass(frozen=True)
class DensityConfig:
    kde_bandwidth_m: float = checked(POSITIVE)
    unit: str

    def __post_init__(self) -> None:
        if self.unit not in DENSITY_UNITS:
            raise _Invalid("unit", f"must be one of {DENSITY_UNITS}, got {self.unit!r}")


SLOPE_STATS = ("mean", "max")
WEIGHT_FORMS = ("density_background", "weighted")


@dataclass(frozen=True)
class RiskWeightsConfig:
    form: str
    background_share: float = checked(UNIT_INTERVAL)
    fire_density: float = checked(NON_NEGATIVE)
    slope: float = checked(NON_NEGATIVE)
    vegetation: float = checked(NON_NEGATIVE)
    slope_stat: str

    def __post_init__(self) -> None:
        if self.form not in WEIGHT_FORMS:
            raise _Invalid("form", f"must be one of {WEIGHT_FORMS}, got {self.form!r}")
        if self.fire_density + self.slope + self.vegetation <= 0:
            raise _Invalid("fire_density", "risk weights must not all be zero")
        if self.slope_stat not in SLOPE_STATS:
            raise _Invalid("slope_stat", f"must be one of {SLOPE_STATS}, got {self.slope_stat!r}")


@dataclass(frozen=True)
class KaggleConfig:
    file_glob: str = checked(NON_EMPTY)
    satellites: tuple[str, ...] = checked(NON_EMPTY)
    match_radius_m: float = checked(POSITIVE)


HAZARD_VARIANTS = ("slope", "vegetation", "slope_vegetation")


@dataclass(frozen=True)
class CalibrationConfig:
    fit_years: tuple[int, int]
    test_years: tuple[int, int]
    exclude_years: tuple[int, ...]
    density_bandwidths_m: tuple[float, ...] = checked(POSITIVE)
    background_shares: tuple[float, ...] = checked(UNIT_INTERVAL)
    hazard_variants: tuple[str, ...]
    combined_density_weights: tuple[float, ...] = checked(UNIT_INTERVAL)
    combined_bandwidths_m: tuple[float, ...] = checked(POSITIVE)
    capture_top_fracs: tuple[float, ...] = checked(UNIT_INTERVAL)
    bootstrap_resamples: int = checked(POSITIVE)
    ci_level: float = checked(UNIT_INTERVAL)
    seed: int = checked(NON_NEGATIVE)
    curve_points: int = checked(POSITIVE)

    def __post_init__(self) -> None:
        _check_range(self.fit_years, "fit_years")
        _check_range(self.test_years, "test_years")
        if self.fit_years[1] >= self.test_years[0]:
            raise _Invalid("test_years", "the test window must start after the fit window")
        bad = set(self.hazard_variants) - set(HAZARD_VARIANTS)
        if bad:
            raise _Invalid("hazard_variants", f"unknown variants {sorted(bad)}; allowed {HAZARD_VARIANTS}")


@dataclass(frozen=True)
class RiskConfig:
    firms: FirmsConfig
    events: EventsConfig
    landcover: LandcoverConfig
    dem: DemConfig
    density: DensityConfig
    weights: RiskWeightsConfig
    kaggle: KaggleConfig
    calibration: CalibrationConfig

    def __post_init__(self) -> None:
        lo, hi = self.firms.train_years
        c = self.calibration
        if c.fit_years[0] < lo or c.test_years[1] > hi:
            raise _Invalid(
                "calibration.test_years" if c.test_years[1] > hi else "calibration.fit_years",
                f"calibration windows {c.fit_years}, {c.test_years} must lie inside firms.train_years "
                f"{self.firms.train_years}; validation years are never used for calibration",
            )


# --------------------------------------------------------------------------
# scenarios.yaml
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DetectionDelayConfig:
    with_tower: Optional[float] = checked(NON_NEGATIVE)
    without_tower: Optional[float] = checked(NON_NEGATIVE)
    without_tower_sensitivity: tuple[float, ...] = checked(NON_NEGATIVE)


BURNED_AREA_FORMS = ("elliptical_slope_fuel",)
TOWER_REFERENCES = ("existing",)


@dataclass(frozen=True)
class BurnedAreaConfig:
    """A_i(t) = (g_i t)^2 with g_i = v_i s_i / mean(v s), s_i = exp(coeff * min(slope_i, cap)),
    v_i = veg_i / mean(veg) (means over the instance's cells). cap None = no cap."""

    form: str = checked(Rule(f"one of {BURNED_AREA_FORMS}", lambda v: v in BURNED_AREA_FORMS))
    slope_coeff_per_deg: float = checked(POSITIVE)
    slope_cap_deg: Optional[float] = checked(POSITIVE)
    slope_cap_sensitivity: tuple[Optional[float], ...] = checked(POSITIVE)


@dataclass(frozen=True)
class TowerConstraintConfig:
    reference: str = checked(Rule(f"one of {TOWER_REFERENCES}", lambda v: v in TOWER_REFERENCES))


@dataclass(frozen=True)
class ModelConfig:
    detection_delay_min: DetectionDelayConfig
    burned_area: BurnedAreaConfig
    coverage_threshold_min: Optional[float] = checked(POSITIVE)
    coverage_threshold_sensitivity_min: tuple[float, ...] = checked(POSITIVE)
    tower_constraint: TowerConstraintConfig


@dataclass(frozen=True)
class NormalisationConfig:
    """Fixed per-scenario objective bounds (f1, f2) for scalarisation and HV (decisions.md 2026-12-07)."""

    ideal: tuple[float, float]
    nadir: tuple[float, float]

    def __post_init__(self) -> None:
        if any(n <= i for i, n in zip(self.ideal, self.nadir)):
            raise _Invalid("nadir", f"must exceed ideal component-wise (ideal {self.ideal}, nadir {self.nadir})")


@dataclass(frozen=True)
class ProblemScenarioConfig:
    """One problem = an instance file + selection counts per type."""

    instance: str = checked(NON_EMPTY)
    K_h: int = checked(NON_NEGATIVE)
    K_a: int = checked(NON_NEGATIVE)
    K_t: int = checked(NON_NEGATIVE)
    tower_coverage_min: Optional[float] = checked(UNIT_INTERVAL)  # None = from tower_constraint.reference
    normalisation: Optional[NormalisationConfig]  # None = not computed yet

    def __post_init__(self) -> None:
        if self.K_h + self.K_a < 1:
            raise _Invalid("K_h", "K_h + K_a must be at least 1 (a vehicle is needed for arrival times)")


@dataclass(frozen=True)
class Phase4Config:
    scenarios: tuple[str, ...]
    seed: int = checked(NON_NEGATIVE)
    n_random: int = checked(POSITIVE)
    top_frac: float = checked(Rule("a number in (0, 1]", lambda v: 0 < v <= 1))
    pilot_evaluations: int = checked(POSITIVE)
    pilot_seeds: tuple[int, ...] = checked(NON_NEGATIVE)
    random_search_evaluations: int = checked(POSITIVE)


@dataclass(frozen=True)
class ExperimentConfig:
    n_runs: int = checked(POSITIVE)
    budget_evaluations: Optional[int] = checked(POSITIVE)
    n_weight_vectors: Optional[int] = checked(POSITIVE)


@dataclass(frozen=True)
class ScenariosConfig:
    model: ModelConfig
    scenarios: dict[str, ProblemScenarioConfig]
    experiment: ExperimentConfig
    phase4: Phase4Config

    def __post_init__(self) -> None:
        unknown = [n for n in self.phase4.scenarios if n not in self.scenarios]
        if unknown:
            raise _Invalid("phase4.scenarios", f"{unknown} not in scenarios {sorted(self.scenarios)}")


# --------------------------------------------------------------------------
# algorithms.yaml
# --------------------------------------------------------------------------


ENCODINGS = ("random_key",)
ALGORITHMS = ("ga", "nsga2", "pso")


@dataclass(frozen=True)
class CommonAlgorithmConfig:
    log_every_evaluations: int = checked(POSITIVE)
    hv_reference: tuple[float, float] = checked(POSITIVE)
    normalisation_n_random: int = checked(POSITIVE)
    normalisation_seed: int = checked(NON_NEGATIVE)


@dataclass(frozen=True)
class GeneticConfig:
    """Shared by GA and NSGA-II (same operators; roadmap Phase 5)."""

    pop_size: Optional[int] = checked(Rule("an integer >= 2", lambda v: v >= 2))
    crossover_prob: float = checked(UNIT_INTERVAL)
    crossover_eta: float = checked(POSITIVE)
    crossover_prob_var: float = checked(UNIT_INTERVAL)
    mutation_eta: float = checked(POSITIVE)
    mutation_prob: float = checked(UNIT_INTERVAL)
    mutation_prob_var_per_n: Optional[float] = checked(POSITIVE)
    eliminate_duplicates: bool


@dataclass(frozen=True)
class PSOConfig:
    implementation: str = checked(Rule("'own'", lambda v: v == "own"))
    chi: float = checked(POSITIVE)
    c1: float = checked(NON_NEGATIVE)
    c2: float = checked(NON_NEGATIVE)
    swarm_size: Optional[int] = checked(Rule("an integer >= 2", lambda v: v >= 2))
    velocity_clamp: Optional[float] = checked(POSITIVE)
    velocity_init: str = checked(Rule("'zero'", lambda v: v == "zero"))


@dataclass(frozen=True)
class TuningGridConfig:
    ga: dict[str, tuple[float, ...]]
    nsga2: dict[str, tuple[float, ...]]
    pso: dict[str, tuple[float, ...]]

    def __post_init__(self) -> None:
        allowed = {"ga": {"pop_size", "mutation_prob_var_per_n"}, "nsga2": {"pop_size", "mutation_prob_var_per_n"},
                   "pso": {"swarm_size", "velocity_clamp"}}
        for alg, keys in allowed.items():
            grid = getattr(self, alg)
            bad = set(grid) - keys
            if bad:
                raise _Invalid(alg, f"unknown grid keys {sorted(bad)}; allowed {sorted(keys)}")
            for k, vals in grid.items():
                if not vals or any(v <= 0 for v in vals):
                    raise _Invalid(f"{alg}.{k}", "needs at least one value, all > 0")


@dataclass(frozen=True)
class TuningConfig:
    scenario: str = checked(NON_EMPTY)
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)
    budget: int = checked(POSITIVE)
    grid: TuningGridConfig


@dataclass(frozen=True)
class BudgetStudyConfig:
    max_evaluations: int = checked(POSITIVE)
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)
    tolerance: float = checked(UNIT_INTERVAL)
    round_to: int = checked(POSITIVE)


@dataclass(frozen=True)
class FinalRunsConfig:
    scenarios: tuple[str, ...]
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)


SEARCHERS = ("ga", "nsga2", "pso")


def _check_algorithms(names: tuple[str, ...], allowed: tuple[str, ...], key: str) -> None:
    bad = [n for n in names if n not in allowed]
    if not names or bad or len(set(names)) != len(names):
        raise _Invalid(key, f"needs distinct values from {allowed}, got {list(names)}")


@dataclass(frozen=True)
class BudgetCheckConfig:
    """Phase 5b: HV / best objectives vs evaluations on a non-tuning scenario, reported at ``report_at``."""
    scenario: str = checked(NON_EMPTY)
    algorithms: tuple[str, ...]
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)
    max_evaluations: int = checked(POSITIVE)
    report_at: tuple[int, ...] = checked(POSITIVE)

    def __post_init__(self) -> None:
        _check_algorithms(self.algorithms, SEARCHERS, "algorithms")
        if not self.report_at or max(self.report_at) > self.max_evaluations:
            raise _Invalid("report_at", f"needs values <= max_evaluations ({self.max_evaluations})")


@dataclass(frozen=True)
class SeededPilotConfig:
    """Phase 5b diagnostic: one initial individual encodes the greedy selection."""
    scenario: str = checked(NON_EMPTY)
    algorithms: tuple[str, ...]
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)
    budget: int = checked(POSITIVE)

    def __post_init__(self) -> None:
        _check_algorithms(self.algorithms, ("ga", "nsga2"), "algorithms")


@dataclass(frozen=True)
class Phase5bConfig:
    edge_check: TuningGridConfig   # extra values, each tried alone with the other keys at the current choice
    budget_check: BudgetCheckConfig
    seeded_pilot: SeededPilotConfig


@dataclass(frozen=True)
class AlgorithmsConfig:
    encoding: str = checked(Rule(f"one of {ENCODINGS}", lambda v: v in ENCODINGS))
    common: CommonAlgorithmConfig
    ga: GeneticConfig
    nsga2: GeneticConfig
    pso: PSOConfig
    tuning: TuningConfig
    budget_study: BudgetStudyConfig
    final_runs: FinalRunsConfig
    phase5b: Phase5bConfig

    def __post_init__(self) -> None:
        every = self.common.log_every_evaluations
        bad = [b for b in self.phase5b.budget_check.report_at if b % every]
        if bad:
            raise _Invalid("phase5b.budget_check.report_at", f"{bad} are not multiples of common.log_every_evaluations ({every})")


# --------------------------------------------------------------------------
# phase6.yaml
# --------------------------------------------------------------------------


COUNT_TYPES = ("heli", "engine", "tower")
COUNT_ANCHORS = ("existing", "reference_share")


@dataclass(frozen=True)
class ConstructionConfig:
    """Rules for building the Phase 6 sub-region instances from the reference scenario.

    K of a type at a level = round_half_up(factor[level][type] x anchor[type]), at least 1, at most the candidates of
    the type; anchor 'existing' = the sub-region's existing sites of the type, 'reference_share' = the reference
    scenario's K of the type x the sub-region's share of total w (unrounded)."""

    reference_scenario: str = checked(NON_EMPTY)
    count_anchors: dict[str, str] = checked(Rule(f"one of {COUNT_ANCHORS}", lambda v: v in COUNT_ANCHORS))
    resource_levels: dict[str, dict[str, float]] = checked(POSITIVE)
    adjacency_tolerance_m: float = checked(NON_NEGATIVE)
    min_candidates_per_type: int = checked(AT_LEAST_ONE)
    min_validation_events: int = checked(NON_NEGATIVE)
    validation_split: str = checked(NON_EMPTY)
    normalisation_n_tower_anchored: int = checked(NON_NEGATIVE)
    normalisation_tower_anchored_seed: int = checked(NON_NEGATIVE)
    min_feasible_reference: int = checked(AT_LEAST_ONE)

    def __post_init__(self) -> None:
        if set(self.count_anchors) != set(COUNT_TYPES):
            raise _Invalid("count_anchors", f"needs exactly the types {COUNT_TYPES}")
        if not self.resource_levels:
            raise _Invalid("resource_levels", "needs at least one level")
        for lv, f in self.resource_levels.items():
            if set(f) != set(COUNT_TYPES):
                raise _Invalid(f"resource_levels.{lv}", f"needs exactly the types {COUNT_TYPES}")
        rows = [tuple(f[t] for t in COUNT_TYPES) for f in self.resource_levels.values()]
        for i, t in enumerate(COUNT_TYPES):
            col = [r[i] for r in rows]
            if col != sorted(col):
                raise _Invalid("resource_levels", f"{t} factors must not decrease in the level order, got {col}")
        if len(set(rows)) != len(rows):
            raise _Invalid("resource_levels", "two levels have the same factors")


@dataclass(frozen=True)
class Phase6InstanceConfig:
    name: str = checked(NON_EMPTY)
    sub_region: str = checked(NON_EMPTY)
    level: str = checked(NON_EMPTY)


ARM_BUDGETS = ("B", "B_minus_greedy", "none")
DETERMINISTIC_METHODS = ("greedy", "existing_anchored")
RUNNER_METHODS = ("ga", "nsga2", "pso", "random_search") + DETERMINISTIC_METHODS


@dataclass(frozen=True)
class ArmConfig:
    """One pre-registered arm: methods, budget rule, optional greedy-seeded start, role in the main tests."""

    algorithms: tuple[str, ...]
    budget: str = checked(Rule(f"one of {ARM_BUDGETS}", lambda v: v in ARM_BUDGETS))
    seeded_with: Optional[str] = checked(Rule("'greedy'", lambda v: v == "greedy"))
    main_tests: bool
    instances: Optional[tuple[str, ...]]  # None = the Phase 6 instances; else scenario names (scenarios.yaml)
    seeds: Optional[tuple[int, ...]]      # None = the Phase 6 seeds

    def __post_init__(self) -> None:
        _check_algorithms(self.algorithms, RUNNER_METHODS, "algorithms")
        if self.instances is not None and (not self.instances or len(set(self.instances)) != len(self.instances)):
            raise _Invalid("instances", f"needs distinct scenario names or null, got {list(self.instances)}")
        if self.seeds is not None:
            if not self.seeds or len(set(self.seeds)) != len(self.seeds) or min(self.seeds) < 0:
                raise _Invalid("seeds", f"needs distinct seeds >= 0 or null, got {list(self.seeds)}")
        det = [a in DETERMINISTIC_METHODS for a in self.algorithms]
        if any(det) and not all(det):
            raise _Invalid("algorithms", "do not mix deterministic and stochastic methods in one arm")
        if all(det) and (self.budget != "none" or self.seeded_with is not None):
            raise _Invalid("budget", "deterministic methods take budget 'none' and no seeding")
        if not any(det) and self.budget == "none":
            raise _Invalid("budget", "stochastic methods need a budget rule")
        if self.seeded_with is not None:
            _check_algorithms(self.algorithms, ("ga", "nsga2"), "algorithms")
            if self.budget != "B_minus_greedy":
                raise _Invalid("budget", "a greedy-seeded arm uses 'B_minus_greedy'")
        elif self.budget == "B_minus_greedy":
            raise _Invalid("budget", "'B_minus_greedy' is only for a greedy-seeded arm")


@dataclass(frozen=True)
class MetricsConfig:
    primary: str = checked(NON_EMPTY)
    secondary: tuple[str, ...] = checked(NON_EMPTY)
    greedy_relations: tuple[str, ...] = checked(NON_EMPTY)


@dataclass(frozen=True)
class StatisticsConfig:
    metric: str = checked(NON_EMPTY)
    per_instance_test: str = checked(NON_EMPTY)
    per_instance_alternative: str = checked(NON_EMPTY)
    per_instance_pairs: str = checked(NON_EMPTY)
    correction: str = checked(NON_EMPTY)
    correction_family: str = checked(NON_EMPTY)
    effect_size: str = checked(NON_EMPTY)
    across_instances_test: str = checked(NON_EMPTY)
    across_instances_statistic: str = checked(NON_EMPTY)
    post_hoc: str = checked(NON_EMPTY)
    alpha: Optional[float] = checked(Rule("a number in (0, 1)", lambda v: 0 < v < 1))


VALIDATION_METRICS = ("mean_t", "median_t", "share_within_threshold", "mean_A")
VALIDATION_SELECTIONS = ("min_f1", "min_f2")
ALPHA = Rule("a number in (0, 1)", lambda v: 0 < v < 1)


@dataclass(frozen=True)
class PairedValidationConfig:
    level: str = checked(NON_EMPTY)
    arm: str = checked(NON_EMPTY)
    algorithm: str = checked(NON_EMPTY)
    against: str = checked(NON_EMPTY)
    test: str = checked(Rule("'wilcoxon_signed_rank'", lambda v: v == "wilcoxon_signed_rank"))
    alternative: str = checked(Rule("'two-sided'", lambda v: v == "two-sided"))
    zero_method: str = checked(Rule("one of wilcox, pratt, zsplit", lambda v: v in ("wilcox", "pratt", "zsplit")))
    pooled_and_per_instance: bool
    alpha: float = checked(ALPHA)


@dataclass(frozen=True)
class UniformWValidationConfig:
    arm: str = checked(NON_EMPTY)
    against_arm: str = checked(NON_EMPTY)
    algorithm: str = checked(NON_EMPTY)
    metric: str = checked(Rule(f"one of {VALIDATION_METRICS}", lambda v: v in VALIDATION_METRICS))
    selection: str = checked(Rule(f"one of {VALIDATION_SELECTIONS}", lambda v: v in VALIDATION_SELECTIONS))
    test: str = checked(Rule("'mann_whitney_u'", lambda v: v == "mann_whitney_u"))
    alternative: str = checked(Rule("'two-sided'", lambda v: v == "two-sided"))
    correction: str = checked(Rule("'holm'", lambda v: v == "holm"))
    correction_family: str = checked(NON_EMPTY)
    alpha: float = checked(ALPHA)


@dataclass(frozen=True)
class ValidationConfig:
    split: str = checked(NON_EMPTY)
    selections: tuple[str, ...]
    metrics: tuple[str, ...]
    paired: PairedValidationConfig
    uniform_w: UniformWValidationConfig

    def __post_init__(self) -> None:
        _check_algorithms(self.selections, VALIDATION_SELECTIONS, "selections")
        _check_algorithms(self.metrics, VALIDATION_METRICS, "metrics")


@dataclass(frozen=True)
class TimingConfig:
    instances: tuple[str, ...] = checked(NON_EMPTY)
    methods: tuple[str, ...]
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)

    def __post_init__(self) -> None:
        _check_algorithms(self.methods, ("ga", "nsga2", "pso", "random_search", "greedy"), "methods")
        if not self.seeds or len(set(self.seeds)) != len(self.seeds):
            raise _Invalid("seeds", f"needs distinct seeds, got {list(self.seeds)}")


@dataclass(frozen=True)
class Phase6cConfig:
    validation: ValidationConfig
    timing: TimingConfig


W_KINDS = ("risk", "uniform")


@dataclass(frozen=True)
class PostHocPairConfig:
    name: str = checked(NON_EMPTY)
    a_arm: str = checked(NON_EMPTY)
    a_algorithm: str = checked(NON_EMPTY)
    a_w: str = checked(Rule(f"one of {W_KINDS}", lambda v: v in W_KINDS))
    b_arm: str = checked(NON_EMPTY)
    b_algorithm: str = checked(NON_EMPTY)
    b_w: str = checked(Rule(f"one of {W_KINDS}", lambda v: v in W_KINDS))


@dataclass(frozen=True)
class PostHocEventTestConfig:
    test: str = checked(Rule("'wilcoxon_signed_rank'", lambda v: v == "wilcoxon_signed_rank"))
    alternative: str = checked(Rule("'two-sided'", lambda v: v == "two-sided"))
    zero_method: str = checked(Rule("one of wilcox, pratt, zsplit", lambda v: v in ("wilcox", "pratt", "zsplit")))
    pooled_level: str = checked(NON_EMPTY)


@dataclass(frozen=True)
class BootstrapConfig:
    resamples: int = checked(AT_LEAST_ONE)
    stratify: str = checked(Rule("'sub_region'", lambda v: v == "sub_region"))
    interval: str = checked(Rule("'percentile'", lambda v: v == "percentile"))
    level: float = checked(ALPHA)
    seed: Optional[int] = checked(NON_NEGATIVE)


@dataclass(frozen=True)
class PostHocConfig:
    """Phase 7 post hoc analyses recorded before Phase 6d (event-level comparisons of median-run solutions)."""

    pairs: tuple[PostHocPairConfig, ...]
    event_test: PostHocEventTestConfig
    bootstrap: BootstrapConfig


# Phase 6d: parameter -> how the scenario is produced (phase6.yaml comments)
SENSITIVITY_PARAMETERS = {
    "helicopter_speed_kmh": "matrices", "engine_speed_condition": "rebuild", "slope_cap_deg": "rerun",
    "kde_bandwidth_m": "weights", "background_share": "weights", "weights_form": "weights",
    "density_unit": "weights", "delta_none_min": "rerun", "threshold_min": "reevaluate", "cell_size_m": "rebuild_all",
}


@dataclass(frozen=True)
class SensitivityScenarioConfig:
    kind: str = checked(Rule(f"one of {sorted(set(SENSITIVITY_PARAMETERS.values()))}",
                             lambda v: v in SENSITIVITY_PARAMETERS.values()))
    parameter: str = checked(Rule(f"one of {list(SENSITIVITY_PARAMETERS)}", lambda v: v in SENSITIVITY_PARAMETERS))
    value: Optional[Any]
    run: bool

    def __post_init__(self) -> None:
        if SENSITIVITY_PARAMETERS[self.parameter] != self.kind:
            raise _Invalid("kind", f"{self.parameter} is a '{SENSITIVITY_PARAMETERS[self.parameter]}' scenario")
        if self.value is None and self.parameter != "slope_cap_deg":
            raise _Invalid("value", "only slope_cap_deg may be null (no cap)")
        if self.parameter in ("engine_speed_condition", "weights_form", "density_unit"):
            if not isinstance(self.value, str):
                raise _Invalid("value", f"{self.parameter} needs a string")
        elif self.value is not None and (isinstance(self.value, bool) or not isinstance(self.value, (int, float))
                                         or self.value <= 0):
            raise _Invalid("value", f"{self.parameter} needs a number > 0")


@dataclass(frozen=True)
class Phase6dConfig:
    instances: tuple[str, ...] = checked(NON_EMPTY)
    algorithms: tuple[str, ...]
    deterministic: tuple[str, ...]
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)
    scenarios: dict[str, SensitivityScenarioConfig]

    def __post_init__(self) -> None:
        _check_algorithms(self.algorithms, ("ga", "nsga2", "pso", "random_search"), "algorithms")
        _check_algorithms(self.deterministic, DETERMINISTIC_METHODS, "deterministic")
        if not self.seeds or len(set(self.seeds)) != len(self.seeds):
            raise _Invalid("seeds", f"needs distinct seeds, got {list(self.seeds)}")
        if not self.scenarios:
            raise _Invalid("scenarios", "needs at least one scenario")


@dataclass(frozen=True)
class Phase6Config:
    construction: ConstructionConfig
    instances: tuple[Phase6InstanceConfig, ...]
    seeds: tuple[int, ...] = checked(NON_NEGATIVE)
    snapshot_at: tuple[int, ...] = checked(POSITIVE)
    arms: dict[str, ArmConfig]
    metrics: MetricsConfig
    statistics: StatisticsConfig
    timing_pilot_seed: int = checked(NON_NEGATIVE)
    phase6c: Phase6cConfig
    phase7_post_hoc: PostHocConfig
    phase6d: Phase6dConfig

    def arm_instances(self, arm: str) -> tuple[str, ...]:
        a = self.arms[arm]
        return tuple(i.name for i in self.instances) if a.instances is None else a.instances

    def arm_seeds(self, arm: str) -> tuple[int, ...]:
        a = self.arms[arm]
        return self.seeds if a.seeds is None else a.seeds

    def __post_init__(self) -> None:
        names = [i.name for i in self.instances]
        if not names or len(names) != len(set(names)):
            raise _Invalid("instances", f"needs distinct instance names, got {names}")
        bad = [i.name for i in self.instances if i.level not in self.construction.resource_levels]
        if bad:
            raise _Invalid("instances", f"{bad}: level not in construction.resource_levels")
        if not self.seeds or len(set(self.seeds)) != len(self.seeds):
            raise _Invalid("seeds", f"needs distinct seeds, got {list(self.seeds)}")
        if list(self.snapshot_at) != sorted(set(self.snapshot_at)):
            raise _Invalid("snapshot_at", "must be strictly increasing")
        main = [a for a in self.arms.values() if a.main_tests]
        if len(main) != 1:
            raise _Invalid("arms", "exactly one arm must have main_tests: true")
        v = self.phase6c.validation
        for key, arm in (("paired.arm", v.paired.arm), ("uniform_w.arm", v.uniform_w.arm),
                         ("uniform_w.against_arm", v.uniform_w.against_arm)):
            if arm not in self.arms:
                raise _Invalid(f"phase6c.validation.{key}", f"{arm!r} is not an arm {list(self.arms)}")
        if v.paired.against not in self.arms:
            raise _Invalid("phase6c.validation.paired.against", f"{v.paired.against!r} is not an arm")
        if v.paired.level not in self.construction.resource_levels:
            raise _Invalid("phase6c.validation.paired.level", "not in construction.resource_levels")
        bad = [i for i in self.phase6d.instances if i not in names]
        if bad:
            raise _Invalid("phase6d.instances", f"{bad} are not Phase 6 instances")
        for k, pr in enumerate(self.phase7_post_hoc.pairs):
            for arm in (pr.a_arm, pr.b_arm):
                if arm not in self.arms:
                    raise _Invalid(f"phase7_post_hoc.pairs.{k}", f"{arm!r} is not an arm")
        if self.phase7_post_hoc.event_test.pooled_level not in self.construction.resource_levels:
            raise _Invalid("phase7_post_hoc.event_test.pooled_level", "not in construction.resource_levels")
        groups = {"phase6 seeds": set(self.seeds), "phase6c.timing.seeds": set(self.phase6c.timing.seeds),
                  "phase6d.seeds": set(self.phase6d.seeds)}
        for name, a in self.arms.items():
            if a.seeds is not None:
                groups[f"arms.{name}.seeds"] = set(a.seeds)
        keys = list(groups)
        for i, k1 in enumerate(keys):
            for k2 in keys[i + 1:]:
                if groups[k1] & groups[k2]:
                    raise _Invalid(k2, f"seeds {sorted(groups[k1] & groups[k2])} also in {k1}; must be disjoint")


# --------------------------------------------------------------------------
# synthetic.yaml
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class SyntheticTravelConfig:
    heli_setup_min: float = checked(NON_NEGATIVE)
    heli_speed_kmh: float = checked(POSITIVE)
    engine_setup_min: float = checked(NON_NEGATIVE)
    engine_speed_kmh: float = checked(POSITIVE)
    engine_detour_factor: float = checked(AT_LEAST_ONE)


@dataclass(frozen=True)
class SyntheticVisibilityConfig:
    tower_radius_m: float = checked(POSITIVE)
    occlusion_prob: float = checked(UNIT_INTERVAL)


@dataclass(frozen=True)
class HotspotsConfig:
    count: int = checked(NON_NEGATIVE)
    sigma_m: tuple[float, float] = checked(POSITIVE)
    amplitude: tuple[float, float] = checked(NON_NEGATIVE)
    background: float = checked(NON_NEGATIVE)

    def __post_init__(self) -> None:
        _check_range(self.sigma_m, "sigma_m")
        _check_range(self.amplitude, "amplitude")
        if self.background <= 0 and (self.count == 0 or self.amplitude[1] <= 0):
            raise _Invalid("background", "risk would be zero everywhere; set background > 0")


@dataclass(frozen=True)
class ExistingCountsConfig:
    heli: int = checked(NON_NEGATIVE)
    engine: int = checked(NON_NEGATIVE)
    tower: int = checked(NON_NEGATIVE)


@dataclass(frozen=True)
class CellAttributesConfig:
    """Synthetic per-cell slope and vegetation fields (f2 inputs): a sum of Gaussian bumps,
    min-max mapped onto the configured ranges."""

    n_bumps: int = checked(POSITIVE)
    bump_sigma_frac: tuple[float, float] = checked(POSITIVE)  # sigma as a share of the grid's larger side
    slope_deg_range: tuple[float, float] = checked(NON_NEGATIVE)
    veg_score_range: tuple[float, float] = checked(NON_NEGATIVE)

    def __post_init__(self) -> None:
        for name in ("bump_sigma_frac", "slope_deg_range", "veg_score_range"):
            _check_range(getattr(self, name), name)


@dataclass(frozen=True)
class SyntheticInstanceConfig:
    seed: int = checked(NON_NEGATIVE)
    n_rows: int = checked(POSITIVE)
    n_cols: int = checked(POSITIVE)
    cell_size_m: float = checked(POSITIVE)
    n_heli: int = checked(NON_NEGATIVE)
    n_engine: int = checked(NON_NEGATIVE)
    n_tower: int = checked(NON_NEGATIVE)
    hotspots: HotspotsConfig
    travel: Optional[SyntheticTravelConfig]          # null = the global travel block
    visibility: Optional[SyntheticVisibilityConfig]  # null = the global visibility block
    n_existing: Optional[ExistingCountsConfig]       # null = no existing facilities
    out: str = checked(NON_EMPTY)

    def __post_init__(self) -> None:
        if self.n_heli + self.n_engine < 1:
            raise _Invalid("n_heli", "n_heli + n_engine must be at least 1")
        if self.n_existing is not None:
            for t in ("heli", "engine", "tower"):
                if getattr(self.n_existing, t) > getattr(self, f"n_{t}"):
                    raise _Invalid(f"n_existing.{t}", f"more existing sites than n_{t} candidates")


@dataclass(frozen=True)
class SyntheticConfig:
    crs: str = checked(NON_EMPTY)
    travel: SyntheticTravelConfig
    visibility: SyntheticVisibilityConfig
    cell_attributes: CellAttributesConfig
    default_instance: str
    instances: dict[str, SyntheticInstanceConfig]

    def __post_init__(self) -> None:
        if not self.instances:
            raise _Invalid("instances", "at least one instance must be defined")
        if self.default_instance not in self.instances:
            raise _Invalid(
                "default_instance",
                f"'{self.default_instance}' is not one of the instances {sorted(self.instances)}",
            )


# --------------------------------------------------------------------------
# resources.yaml
# --------------------------------------------------------------------------

ROAD_CLASSES = ("asphalt", "gravel", "forest")  # fastest to slowest (for merged edges: slowest wins)
ROAD_CONDITIONS = ("good", "medium", "poor")
TOWER_SELECTIONS = ("greedy_marginal", "top_score")


@dataclass(frozen=True)
class HelicopterConfig:
    speed_kmh: float = checked(POSITIVE)
    setup_min: float = checked(NON_NEGATIVE)
    sensitivity_speeds_kmh: tuple[float, ...] = checked(POSITIVE)


def _check_classes(values, key: str) -> None:
    bad = sorted(set(values) - set(ROAD_CLASSES))
    if bad:
        raise _Invalid(key, f"unknown road classes {bad}; allowed {ROAD_CLASSES}")


@dataclass(frozen=True)
class EngineConfig:
    setup_min: float = checked(NON_NEGATIVE)
    offroad_speed_kmh: float = checked(POSITIVE)
    speed_condition: str
    speeds_kmh: dict[str, dict[str, float]] = checked(POSITIVE)
    highway_classes: dict[str, str]
    surface_classes: dict[str, str]
    tracktype_classes: dict[str, str]
    exclude_highway: tuple[str, ...] = checked(NON_EMPTY)

    def __post_init__(self) -> None:
        if self.speed_condition not in ROAD_CONDITIONS:
            raise _Invalid("speed_condition", f"must be one of {ROAD_CONDITIONS}, got {self.speed_condition!r}")
        if set(self.speeds_kmh) != set(ROAD_CLASSES):
            raise _Invalid("speeds_kmh", f"needs exactly the classes {ROAD_CLASSES}, got {sorted(self.speeds_kmh)}")
        for cls, by_cond in self.speeds_kmh.items():
            if set(by_cond) != set(ROAD_CONDITIONS):
                raise _Invalid(f"speeds_kmh.{cls}", f"needs exactly the conditions {ROAD_CONDITIONS}")
        for name in ("highway_classes", "surface_classes", "tracktype_classes"):
            _check_classes(getattr(self, name).values(), name)
        clash = sorted(set(self.highway_classes) & set(self.exclude_highway))
        if clash:
            raise _Invalid("exclude_highway", f"{clash} are also in highway_classes")

    def speed(self, road_class: str) -> float:
        """Speed (km/h) of a road class under the configured condition."""
        return self.speeds_kmh[road_class][self.speed_condition]


@dataclass(frozen=True)
class TowerConfig:
    observer_height_m: float = checked(NON_NEGATIVE)
    target_height_m: float = checked(NON_NEGATIVE)
    max_distance_m: float = checked(POSITIVE)
    curvature_coeff: float = checked(UNIT_INTERVAL)
    min_visible_frac: float = checked(UNIT_INTERVAL)


@dataclass(frozen=True)
class HelibaseCandidatesConfig:
    settlement_classes: tuple[int, ...]
    max_settlement_distance_m: float = checked(POSITIVE)
    max_road_distance_m: float = checked(POSITIVE)
    road_classes: tuple[str, ...]
    max_elevation_m: float
    max_slope_pct: float = checked(POSITIVE)
    excluded_classes: tuple[int, ...]
    min_allowed_frac: float = checked(UNIT_INTERVAL)
    block_m: float = checked(POSITIVE)

    def __post_init__(self) -> None:
        if not self.settlement_classes:
            raise _Invalid("settlement_classes", "at least one class is required")
        _check_classes(self.road_classes, "road_classes")
        overlap = sorted(set(self.settlement_classes) & set(self.excluded_classes))
        if overlap:
            raise _Invalid("excluded_classes", f"{overlap} are also settlement classes")


@dataclass(frozen=True)
class EngineCandidatesConfig:
    road_classes: tuple[str, ...]
    spacing_m: float = checked(POSITIVE)

    def __post_init__(self) -> None:
        if not self.road_classes:
            raise _Invalid("road_classes", "at least one class is required")
        _check_classes(self.road_classes, "road_classes")


@dataclass(frozen=True)
class TowerCandidatesConfig:
    peak_window_m: float = checked(POSITIVE)
    max_road_distance_m: float = checked(POSITIVE)
    top_n: int = checked(NON_NEGATIVE)
    selection: str = checked(Rule(f"one of {TOWER_SELECTIONS}", lambda v: v in TOWER_SELECTIONS))


@dataclass(frozen=True)
class CandidatesConfig:
    helibase: HelibaseCandidatesConfig
    engine: EngineCandidatesConfig
    tower: TowerCandidatesConfig


@dataclass(frozen=True)
class ExistingConfig:
    overpass_url: str = checked(NON_EMPTY)
    overpass_timeout_s: int = checked(POSITIVE)
    helipad_regex: str = checked(NON_EMPTY)
    tower_name_regex: str = checked(NON_EMPTY)
    ourairports_url: str = checked(NON_EMPTY)
    ourairports_types: tuple[str, ...] = checked(NON_EMPTY)
    ourairports_name_regex: str = checked(NON_EMPTY)
    site_merge_radius_m: float = checked(NON_NEGATIVE)
    reported_bases: tuple[str, ...] = checked(NON_EMPTY)

    def __post_init__(self) -> None:
        import re

        for name in ("helipad_regex", "tower_name_regex", "ourairports_name_regex"):
            try:
                re.compile(getattr(self, name))
            except re.error as exc:
                raise _Invalid(name, f"invalid regular expression ({exc})") from None


@dataclass(frozen=True)
class RoadsConfig:
    buffer_m: float = checked(NON_NEGATIVE)
    overpass_url: str = checked(NON_EMPTY)
    requests_timeout_s: int = checked(POSITIVE)
    max_retries: int = checked(AT_LEAST_ONE)
    retry_backoff_s: float = checked(NON_NEGATIVE)
    query_simplify_m: float = checked(NON_NEGATIVE)
    simplify_differ: tuple[str, ...] = checked(NON_EMPTY)


@dataclass(frozen=True)
class ChecksConfig:
    time_thresholds_min: tuple[float, ...] = checked(POSITIVE)
    hand_check_cells: int = checked(NON_NEGATIVE)
    hand_check_seed: int = checked(NON_NEGATIVE)


@dataclass(frozen=True)
class ResourcesConfig:
    helicopter: HelicopterConfig
    engine: EngineConfig
    tower: TowerConfig
    candidates: CandidatesConfig
    existing: ExistingConfig
    roads: RoadsConfig
    checks: ChecksConfig


# --------------------------------------------------------------------------
# paths.yaml
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RawPathsConfig:
    osm: str = checked(NON_EMPTY)
    firms: str = checked(NON_EMPTY)
    dem: str = checked(NON_EMPTY)
    kaggle: str = checked(NON_EMPTY)
    roads: str = checked(NON_EMPTY)
    facilities: str = checked(NON_EMPTY)
    ourairports: str = checked(NON_EMPTY)


@dataclass(frozen=True)
class OutputPathsConfig:
    admin: str = checked(NON_EMPTY)
    grid: str = checked(NON_EMPTY)
    firms_filtered: str = checked(NON_EMPTY)
    firms_events: str = checked(NON_EMPTY)
    firms_filter_counts: str = checked(NON_EMPTY)
    firms_events_by_year: str = checked(NON_EMPTY)
    firms_largest_events: str = checked(NON_EMPTY)
    firms_persistence: str = checked(NON_EMPTY)
    kaggle_comparison: str = checked(NON_EMPTY)
    manifest: str = checked(NON_EMPTY)
    risk_calibration: str = checked(NON_EMPTY)
    risk_calibration_summary: str = checked(NON_EMPTY)
    capture_curves: str = checked(NON_EMPTY)
    risk_map: str = checked(NON_EMPTY)
    log: str = checked(NON_EMPTY)
    roads_graph: str = checked(NON_EMPTY)
    candidates: str = checked(NON_EMPTY)
    instance: str = checked(NON_EMPTY)
    phase3_summary: str = checked(NON_EMPTY)
    candidates_map: str = checked(NON_EMPTY)
    time_distributions: str = checked(NON_EMPTY)
    tower_selection_map: str = checked(NON_EMPTY)
    phase4_conflict: str = checked(NON_EMPTY)
    phase4_baselines: str = checked(NON_EMPTY)
    conflict_figure: str = checked(NON_EMPTY)
    phase4_runs: str = checked(NON_EMPTY)
    phase5_summary: str = checked(NON_EMPTY)
    phase5_tuning: str = checked(NON_EMPTY)
    phase5_convergence: str = checked(NON_EMPTY)
    phase5_fronts: str = checked(NON_EMPTY)
    phase5_runs: str = checked(NON_EMPTY)
    phase5b_summary: str = checked(NON_EMPTY)
    phase5b_budget_real: str = checked(NON_EMPTY)
    phase5b_runs: str = checked(NON_EMPTY)
    district_stats: str = checked(NON_EMPTY)
    phase6_instances: str = checked(NON_EMPTY)
    phase6a_instances: str = checked(NON_EMPTY)
    phase6a_subregions: str = checked(NON_EMPTY)
    phase6a_summary: str = checked(NON_EMPTY)
    phase6b_instances: str = checked(NON_EMPTY)
    phase6b_summary: str = checked(NON_EMPTY)
    phase6b_sanity: str = checked(NON_EMPTY)
    phase6a_runs: str = checked(NON_EMPTY)
    phase6_runs: str = checked(NON_EMPTY)
    phase6c_validation: str = checked(NON_EMPTY)
    phase6c_validation_runs: str = checked(NON_EMPTY)
    phase6c_existing: str = checked(NON_EMPTY)
    phase6c_uniform_w: str = checked(NON_EMPTY)
    phase6c_scale: str = checked(NON_EMPTY)
    phase6c_timing: str = checked(NON_EMPTY)
    phase6c_summary: str = checked(NON_EMPTY)
    phase6c_fig_validation: str = checked(NON_EMPTY)
    phase6c_fig_map: str = checked(NON_EMPTY)
    phase6c_fig_uniform_w: str = checked(NON_EMPTY)
    phase6c_timing_runs: str = checked(NON_EMPTY)
    phase6d_instances: str = checked(NON_EMPTY)
    phase6d_runs: str = checked(NON_EMPTY)
    phase6d_sensitivity: str = checked(NON_EMPTY)
    phase6d_regret: str = checked(NON_EMPTY)
    phase6d_summary: str = checked(NON_EMPTY)
    phase6d_figure: str = checked(NON_EMPTY)
    phase7_summary: str = checked(NON_EMPTY)
    tables_dir: str = checked(NON_EMPTY)
    paper_figures_dir: str = checked(NON_EMPTY)
    results_synthesis: str = checked(NON_EMPTY)
    candidates_log: str = checked(NON_EMPTY)


@dataclass(frozen=True)
class DownloadConfig:
    max_retries: int = checked(AT_LEAST_ONE)
    retry_backoff_s: float = checked(NON_NEGATIVE)
    timeout_s: float = checked(POSITIVE)


@dataclass(frozen=True)
class PathsConfig:
    raw: RawPathsConfig
    outputs: OutputPathsConfig
    download: DownloadConfig


# --------------------------------------------------------------------------
# Public loaders
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ProjectConfig:
    region: RegionConfig
    risk: RiskConfig
    scenarios: ScenariosConfig
    algorithms: AlgorithmsConfig
    synthetic: SyntheticConfig
    paths: PathsConfig
    resources: ResourcesConfig
    phase6: Phase6Config
    config_dir: Path

    def __post_init__(self) -> None:
        cell = self.region.grid.cell_size_m
        res = self.risk.landcover.resolution_m
        if not float(cell / res).is_integer():
            raise ConfigError(
                self.config_dir / REGION_FILE,
                "grid.cell_size_m",
                f"{cell} must be a multiple of landcover.resolution_m ({res}) in {RISK_FILE}",
            )
        known = set(self.scenarios.scenarios)
        alg = self.algorithms
        for key, names in (("tuning.scenario", (alg.tuning.scenario,)), ("final_runs.scenarios", alg.final_runs.scenarios),
                           ("phase5b.budget_check.scenario", (alg.phase5b.budget_check.scenario,)),
                           ("phase5b.seeded_pilot.scenario", (alg.phase5b.seeded_pilot.scenario,))):
            unknown = [n for n in names if n not in known]
            if unknown:
                raise ConfigError(self.config_dir / ALGORITHMS_FILE, key,
                                  f"{unknown} not in {SCENARIOS_FILE} scenarios {sorted(known)}")
        self._check_phase6()

    def _check_phase6(self) -> None:
        p6, file = self.phase6, self.config_dir / PHASE6_FILE
        if p6.construction.reference_scenario not in self.scenarios.scenarios:
            raise ConfigError(file, "construction.reference_scenario", f"not in {SCENARIOS_FILE} scenarios")
        regions = {s.name for s in self.region.sub_regions}
        bad = [i.name for i in p6.instances if i.sub_region not in regions]
        if bad:
            raise ConfigError(file, "instances", f"{bad}: sub_region not in {REGION_FILE} sub_regions {sorted(regions)}")
        if len(p6.seeds) != self.scenarios.experiment.n_runs:
            raise ConfigError(file, "seeds", f"{len(p6.seeds)} seeds, but experiment.n_runs = "
                                             f"{self.scenarios.experiment.n_runs} in {SCENARIOS_FILE}")
        alg = self.algorithms
        used = set(alg.tuning.seeds) | set(alg.budget_study.seeds) | set(alg.final_runs.seeds) | \
            set(alg.phase5b.budget_check.seeds) | set(alg.phase5b.seeded_pilot.seeds)
        all_seeds = {"seeds": set(p6.seeds), "phase6c.timing.seeds": set(p6.phase6c.timing.seeds),
                     "phase6d.seeds": set(p6.phase6d.seeds)}
        all_seeds |= {f"arms.{n}.seeds": set(a.seeds) for n, a in p6.arms.items() if a.seeds is not None}
        for key, sd in all_seeds.items():
            if used & sd:
                raise ConfigError(file, key, f"{sorted(used & sd)} were used for tuning or checks "
                                             f"({ALGORITHMS_FILE}); Phase 6 seeds must be disjoint")
        for n, a in p6.arms.items():
            bad = [i for i in a.instances or () if i not in self.scenarios.scenarios]
            if bad:
                raise ConfigError(file, f"arms.{n}.instances", f"{bad} not in {SCENARIOS_FILE} scenarios")
            if a.seeds is not None and a.budget != "none" and len(a.seeds) != self.scenarios.experiment.n_runs:
                raise ConfigError(file, f"arms.{n}.seeds", f"{len(a.seeds)} seeds, but experiment.n_runs = "
                                                          f"{self.scenarios.experiment.n_runs}")
        bad = [i for i in p6.phase6c.timing.instances if i not in self.scenarios.scenarios]
        if bad:
            raise ConfigError(file, "phase6c.timing.instances", f"{bad} not in {SCENARIOS_FILE} scenarios")
        B = self.scenarios.experiment.budget_evaluations
        if B is not None and max(p6.snapshot_at) > B:
            raise ConfigError(file, "snapshot_at", f"{max(p6.snapshot_at)} exceeds experiment.budget_evaluations ({B})")

    @property
    def root(self) -> Path:
        """Project root: relative paths in the configs are relative to it."""
        return self.config_dir.resolve().parent

    def path(self, p: str | os.PathLike) -> Path:
        """Resolve a config path (relative paths are relative to the project root)."""
        p = Path(p)
        return p if p.is_absolute() else self.root / p

    def rel(self, p: str | os.PathLike) -> str:
        """Path as a POSIX string relative to the project root when it lies under it (no user
        names or drive letters in committed outputs); other paths are returned unchanged."""
        p = Path(p)
        try:
            return self.path(p).resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return str(p)


def default_config_dir() -> Path:
    """``$WFO_CONFIG_DIR`` if set, else ``<repo>/configs`` (src layout)."""
    env = os.environ.get(CONFIG_DIR_ENV)
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "configs"


def _resolve(path: str | os.PathLike | None, filename: str) -> Path:
    return Path(path) if path is not None else default_config_dir() / filename


def load_config(cls: type, path: str | os.PathLike) -> Any:
    """Load one YAML file into the dataclass ``cls``."""
    path = Path(path)
    return _build(cls, _load_yaml(path), str(path))


def load_region(path: str | os.PathLike | None = None) -> RegionConfig:
    return load_config(RegionConfig, _resolve(path, REGION_FILE))


def load_risk(path: str | os.PathLike | None = None) -> RiskConfig:
    return load_config(RiskConfig, _resolve(path, RISK_FILE))


def load_scenarios(path: str | os.PathLike | None = None) -> ScenariosConfig:
    return load_config(ScenariosConfig, _resolve(path, SCENARIOS_FILE))


def load_algorithms(path: str | os.PathLike | None = None) -> AlgorithmsConfig:
    return load_config(AlgorithmsConfig, _resolve(path, ALGORITHMS_FILE))


def load_synthetic(path: str | os.PathLike | None = None) -> SyntheticConfig:
    return load_config(SyntheticConfig, _resolve(path, SYNTHETIC_FILE))


def load_paths(path: str | os.PathLike | None = None) -> PathsConfig:
    return load_config(PathsConfig, _resolve(path, PATHS_FILE))


def load_resources(path: str | os.PathLike | None = None) -> ResourcesConfig:
    return load_config(ResourcesConfig, _resolve(path, RESOURCES_FILE))


def load_phase6(path: str | os.PathLike | None = None) -> Phase6Config:
    return load_config(Phase6Config, _resolve(path, PHASE6_FILE))


def load_all(config_dir: str | os.PathLike | None = None) -> ProjectConfig:
    """Load every config file from ``config_dir`` (default: :func:`default_config_dir`)."""
    d = Path(config_dir) if config_dir is not None else default_config_dir()
    return ProjectConfig(
        region=load_region(d / REGION_FILE),
        risk=load_risk(d / RISK_FILE),
        scenarios=load_scenarios(d / SCENARIOS_FILE),
        algorithms=load_algorithms(d / ALGORITHMS_FILE),
        synthetic=load_synthetic(d / SYNTHETIC_FILE),
        paths=load_paths(d / PATHS_FILE),
        resources=load_resources(d / RESOURCES_FILE),
        phase6=load_phase6(d / PHASE6_FILE),
        config_dir=d,
    )
