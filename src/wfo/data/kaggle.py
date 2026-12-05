"""Optional cross-check of FIRMS against the Kaggle Türkiye wildfire CSVs.

If ``<raw.kaggle>/*.csv`` exists, S-NPP rows of both sources are restricted to
the province buffer and the overlapping date range, then compared per year:
point counts and the share of points with a counterpart in the other source
(same acquisition date, within ``kaggle.match_radius_m``). Otherwise the
comparison is skipped and the skip is logged and recorded in the manifest.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree

log = logging.getLogger(__name__)

_NEEDED = ("latitude", "longitude", "acq_date", "satellite")


def matched_share(a: pd.DataFrame, b: pd.DataFrame, radius: float) -> float:
    """Share of points in ``a`` with a point of ``b`` on the same date within ``radius``."""
    if len(a) == 0:
        return float("nan")
    hits = 0
    b_by_date = {d: g for d, g in b.groupby("acq_date")}
    for d, ga in a.groupby("acq_date"):
        gb = b_by_date.get(d)
        if gb is None:
            continue
        dist, _ = cKDTree(gb[["x", "y"]].to_numpy()).query(ga[["x", "y"]].to_numpy(), k=1)
        hits += int((dist <= radius).sum())
    return hits / len(a)


def compare(kag: pd.DataFrame, fir: pd.DataFrame, radius: float) -> pd.DataFrame:
    """Per-year comparison over the overlapping date range. Both frames need
    ``x, y, acq_date (datetime), year``."""
    start = max(kag["acq_date"].min(), fir["acq_date"].min())
    end = min(kag["acq_date"].max(), fir["acq_date"].max())
    kag = kag[(kag["acq_date"] >= start) & (kag["acq_date"] <= end)]
    fir = fir[(fir["acq_date"] >= start) & (fir["acq_date"] <= end)]
    rows = []
    for year in sorted(set(kag["year"]) | set(fir["year"])):
        k, f = kag[kag["year"] == year], fir[fir["year"] == year]
        rows.append({
            "year": year,
            "n_kaggle": len(k),
            "n_firms": len(f),
            "kaggle_matched_in_firms": matched_share(k, f, radius),
            "firms_matched_in_kaggle": matched_share(f, k, radius),
        })
    out = pd.DataFrame(rows)
    out.attrs["period"] = (str(start.date()), str(end.date()))
    return out


def compare_if_present(cfg, firms_points: pd.DataFrame, province_m, out_csv: Path) -> dict:
    from pyproj import Transformer

    kc = cfg.risk.kaggle
    raw_dir = cfg.path(cfg.paths.raw.kaggle)
    files = sorted(raw_dir.glob(kc.file_glob)) if raw_dir.is_dir() else []
    if not files:
        log.info("Kaggle comparison skipped: no files in %s", raw_dir)
        return {"status": "skipped", "reason": f"no files matching {kc.file_glob} in {cfg.rel(raw_dir)}"}

    frames = []
    for p in files:
        df = pd.read_csv(p, dtype={"satellite": str})
        if any(c not in df.columns for c in _NEEDED):
            log.warning("Kaggle file %s lacks columns %s; ignored", p.name, [c for c in _NEEDED if c not in df.columns])
            continue
        frames.append(df.assign(source_file=p.name))
    if not frames:
        return {"status": "skipped", "reason": "no Kaggle file has the needed columns", "files": [p.name for p in files]}
    kag = pd.concat(frames, ignore_index=True)
    kag = kag[kag["satellite"].astype(str).isin(kc.satellites)].drop_duplicates(
        subset=["latitude", "longitude", "acq_date", "satellite"]
    )
    tr = Transformer.from_crs("EPSG:4326", cfg.region.crs, always_xy=True)
    x, y = tr.transform(kag["longitude"].to_numpy(), kag["latitude"].to_numpy())
    kag = kag.assign(x=x, y=y, acq_date=pd.to_datetime(kag["acq_date"]))
    kag = kag.assign(year=kag["acq_date"].dt.year)

    buffer_geom = province_m.buffer(cfg.risk.firms.buffer_bandwidths * cfg.risk.density.kde_bandwidth_m)
    kag = kag[shapely.contains_xy(buffer_geom, kag["x"].to_numpy(), kag["y"].to_numpy())]
    fir = firms_points[shapely.contains_xy(buffer_geom, firms_points["x"].to_numpy(), firms_points["y"].to_numpy())]
    table = compare(kag, fir, kc.match_radius_m)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_csv, index=False)
    log.info("Kaggle comparison (%s to %s) written to %s", *table.attrs["period"], out_csv)
    return {"status": "done", "files": [p.name for p in files], "period": table.attrs["period"],
            "table": table.replace({np.nan: None}).to_dict(orient="records")}
