"""NASA FIRMS VIIRS S-NPP detections: download, load, filter, split.

Filters are applied in a fixed order and the number of points left after
each step is counted per year (roadmap §2 item 7, decisions.md 2026-12-04):

    raw           all S-NPP detections read (duplicates removed)
    in_buffer     inside the province buffered by buffer_bandwidths x KDE bandwidth
    type0         type in keep_types (0 = presumed vegetation fire)
    conf_not_low  confidence not in low_confidence_values
    wildland      >= wildland_min_frac of CORINE pixels within wildland_radius_m are wildland
    labelled      year falls in the training or the validation period

The kept detections are grouped into fire events in wfo.data.events; the
baseline fire density counts events (decisions.md 2026-12-05).

:func:`persistence_check` is a diagnostic for static heat sources that the
``type`` flag missed: it bins the detections that passed filters 1-3 on a
~VIIRS-pixel grid, counts the distinct years each bin was detected in, and
shows how many of them survive the wildland mask. It removes nothing.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree

from wfo.config import DownloadConfig, FirmsConfig
from wfo.data.download import fetch

log = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("latitude", "longitude", "acq_date", "satellite", "confidence", "type")
DEDUP_COLUMNS = ("latitude", "longitude", "acq_date", "acq_time", "satellite")
STEPS = ("raw", "in_buffer", "type0", "conf_not_low", "wildland", "labelled")
TRAIN, VAL, UNUSED = "train", "val", "unused"
TOTAL = "total"
STATIC_LAND_TYPE = 2  # FIRMS `type` code for "other static land source" (persistent hot spots)


class FirmsError(RuntimeError):
    pass


def download_country_files(
    cfg: FirmsConfig, raw_dir: Path, dl: DownloadConfig, *, refresh: bool = False, offline: bool = False
) -> list[dict]:
    """Fetch one country CSV per year in cfg.years; returns the download records."""
    records = []
    for year in cfg.years:
        url = cfg.url_template.format(year=year)
        records.append(fetch(url, Path(raw_dir) / url.rsplit("/", 1)[-1], dl, refresh=refresh, offline=offline))
    return records


def read_csvs(paths: list[Path], satellites: tuple[str, ...]) -> tuple[pd.DataFrame, dict]:
    """Read FIRMS CSVs, check columns, keep the given satellites, drop duplicates."""
    if not paths:
        raise FirmsError("no FIRMS CSV files found")
    frames = []
    for p in paths:
        df = pd.read_csv(p, dtype={"satellite": str, "confidence": str, "version": str, "acq_time": str})
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise FirmsError(f"{p}: missing columns {missing}; found {list(df.columns)}")
        df["source_file"] = p.name
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    n_read = len(df)
    dedup = [c for c in DEDUP_COLUMNS if c in df.columns]
    df = df.drop_duplicates(subset=dedup).reset_index(drop=True)
    n_dedup = len(df)
    df = df[df["satellite"].astype(str).isin(satellites)].reset_index(drop=True)
    df["acq_date"] = pd.to_datetime(df["acq_date"])
    df["year"] = df["acq_date"].dt.year.astype(int)
    stats = {"rows_read": n_read, "after_dedup": n_dedup, "after_satellite": len(df)}
    return df, stats


def describe_versions(df: pd.DataFrame) -> pd.DataFrame:
    """Rows per year x (version, type) for the data log."""
    cols = [c for c in ("version", "type") if c in df.columns]
    return df.groupby(["year", *cols]).size().unstack(cols, fill_value=0)


def label_split(years: np.ndarray, train: tuple[int, int], val: tuple[int, int]) -> np.ndarray:
    years = np.asarray(years)
    out = np.full(years.shape, UNUSED, dtype=object)
    out[(years >= train[0]) & (years <= train[1])] = TRAIN
    out[(years >= val[0]) & (years <= val[1])] = VAL
    return out


def prefilter(df: pd.DataFrame, buffer_geom, cfg: FirmsConfig, record: Callable | None = None) -> pd.DataFrame:
    """Filters 1-3 (buffer, type, confidence); keeps the input index."""
    cur = df[shapely.contains_xy(buffer_geom, df["x"].to_numpy(), df["y"].to_numpy())]
    if record:
        record("in_buffer", cur)
    cur = cur[cur["type"].isin(cfg.keep_types)]
    if record:
        record("type0", cur)
    if cfg.drop_low_confidence:
        low = {v.lower() for v in cfg.low_confidence_values}
        cur = cur[~cur["confidence"].astype(str).str.lower().isin(low)]
    if record:
        record("conf_not_low", cur)
    return cur


def apply_filters(
    df: pd.DataFrame,
    buffer_geom,
    wildland_frac: Callable[[np.ndarray, np.ndarray], np.ndarray],
    cfg: FirmsConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply the filters in order. ``df`` needs projected ``x``, ``y`` columns.

    Returns (kept points with ``split``, ``wildland_frac`` and ``src_index`` (the
    row label in ``df``) columns, counts table step x year).
    """
    years = sorted(set(cfg.years) | set(df["year"].unique().tolist()))
    counts = pd.DataFrame(0, index=list(STEPS), columns=years, dtype=int)

    def record(step: str, frame: pd.DataFrame) -> None:
        vc = frame["year"].value_counts()
        counts.loc[step, vc.index] = vc.to_numpy()

    record("raw", df)
    cur = prefilter(df, buffer_geom, cfg, record)
    frac = wildland_frac(cur["x"].to_numpy(), cur["y"].to_numpy())
    cur = cur.assign(wildland_frac=frac)
    cur = cur[cur["wildland_frac"] >= cfg.wildland_min_frac]
    record("wildland", cur)
    cur = cur.assign(split=label_split(cur["year"].to_numpy(), cfg.train_years, cfg.validation_years))
    cur = cur[cur["split"] != UNUSED]
    record("labelled", cur)

    counts[TOTAL] = counts.sum(axis=1)
    counts.index.name = "step"
    return cur.assign(src_index=cur.index.to_numpy()).reset_index(drop=True), counts


