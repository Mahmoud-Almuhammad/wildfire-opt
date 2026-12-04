"""Group filtered FIRMS detections into fire events (decisions.md 2026-12-05).

Two detections are linked if they are within ``link_distance_m`` of each other
AND their acquisition dates differ by at most ``max_day_gap_days``. Events are
the connected components of this graph, so chains are allowed: a fire that
spreads 800 m a day for a week is one event.

Each event is represented by one point: the centroid of the detections on its
first day (the best available proxy for the ignition location). The training
and validation detections are clustered separately, so validation data can
never change a training event (not even by chaining across 31 Dec / 1 Jan).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from wfo.config import EventsConfig

EVENT_COLUMNS = ["event_id", "start_date", "end_date", "duration_days", "n_detections", "x", "y", "year", "split"]


def day_numbers(dates: pd.Series) -> np.ndarray:
    """Calendar dates -> integer day numbers (days since 1970-01-01)."""
    return pd.to_datetime(dates).to_numpy().astype("datetime64[D]").astype(np.int64)


def link_components(x, y, day, link_distance_m: float, max_day_gap_days: int) -> np.ndarray:
    """Connected-component label (0..k-1) of each detection.

    Candidate pairs within the link distance come from a cKDTree; pairs whose
    days differ by more than the gap are dropped; the rest are merged with a
    union-find. Labels are numbered in order of first appearance.
    """
    x, y, day = np.asarray(x, float), np.asarray(y, float), np.asarray(day, np.int64)
    n = x.size
    if n == 0:
        return np.zeros(0, dtype=np.int64)
    pairs = cKDTree(np.column_stack([x, y])).query_pairs(r=link_distance_m, output_type="ndarray")
    if len(pairs):
        pairs = pairs[np.abs(day[pairs[:, 0]] - day[pairs[:, 1]]) <= max_day_gap_days]

    parent = list(range(n))

    def find(i: int) -> int:
        root = i
        while parent[root] != root:
            root = parent[root]
        while parent[i] != root:  # path compression
            parent[i], i = root, parent[i]
        return root

    for a, b in pairs.tolist():
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    # each root is the smallest index of its component, so sorted roots follow first appearance
    roots = np.array([find(i) for i in range(n)])
    _, labels = np.unique(roots, return_inverse=True)
    return labels.astype(np.int64)


def _events_of(points: pd.DataFrame, cfg: EventsConfig) -> tuple[np.ndarray, pd.DataFrame]:
    day = day_numbers(points["acq_date"])
    labels = link_components(points["x"], points["y"], day, cfg.link_distance_m, cfg.max_day_gap_days)
    df = pd.DataFrame({"label": labels, "day": day, "x": points["x"].to_numpy(), "y": points["y"].to_numpy()})
    g = df.groupby("label")
    start, end = g["day"].min(), g["day"].max()
    first_day = df[df["day"].to_numpy() == start.reindex(df["label"]).to_numpy()]
    centre = first_day.groupby("label")[["x", "y"]].mean()
    ev = pd.DataFrame({
        "start_day": start,
        "end_day": end,
        "n_detections": g.size(),
        "x": centre["x"],
        "y": centre["y"],
    })  # fmt: skip
    return labels, ev


def build_events(points: pd.DataFrame, cfg: EventsConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cluster detections into events, separately per ``split``.

    ``points`` needs ``x``, ``y`` (metres), ``acq_date`` and ``split``.
    Returns (points with an ``event_id`` column, events table with EVENT_COLUMNS).
    Event ids are 0..k-1 ordered by start date, then x, then y.
    """
    points = points.reset_index(drop=True)
    event_key = np.full(len(points), -1, dtype=np.int64)
    frames = []
    offset = 0
    for split in sorted(points["split"].unique()):
        idx = np.flatnonzero(points["split"].to_numpy() == split)
        labels, ev = _events_of(points.iloc[idx], cfg)
        event_key[idx] = labels + offset
        ev.index = ev.index + offset
        frames.append(ev.assign(split=split))
        offset += len(ev)
    if not frames:
        return points.assign(event_id=np.zeros(0, dtype=np.int64)), pd.DataFrame(columns=EVENT_COLUMNS)

    ev = pd.concat(frames)
    ev = ev.sort_values(["start_day", "x", "y"], kind="stable")
    new_id = pd.Series(np.arange(len(ev), dtype=np.int64), index=ev.index)
    epoch = np.datetime64("1970-01-01", "D")
    start = pd.to_datetime(epoch + ev["start_day"].to_numpy().astype("timedelta64[D]"))
    end = pd.to_datetime(epoch + ev["end_day"].to_numpy().astype("timedelta64[D]"))
    events = pd.DataFrame({
        "event_id": new_id.to_numpy(),
        "start_date": start,
        "end_date": end,
        "duration_days": (ev["end_day"] - ev["start_day"] + 1).to_numpy().astype(np.int64),
        "n_detections": ev["n_detections"].to_numpy().astype(np.int64),
        "x": ev["x"].to_numpy(),
        "y": ev["y"].to_numpy(),
        "year": start.year.to_numpy().astype(np.int64),
        "split": ev["split"].to_numpy(),
    })  # fmt: skip
    return points.assign(event_id=new_id.loc[event_key].to_numpy()), events.reset_index(drop=True)


def events_by_year(points: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Per year: filtered detections, events (by start year) and the split."""
    det = points.groupby("year").size().rename("detections")
    ev = events.groupby("year").size().rename("events")
    split = pd.concat([points[["year", "split"]], events[["year", "split"]]]).drop_duplicates("year")
    t = pd.concat([det, ev], axis=1).fillna(0).astype(np.int64)
    t["detections_per_event"] = (t["detections"] / t["events"].where(t["events"] > 0)).round(2)
    t["split"] = split.set_index("year")["split"].reindex(t.index)
    t.index.name = "year"
    return t.sort_index()


def train_share(points: pd.DataFrame, events: pd.DataFrame, year: int, split: str) -> dict:
    """Share of one year in a split's detections and events."""
    p, e = points[points["split"] == split], events[events["split"] == split]
    return {
        "year": year,
        "split": split,
        "detections_share": float((p["year"] == year).mean()) if len(p) else 0.0,
        "events_share": float((e["year"] == year).mean()) if len(e) else 0.0,
        "detections": int((p["year"] == year).sum()),
        "events": int((e["year"] == year).sum()),
        "detections_total": int(len(p)),
        "events_total": int(len(e)),
    }
