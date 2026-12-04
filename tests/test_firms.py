"""FIRMS loading, filter order/logic and split labels (no network)."""

import numpy as np
import pandas as pd
import pytest
import shapely

from wfo.config import load_risk
from wfo.data import firms
from wfo.data.boundary import district_ids


@pytest.fixture(scope="module")
def fcfg():
    return load_risk().firms


def _points():
    # name, x, y, year, type, confidence -> expected fate
    rows = [
        ("keep_train", 100, 100, 2015, 0, "n"),
        ("out_buffer", 2000, 100, 2015, 0, "n"),
        ("type2_low", 100, 100, 2015, 2, "l"),  # fails type AND confidence: removed at the type step
        ("low_conf", 100, 100, 2016, 0, "l"),
        ("not_wild", 800, 100, 2016, 0, "h"),
        ("keep_val", 100, 200, 2023, 0, "h"),
        ("before_period", 100, 300, 2011, 0, "n"),
    ]
    return pd.DataFrame(rows, columns=["name", "x", "y", "year", "type", "confidence"])


def _wild_west(x, y):
    return np.where(np.asarray(x) < 500, 1.0, 0.0)


def test_filters_order_and_counts(fcfg):
    kept, counts = firms.apply_filters(_points(), shapely.box(0, 0, 1000, 1000), _wild_west, fcfg)
    assert sorted(kept["name"]) == ["keep_train", "keep_val"]
    assert dict(zip(kept["name"], kept["split"])) == {"keep_train": "train", "keep_val": "val"}
    assert list(counts.index) == list(firms.STEPS)
    tot = counts[firms.TOTAL]
    assert tot.tolist() == [7, 6, 5, 4, 3, 2]
    # per-year view: the type-2 low-confidence point leaves at "type0", not at "conf_not_low"
    assert counts.loc["in_buffer", 2015] == 2 and counts.loc["type0", 2015] == 1
    assert counts.loc["type0", 2016] == 2 and counts.loc["conf_not_low", 2016] == 1
    assert counts.loc["wildland", 2016] == 0
    assert counts.loc["wildland", 2011] == 1 and counts.loc["labelled", 2011] == 0
    assert set(fcfg.years) <= set(counts.columns)


def test_wildland_threshold_is_inclusive(fcfg):
    pts = _points().iloc[[0, 0]].assign(name=["half", "forty"])
    fracs = iter([np.array([0.5, 0.4])])
    kept, _ = firms.apply_filters(pts, shapely.box(0, 0, 1000, 1000), lambda x, y: next(fracs), fcfg)
    assert kept["name"].tolist() == ["half"]
    assert kept["wildland_frac"].tolist() == [0.5]


def test_confidence_filter_can_be_disabled(fcfg):
    import dataclasses

    cfg = dataclasses.replace(fcfg, drop_low_confidence=False)
    kept, _ = firms.apply_filters(_points(), shapely.box(0, 0, 1000, 1000), _wild_west, cfg)
    assert "low_conf" in set(kept["name"])


def test_label_split():
    years = np.array([2011, 2012, 2021, 2022, 2025, 2026])
    out = firms.label_split(years, (2012, 2021), (2022, 2025))
    assert out.tolist() == ["unused", "train", "train", "val", "val", "unused"]


def _write_csv(path, rows, drop=None):
    cols = ["latitude", "longitude", "acq_date", "acq_time", "satellite", "instrument", "confidence", "version", "frp", "type"]
    df = pd.DataFrame(rows, columns=cols)
    if drop:
        df = df.drop(columns=drop)
    df.to_csv(path, index=False)


def test_read_csvs_dedup_satellite_and_columns(tmp_path):
    a = [(37.1, 28.3, "2015-08-01", "1030", "N", "VIIRS", "n", "2", 5.0, 0),
         (37.2, 28.4, "2015-08-02", "1100", "1", "VIIRS", "n", "2", 5.0, 0)]  # NOAA-20 row
    b = [(37.1, 28.3, "2015-08-01", "1030", "N", "VIIRS", "n", "2", 5.0, 0),  # duplicate of a[0]
         (37.3, 28.5, "2021-07-30", "0100", "N", "VIIRS", "h", "2", 50.0, 0)]
    _write_csv(tmp_path / "a.csv", a)
    _write_csv(tmp_path / "b.csv", b)
    df, stats = firms.read_csvs(sorted(tmp_path.glob("*.csv")), ("N",))
    assert stats == {"rows_read": 4, "after_dedup": 3, "after_satellite": 2}
    assert df["year"].tolist() == [2015, 2021]
    assert df["acq_time"].tolist() == ["1030", "0100"]  # leading zero kept
    versions = firms.describe_versions(df)
    assert versions.loc[2021].sum() == 1

    _write_csv(tmp_path / "c.csv", a, drop=["type"])
    with pytest.raises(firms.FirmsError, match=r"c\.csv.*type"):
        firms.read_csvs([tmp_path / "c.csv"], ("N",))
    with pytest.raises(firms.FirmsError, match="no FIRMS"):
        firms.read_csvs([], ("N",))


def test_district_ids_from_relation_members():
    rel = {"elements": [{"members": [
        {"type": "relation", "ref": 11, "role": "subarea"},
        {"type": "way", "ref": 5, "role": "outer"},
        {"type": "node", "ref": 7, "role": "admin_centre"},
        {"type": "relation", "ref": 12, "role": "subarea"},
    ]}]}
    assert district_ids(rel, "subarea") == [11, 12]


def test_persistence_check_bins_years_and_static_distance(fcfg):
    b = fcfg.persistence_bin_m
    pts = pd.DataFrame({
        "x": [10.0, 20.0, 30.0, 5 * b + 10.0],
        "y": [10.0, 15.0, 20.0, 10.0],
        "acq_date": pd.to_datetime(["2013-08-01", "2016-07-01", "2016-07-01", "2021-07-30"]),
        "year": [2013, 2016, 2016, 2021],
    })  # fmt: skip
    static = pd.DataFrame({"x": [20.0], "y": [115.0]})
    t = firms.persistence_check(pts, np.array([False, False, True, True]), static, b)
    assert t["n_years"].tolist() == [2, 1]
    top = t.iloc[0]
    assert (top["n_detections"], top["n_kept"], top["n_days"], top["years"]) == (3, 1, 2, "2013 2016")
    assert top["nearest_static_m"] == pytest.approx(100.0)
    dist = firms.persistence_distribution(t)
    assert dist.loc[2, "bins"] == 1 and dist.loc[2, "kept"] == 1 and dist.loc[1, "detections"] == 1
    assert firms.persistence_check(pts.iloc[:0], np.zeros(0, bool), static, b).empty


def test_prefilter_keeps_index_and_apply_filters_reports_source_rows(fcfg):
    pts = _points().set_index(pd.Index(range(100, 107)))
    pre = firms.prefilter(pts, shapely.box(0, 0, 1000, 1000), fcfg)
    assert sorted(pre["name"]) == ["before_period", "keep_train", "keep_val", "not_wild"]
    assert set(pre.index) <= set(pts.index)
    kept, _ = firms.apply_filters(pts, shapely.box(0, 0, 1000, 1000), _wild_west, fcfg)
    assert pts.loc[kept["src_index"], "name"].tolist() == kept["name"].tolist()