def persistence_check(points: pd.DataFrame, kept: np.ndarray, static: pd.DataFrame, bin_m: float) -> pd.DataFrame:
    """Per bin of ``bin_m`` metres over ``points`` (detections before the wildland
    mask): detections, distinct days and years, how many detections passed all
    filters (``kept``, boolean per point) and the distance from the bin's centroid
    to the nearest ``static`` point (FIRMS type 2). Sorted most persistent first."""
    cols = ["bin_x", "bin_y", "x", "y", "n_detections", "n_kept", "n_days", "n_years", "years", "nearest_static_m"]
    if points.empty:
        return pd.DataFrame(columns=cols)
    df = points.assign(
        bin_x=np.floor(points["x"].to_numpy() / bin_m).astype(np.int64),
        bin_y=np.floor(points["y"].to_numpy() / bin_m).astype(np.int64),
        day=points["acq_date"].dt.normalize(),
        kept=np.asarray(kept, dtype=bool),
    )
    g = df.groupby(["bin_x", "bin_y"])
    t = pd.DataFrame({
        "x": g["x"].mean(),
        "y": g["y"].mean(),
        "n_detections": g.size(),
        "n_kept": g["kept"].sum().astype(np.int64),
        "n_days": g["day"].nunique(),
        "n_years": g["year"].nunique(),
        "years": g["year"].agg(lambda v: " ".join(str(y) for y in sorted(set(v)))),
    }).reset_index()  # fmt: skip
    if len(static):
        d, _ = cKDTree(static[["x", "y"]].to_numpy()).query(t[["x", "y"]].to_numpy())
        t["nearest_static_m"] = d
    else:
        t["nearest_static_m"] = np.inf
    return t.sort_values(["n_years", "n_days", "n_detections"], ascending=False, kind="stable").reset_index(drop=True)[cols]


def persistence_distribution(table: pd.DataFrame) -> pd.DataFrame:
    """Bins and detections by the number of distinct years a bin was detected in."""
    return table.groupby("n_years").agg(
        bins=("n_detections", "size"), detections=("n_detections", "sum"), kept=("n_kept", "sum"),
        bins_with_kept=("n_kept", lambda v: int((v > 0).sum())),
    )
