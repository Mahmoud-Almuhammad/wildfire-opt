"""Fire-event clustering (no network)."""

import numpy as np
import pandas as pd
import pytest

from wfo.config import load_risk
from wfo.data import events
from wfo.data.events import build_events, link_components


@pytest.fixture(scope="module")
def ecfg():
    return load_risk().events


def _pts(rows, split="train"):
    df = pd.DataFrame(rows, columns=["x", "y", "acq_date"])
    df["acq_date"] = pd.to_datetime(df["acq_date"])
    df["year"] = df["acq_date"].dt.year
    df["split"] = split
    return df


def test_chaining_links_a_spreading_fire(ecfg):
    pts = _pts([(0, 0, "2021-07-28"), (800, 0, "2021-07-29"), (1600, 0, "2021-07-30"), (2400, 0, "2021-07-31")])
    out, ev = build_events(pts, ecfg)
    assert len(ev) == 1
    e = ev.iloc[0]
    assert (e["n_detections"], e["duration_days"]) == (4, 4)
    assert (e["x"], e["y"]) == (0.0, 0.0)  # first-day centroid, not the overall centroid
    assert e["start_date"] == pd.Timestamp("2021-07-28") and e["end_date"] == pd.Timestamp("2021-07-31")
    assert (out["event_id"] == e["event_id"]).all()


def test_distance_and_day_gap_thresholds_are_inclusive(ecfg):
    d = ecfg.link_distance_m
    x = np.array([0.0, d, 10 * d, 11 * d + 1.0, 30 * d, 30 * d, 50 * d, 50 * d])
    y = np.zeros_like(x)
    day = np.array([0, 0, 0, 0, 0, 1, 0, 2])
    lab = link_components(x, y, day, d, ecfg.max_day_gap_days)
    assert lab[0] == lab[1]  # exactly the link distance
    assert lab[2] != lab[3]  # 1 m further
    assert lab[4] == lab[5]  # one day apart
    assert lab[6] != lab[7]  # two days apart
    assert len(set(lab.tolist())) == 6


def test_first_day_centroid_and_counts(ecfg):
    pts = _pts([(0, 0, "2015-08-01"), (200, 0, "2015-08-01"), (500, 0, "2015-08-02"),
                (9000, 9000, "2015-08-10")])
    _, ev = build_events(pts, ecfg)
    assert ev["n_detections"].tolist() == [3, 1]
    assert ev.loc[0, ["x", "y"]].tolist() == [100.0, 0.0]
    assert ev["duration_days"].tolist() == [2, 1]
    assert ev["event_id"].tolist() == [0, 1]  # ordered by start date


def test_train_and_val_are_clustered_separately(ecfg):
    pts = pd.concat([_pts([(0, 0, "2021-12-31")], "train"), _pts([(100, 0, "2022-01-01")], "val")], ignore_index=True)
    out, ev = build_events(pts, ecfg)
    assert len(ev) == 2
    assert dict(zip(ev["split"], ev["year"])) == {"train": 2021, "val": 2022}
    assert out["event_id"].nunique() == 2


def _brute_force(x, y, day, d, gap):
    n = len(x)
    adj = [[j for j in range(n) if j != i and np.hypot(x[i] - x[j], y[i] - y[j]) <= d and abs(day[i] - day[j]) <= gap]
           for i in range(n)]
    lab, k = [-1] * n, 0
    for s in range(n):
        if lab[s] < 0:
            stack, lab[s] = [s], k
            while stack:
                for j in adj[stack.pop()]:
                    if lab[j] < 0:
                        lab[j] = k
                        stack.append(j)
            k += 1
    return np.array(lab)


def test_union_find_matches_brute_force(ecfg):
    rng = np.random.default_rng(3)
    x, y = rng.uniform(0, 8000, 300), rng.uniform(0, 8000, 300)
    day = rng.integers(0, 12, 300)
    got = link_components(x, y, day, ecfg.link_distance_m, ecfg.max_day_gap_days)
    want = _brute_force(x, y, day, ecfg.link_distance_m, ecfg.max_day_gap_days)
    assert np.array_equal(got, want)  # both number components by first appearance
    assert link_components([], [], [], 1000.0, 1).size == 0


def test_event_tables(ecfg):
    pts = pd.concat([
        _pts([(0, 0, "2020-08-01"), (100, 0, "2020-08-01"), (5000, 0, "2021-07-29"), (5100, 0, "2021-07-30"),
              (5200, 0, "2021-07-31"), (20000, 0, "2021-09-01")], "train"),
        _pts([(0, 0, "2023-08-01")], "val"),
    ], ignore_index=True)  # fmt: skip
    out, ev = build_events(pts, ecfg)
    t = events.events_by_year(out, ev)
    assert t.loc[2021, "detections"] == 4 and t.loc[2021, "events"] == 2 and t.loc[2021, "split"] == "train"
    assert t.loc[2023, "events"] == 1 and t.loc[2023, "split"] == "val"
    s = events.train_share(out, ev, 2021, "train")
    assert s["detections_share"] == pytest.approx(4 / 6) and s["events_share"] == pytest.approx(2 / 3)
