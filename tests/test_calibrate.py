"""Phase 2b risk calibration: metrics, candidates and the fit/test split (no network)."""

import dataclasses
import math

import numpy as np
import pandas as pd
import pytest

from wfo.config import load_all
from wfo.grid import calibrate as cal_mod
from wfo.grid.calibrate import V0, V1, V2, V3, build_candidates, capture, capture_curve, log_score, split_events


@pytest.fixture(scope="module")
def cfg():
    return load_all()


def test_log_score_of_uniform_w_is_log_one_over_n():
    n = 9823
    w = np.full(n, 1.0 / n)
    idx = np.random.default_rng(0).integers(0, n, 57)
    assert log_score(w, idx) == pytest.approx(math.log(1.0 / n))
    assert log_score(np.array([0.0, 1.0]), np.array([0, 1])) == -math.inf


def test_capture_rate_on_toy_grid():
    w = np.array([0.4, 0.3, 0.2, 0.1])
    idx = np.array([0, 0, 1, 3])
    assert capture(w, idx, 0.25) == pytest.approx(2 / 4)  # top cell holds 2 of 4 events
    assert capture(w, idx, 0.50) == pytest.approx(3 / 4)
    assert capture(w, idx, 0.375) == pytest.approx(2.5 / 4)  # half of the second cell
    assert capture(w, idx, 1.0) == 1.0 and capture(w, idx, 0.0) == 0.0
    # ties at the threshold are shared: uniform w captures exactly q
    u = np.full(10, 0.1)
    assert np.allclose(capture_curve(u, np.array([0, 3, 3, 9]), [0.1, 0.25, 0.9]), [0.1, 0.25, 0.9])
    assert capture(np.array([0.3, 0.3, 0.2, 0.2]), np.array([0, 1]), 0.25) == pytest.approx(0.5)


def test_split_never_includes_years_after_training(cfg):
    years = np.arange(2010, 2026)
    ev = pd.DataFrame({"year": years, "split": np.where(years <= 2021, "train", "val")})
    ev.loc[ev["year"] < 2012, "split"] = "unused"
    fit, test = split_events(ev, cfg.risk.calibration, cfg.risk.firms.train_years)
    assert fit["year"].tolist() == list(range(2012, 2018))
    assert test["year"].tolist() == list(range(2018, 2022))
    assert max(fit["year"].max(), test["year"].max()) <= cfg.risk.firms.train_years[1] == 2021
    bad = pd.DataFrame({"year": [2015, 2022], "split": ["train", "train"]})
    with pytest.raises(ValueError, match="after 2021"):
        split_events(bad, cfg.risk.calibration, cfg.risk.firms.train_years)


def test_candidates_sum_to_one_and_baseline_marked(cfg):
    c = cfg.risk.calibration
    rng = np.random.default_rng(1)
    n = 200
    hs = set(c.density_bandwidths_m) | set(c.combined_bandwidths_m) | {cfg.risk.density.kde_bandwidth_m}
    density = {h: rng.random(n) for h in hs}
    cands = build_candidates(density, rng.random(n) * 30, rng.random(n), cfg)
    counts = pd.Series([x.family for x in cands]).value_counts()
    assert counts[V0] == 1 and counts[V2] == len(c.hazard_variants)
    assert counts[V1] == len(c.density_bandwidths_m) * len(c.background_shares)
    assert counts[V3] == len(c.combined_density_weights) * len(c.combined_bandwidths_m)
    assert all(abs(x.w.sum() - 1) < 1e-12 and (x.w >= 0).all() for x in cands)
    base = [x for x in cands if x.is_baseline]
    wc = cfg.risk.weights
    assert len(base) == 1
    if wc.form == "density_background":  # the baseline is the V1 candidate with the config's h and eps
        assert base[0].family == V1 and base[0].params["eps"] == wc.background_share
        assert base[0].params["h_km"] * 1000 == cfg.risk.density.kde_bandwidth_m
    else:
        assert base[0].family == V3 and base[0].params["a"] == wc.fire_density
    weighted = dataclasses.replace(cfg, risk=dataclasses.replace(
        cfg.risk, weights=dataclasses.replace(wc, form="weighted")))
    base_w = [x for x in build_candidates(density, rng.random(n) * 30, rng.random(n), weighted) if x.is_baseline]
    assert len(base_w) == 1 and base_w[0].family == V3
    # eps = 1 would be uniform; eps = 0.5 mixes half uniform
    v1 = next(x for x in cands if x.family == V1 and x.params["eps"] == 0.5)
    assert v1.w.min() >= 0.5 / n


def test_evaluate_gain_and_ci(cfg):
    c = dataclasses.replace(cfg.risk.calibration, bootstrap_resamples=200)
    n = 4
    cands = [cal_mod.Candidate(V0, "uniform", np.full(n, 0.25)),
             cal_mod.Candidate(V1, "peaked", np.array([0.7, 0.1, 0.1, 0.1]))]
    idx = np.array([0, 0, 0, 1])
    t = cal_mod.evaluate(cands, {"all": idx, "excl2021": idx[:3]}, c)
    assert t.loc[0, "gain_all"] == pytest.approx(0.0) and t.loc[0, "capture_top25_all"] == pytest.approx(0.25)
    expect = np.mean(np.log([0.7, 0.7, 0.7, 0.1]) - np.log(0.25))
    assert t.loc[1, "gain_all"] == pytest.approx(expect)
    assert t.loc[1, "gain_ci_lo_all"] <= expect <= t.loc[1, "gain_ci_hi_all"]
    assert t.loc[1, "gain_excl2021"] == pytest.approx(np.log(0.7 / 0.25))
    assert t.loc[1, "max_over_mean"] == pytest.approx(0.7 / 0.25)
