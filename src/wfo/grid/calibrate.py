"""Phase 2b: calibrate the risk weight w (evaluation only).

    python -m wfo.grid.calibrate --config-dir configs

The fire-density component is rebuilt from fit-window events (start year in
``calibration.fit_years``) and every candidate w is scored on the test-window
events (``calibration.test_years``) that fall in demand cells. Both windows lie
inside ``firms.train_years``; validation events (2022-2025) are never read.
Slope and vegetation do not depend on fire data and come from grid.gpkg.

Candidates (each w sums to 1 over the N demand cells):

* V0 uniform: w = 1/N
* V1 density only: w = (1 - eps) d / sum(d) + eps / N, for each bandwidth and eps
* V2 hazard only: slope_n, veg_n, (slope_n + veg_n) / 2
* V3 current form: a d_n + b s_n + c v_n with b = c = (1 - a) / 2 (min-max components)

Metrics, per candidate and for two test sets (all test events; test events
without ``calibration.exclude_years``):

* mean log score (1/n) sum log w(cell of event), and its gain over V0 with a
  percentile bootstrap CI (paired: the same resamples for every candidate);
* capture rate: share of test events in the top q of demand cells ranked by w
  (ties at the threshold are shared, i.e. the expected value under random
  tie-breaking, so uniform w captures exactly q);
* max/mean ratio of w (flatness; does not depend on the test set).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from wfo.config import CalibrationConfig, ProjectConfig, default_config_dir, load_all
from wfo.data import firms
from wfo.data.boundary import PROVINCE_LAYER
from wfo.grid.risk import density_background_weights, kde_gaussian, minmax_over
from wfo.units import M_PER_KM

log = logging.getLogger("wfo.grid.calibrate")

V0, V1, V2, V3 = "V0 uniform", "V1 density", "V2 hazard", "V3 combined"
FAMILIES = (V0, V1, V2, V3)
ALL = "all"


@dataclass
class Candidate:
    family: str
    name: str
    w: np.ndarray  # over demand cells, sums to 1
    params: dict = field(default_factory=dict)
    is_baseline: bool = False


# --------------------------------------------------------------------------
# Event split
# --------------------------------------------------------------------------


def split_events(events: pd.DataFrame, cal: CalibrationConfig, train_years: tuple[int, int]):
    """(fit, test) events by start year. Only training-split events are used; an
    event with a start year after the training period raises."""
    ev = events[events["split"] == firms.TRAIN]
    late = ev["year"] > train_years[1]
    if late.any():
        raise ValueError(f"{int(late.sum())} training events start after {train_years[1]}")
    fit = ev[ev["year"].between(*cal.fit_years)]
    test = ev[ev["year"].between(*cal.test_years)]
    assert fit["year"].max() <= train_years[1] and test["year"].max() <= train_years[1]
    return fit, test


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------


def log_score(w: np.ndarray, idx: np.ndarray) -> float:
    """Mean log w over the cells of the events (-inf if an event cell has w = 0)."""
    with np.errstate(divide="ignore"):
        return float(np.log(w[idx]).mean())


def capture_curve(w: np.ndarray, idx: np.ndarray, qs) -> np.ndarray:
    """Share of events in the top q of cells ranked by w, for each q in ``qs``.

    Cells tied at the threshold are included fractionally (expected value under
    random tie-breaking)."""
    w = np.asarray(w, float)
    qs = np.atleast_1d(np.asarray(qs, float))
    if len(idx) == 0:
        return np.full(qs.shape, np.nan)
    srt = np.sort(w)
    v = w[idx]
    right = np.searchsorted(srt, v, side="right")
    left = np.searchsorted(srt, v, side="left")
    above = w.size - right  # cells strictly larger than the event's cell
    tied = right - left
    frac = np.clip((qs[:, None] * w.size - above[None, :]) / tied[None, :], 0.0, 1.0)
    return frac.mean(axis=1)


def capture(w: np.ndarray, idx: np.ndarray, q: float) -> float:
    return float(capture_curve(w, idx, [q])[0])


def capture_column(q: float) -> str:
    return f"capture_top{100 * q:g}"


def flatness(w: np.ndarray) -> float:
    return float(w.max() / w.mean())


def bootstrap_indices(n: int, resamples: int, rng: np.random.Generator) -> np.ndarray:
    return rng.integers(0, n, size=(resamples, n))


def gain_ci(gains: np.ndarray, boot: np.ndarray, level: float) -> tuple[float, float]:
    """Percentile CI of the mean of per-event gains over bootstrap resamples."""
    means = gains[boot].mean(axis=1)
    alpha = (1 - level) / 2
    lo, hi = np.quantile(means, [alpha, 1 - alpha], method="inverted_cdf")
    return float(lo), float(hi)


# --------------------------------------------------------------------------
# Candidates
# --------------------------------------------------------------------------


def _normalise(raw: np.ndarray, name: str) -> np.ndarray:
    total = raw.sum()
    if not total > 0:
        raise ValueError(f"{name}: weights are zero everywhere")
    return raw / total


def build_candidates(
    density: dict[float, np.ndarray], slope: np.ndarray, veg: np.ndarray, cfg: ProjectConfig
) -> list[Candidate]:
    """All candidates over the demand cells. ``density[h]`` = KDE of fit events."""
    cal, wcfg = cfg.risk.calibration, cfg.risk.weights
    n = slope.size
    every = np.ones(n, bool)
    s_n, v_n = minmax_over(slope, every, "slope"), minmax_over(veg, every, "veg_score")
    out = [Candidate(V0, "uniform", np.full(n, 1.0 / n))]

    h0 = cfg.risk.density.kde_bandwidth_m
    v1_base = (wcfg.form == "density_background", wcfg.background_share, h0)
    for h in cal.density_bandwidths_m:
        for eps in cal.background_shares:
            is_base = v1_base[0] and np.isclose(eps, v1_base[1]) and np.isclose(h, h0)
            out.append(Candidate(V1, f"h={h / M_PER_KM:g}km eps={eps:g}",
                                 density_background_weights(density[h], every, eps),
                                 {"h_km": h / M_PER_KM, "eps": eps}, is_base))

    hazard = {"slope": s_n, "vegetation": v_n, "slope_vegetation": (s_n + v_n) / 2}
    for name in cal.hazard_variants:
        out.append(Candidate(V2, name, _normalise(hazard[name], name), {"hazard": name}))

    def combined(a, b, c, h):
        raw = a * minmax_over(density[h], every, "density") + b * s_n + c * v_n
        return _normalise(raw, f"a={a} h={h}")

    weighted = wcfg.form == "weighted"
    base = (wcfg.fire_density, wcfg.slope, wcfg.vegetation, h0)
    for h in cal.combined_bandwidths_m:
        for a in cal.combined_density_weights:
            b = c = (1 - a) / 2
            is_base = weighted and np.allclose((a, b, c, h), base)
            out.append(Candidate(V3, f"a={a:g} h={h / M_PER_KM:g}km", combined(a, b, c, h),
                                 {"h_km": h / M_PER_KM, "a": a, "b": b, "c": c}, is_base))
    if not any(c.is_baseline for c in out):  # baseline not on the grid: add it explicitly
        if weighted:
            a, b, c, h = base
            out.append(Candidate(V3, f"baseline a={a:g} b={b:g} c={c:g} h={h / M_PER_KM:g}km",
                                 combined(a, b, c, h), {"h_km": h / M_PER_KM, "a": a, "b": b, "c": c}, True))
        else:
            eps = wcfg.background_share
            out.append(Candidate(V1, f"baseline h={h0 / M_PER_KM:g}km eps={eps:g}",
                                 density_background_weights(density[h0], every, eps),
                                 {"h_km": h0 / M_PER_KM, "eps": eps}, True))
    return out


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------


def evaluate(cands: list[Candidate], test_sets: dict[str, np.ndarray], cal: CalibrationConfig) -> pd.DataFrame:
    """One row per candidate; metric columns suffixed with the test-set name."""
    n = cands[0].w.size
    rng = np.random.default_rng(cal.seed)
    boots = {k: bootstrap_indices(len(idx), cal.bootstrap_resamples, rng) for k, idx in test_sets.items()}
    log_uniform = np.log(1.0 / n)
    rows = []
    for c in cands:
        row = {"family": c.family, "candidate": c.name, "is_baseline": c.is_baseline,
               "h_km": np.nan, "eps": np.nan, "a": np.nan, "b": np.nan, "c": np.nan, "hazard": "", **c.params,
               "max_over_mean": flatness(c.w)}  # fmt: skip
        for key, idx in test_sets.items():
            with np.errstate(divide="ignore"):
                gains = np.log(c.w[idx]) - log_uniform
            lo, hi = gain_ci(gains, boots[key], cal.ci_level)
            row[f"n_events_{key}"] = len(idx)
            row[f"log_score_{key}"] = log_score(c.w, idx)
            row[f"gain_{key}"] = float(gains.mean())
            row[f"gain_ci_lo_{key}"] = lo
            row[f"gain_ci_hi_{key}"] = hi
            for q in cal.capture_top_fracs:
                row[f"{capture_column(q)}_{key}"] = capture(c.w, idx, q)
        rows.append(row)
    return pd.DataFrame(rows)


def best_per_family(table: pd.DataFrame, key: str) -> pd.DataFrame:
    """Best candidate of each family by mean log score on test set ``key``."""
    tie = next(c for c in table.columns if c.startswith("capture_top") and c.endswith(f"_{key}"))
    t = table.sort_values([f"log_score_{key}", tie], ascending=False, kind="stable")
    return t.groupby("family", sort=False).head(1).set_index("family").reindex(list(FAMILIES))


def subset_name(cal: CalibrationConfig) -> str:
    return "excl" + "_".join(str(y) for y in cal.exclude_years)


# --------------------------------------------------------------------------
# I/O
# --------------------------------------------------------------------------


def load_inputs(cfg: ProjectConfig):
    """Demand cells, fit events, test-event cell indices and bookkeeping."""
    from wfo.grid.build import EVENTS_LAYER, GRID_LAYER, make_lattice

    P = cfg.paths.outputs
    grid = gpd.read_file(cfg.path(P.grid), layer=GRID_LAYER)
    events = gpd.read_file(cfg.path(P.firms_events), layer=EVENTS_LAYER)
    events = events.assign(x=events.geometry.x, y=events.geometry.y,
                           start_date=pd.to_datetime(events["start_date"]), end_date=pd.to_datetime(events["end_date"]))
    province = gpd.read_file(cfg.path(P.admin), layer=PROVINCE_LAYER).to_crs(cfg.region.crs).geometry.union_all()
    lattice = make_lattice(province, cfg)

    # grid cell ids are lattice ids: check before relying on it
    cx, cy = lattice.centres()
    gc = grid.geometry.centroid
    ids = grid["cell_id"].to_numpy()
    if not (np.allclose(cx[ids], gc.x) and np.allclose(cy[ids], gc.y)):
        raise RuntimeError("grid.gpkg does not match the lattice from configs; rebuild the grid")

    cal = cfg.risk.calibration
    fit, test = split_events(events, cal, cfg.risk.firms.train_years)
    demand = grid[grid["is_demand"]].reset_index(drop=True)
    pos = pd.Series(np.arange(len(demand)), index=demand["cell_id"].to_numpy())
    in_grid = set(ids.tolist())

    cell, inside = lattice.locate(test["x"].to_numpy(), test["y"].to_numpy())
    test = test.assign(cell_id=np.where(inside, cell, -1))
    test = test.assign(in_grid=test["cell_id"].isin(in_grid), in_demand=test["cell_id"].isin(pos.index))
    td = test[test["in_demand"]]
    excl = ~td["year"].isin(cal.exclude_years)
    test_sets = {ALL: pos.loc[td["cell_id"]].to_numpy(), subset_name(cal): pos.loc[td.loc[excl, "cell_id"]].to_numpy()}

    slope_col = "slope_mean" if cfg.risk.weights.slope_stat == "mean" else "slope_max"
    info = {
        "n_demand_cells": int(len(demand)),
        "fit_years": list(cal.fit_years),
        "test_years": list(cal.test_years),
        "n_fit_events": int(len(fit)),
        "n_fit_events_ending_in_test_window": int((fit["end_date"].dt.year >= cal.test_years[0]).sum()),
        "n_test_events": int(len(test)),
        "n_test_events_outside_grid": int((~test["in_grid"]).sum()),
        "n_test_events_in_grid_not_demand": int((test["in_grid"] & ~test["in_demand"]).sum()),
        "share_test_events_outside_demand": float((~test["in_demand"]).mean()),
        "n_test_events_in_demand": {k: int(len(v)) for k, v in test_sets.items()},
        "test_events_in_demand_by_year": {str(k): int(v) for k, v in td.groupby("year").size().items()},
        "max_event_year_read": int(max(fit["year"].max(), test["year"].max())),
        "slope_column": slope_col,
    }
    return demand, fit, test_sets, slope_col, info


def capture_figure(cands: list[Candidate], table: pd.DataFrame, test_sets: dict, cfg: ProjectConfig, out: Path):
    """Capture curves for V0, the best of each family and the baseline, one panel per test set."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from wfo.viz.maps import DPI, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY

    # reference palette (dataviz skill), categorical slots 1-4 in fixed order; V0 is a neutral reference
    series_colours = ["#257de0", "#f47230", "#00b894", "#f2a600"]
    neutral, grid_ink = "#9c9c9c", "#e5e5e5"
    cal = cfg.risk.calibration
    by_name = {(c.family, c.name): c for c in cands}
    best = best_per_family(table, ALL)
    base_row = table[table["is_baseline"]].iloc[0]
    picks = [(f"best {f.split()[0]} ({best.loc[f, 'candidate']})", (f, best.loc[f, "candidate"])) for f in (V1, V2, V3)]
    base_key = (base_row["family"], base_row["candidate"])
    if base_key in [k for _, k in picks]:  # the baseline is a family best: one line, both names
        picks = [(lab + ", = baseline" if k == base_key else lab, k) for lab, k in picks]
    else:
        picks.append((f"baseline ({base_row['candidate']})", base_key))

    qs = np.linspace(0.0, 1.0, cal.curve_points)
    titles = {ALL: "all test events", subset_name(cal): "test events without " + ", ".join(map(str, cal.exclude_years))}
    fig, axes = plt.subplots(1, len(test_sets), figsize=(10, 4.6), sharey=True, facecolor=SURFACE)
    for ax, (key, idx) in zip(np.atleast_1d(axes), test_sets.items()):
        for q in cal.capture_top_fracs:
            ax.axvline(q, color=grid_ink, linewidth=0.8, zorder=0)
        ax.plot(qs, capture_curve(by_name[(V0, "uniform")].w, idx, qs), color=neutral, linewidth=1.2,
                linestyle=(0, (4, 3)), label="V0 uniform")
        for colour, (label, k) in zip(series_colours, picks):
            ax.plot(qs, capture_curve(by_name[k].w, idx, qs), color=colour, linewidth=1.5, label=label)
        ax.set_title(f"{titles[key]} (n = {len(idx)})", fontsize=9, color=TEXT_PRIMARY, loc="left")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_xlabel("share of demand cells, ranked by w (highest first)", fontsize=8, color=TEXT_SECONDARY)
        ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
        ax.grid(color=grid_ink, linewidth=0.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(TEXT_SECONDARY)
    np.atleast_1d(axes)[0].set_ylabel("share of test events captured", fontsize=8, color=TEXT_SECONDARY)
    handles, labels = np.atleast_1d(axes)[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=7, frameon=False,
               bbox_to_anchor=(0.5, -0.06), labelcolor=TEXT_PRIMARY)
    fig.suptitle(f"Capture curves: w fitted on {cal.fit_years[0]}–{cal.fit_years[1]} events, scored on "
                 f"{cal.test_years[0]}–{cal.test_years[1]} events in demand cells (gridlines at q = "
                 + ", ".join(f"{q:g}" for q in cal.capture_top_fracs) + ")",
                 fontsize=9, color=TEXT_PRIMARY, x=0.01, ha="left")
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=DPI, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def run(cfg: ProjectConfig) -> tuple[pd.DataFrame, dict]:
    cal = cfg.risk.calibration
    demand, fit, test_sets, slope_col, info = load_inputs(cfg)
    log.info("demand cells %d; fit events %d; test events in demand %s", info["n_demand_cells"],
             info["n_fit_events"], info["n_test_events_in_demand"])
    cx, cy = demand.geometry.centroid.x.to_numpy(), demand.geometry.centroid.y.to_numpy()
    hs = sorted(set(cal.density_bandwidths_m) | set(cal.combined_bandwidths_m) | {cfg.risk.density.kde_bandwidth_m})
    density = {h: kde_gaussian(fit["x"], fit["y"], cx, cy, h) for h in hs}
    cands = build_candidates(density, demand[slope_col].to_numpy(), demand["veg_score"].to_numpy(), cfg)
    table = evaluate(cands, test_sets, cal)
    table = table.sort_values(f"gain_{ALL}", ascending=False, kind="stable").reset_index(drop=True)
    table.insert(0, "rank_all", np.arange(1, len(table) + 1))

    out = {k: cfg.path(getattr(cfg.paths.outputs, k)) for k in ("risk_calibration", "risk_calibration_summary",
                                                                 "capture_curves")}
    out["risk_calibration"].parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out["risk_calibration"], index=False, float_format="%.6g")
    capture_figure(cands, table, test_sets, cfg, out["capture_curves"])
    info["best_per_family"] = {
        key: best_per_family(table, key)[["candidate", f"log_score_{key}", f"gain_{key}"]].reset_index()
        .to_dict(orient="records") for key in test_sets
    }  # fmt: skip
    info["calibration_config"] = dataclasses.asdict(cal)
    info["outputs"] = {k: str(v.relative_to(cfg.root)) for k, v in out.items()}
    out["risk_calibration_summary"].write_text(json.dumps(info, indent=2, default=str), encoding="utf-8")
    return table, info


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="python -m wfo.grid.calibrate", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    args = parser.parse_args(argv)
    cfg = load_all(args.config_dir)
    table, info = run(cfg)
    ex = subset_name(cfg.risk.calibration)
    pd.set_option("display.width", 250)
    cols = ["rank_all", "family", "candidate", "is_baseline", "max_over_mean",
            *[f"{m}_{key}" for key in (ALL, ex) for m in ("gain", "gain_ci_lo", "gain_ci_hi",
                                                           *map(capture_column, cfg.risk.calibration.capture_top_fracs))]]
    print(table[cols].to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(json.dumps({k: v for k, v in info.items() if k != "calibration_config"}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
