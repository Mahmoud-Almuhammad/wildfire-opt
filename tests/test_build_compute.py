"""End-to-end compute_grid on a tiny synthetic world (no files, no network)."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
import shapely

from wfo.config import load_all
from wfo.data import kaggle
from wfo.data.landcover import ClassRaster
from wfo.grid.build import GRID_COLUMNS, compute_grid, make_lattice, slope_stats, w_summary
from wfo.model.instance import W_SUM_ATOL


WORLD_BANDWIDTH_M = 2000.0  # the synthetic world's geometry (clusters ~2.3 km apart) is laid out for this


@pytest.fixture(scope="module")
def cfg():
    c = load_all()
    return dataclasses.replace(c, risk=dataclasses.replace(
        c.risk, density=dataclasses.replace(c.risk.density, kde_bandwidth_m=WORLD_BANDWIDTH_M)))


def _with_weights(cfg, **kw):
    return dataclasses.replace(cfg, risk=dataclasses.replace(
        cfg.risk, weights=dataclasses.replace(cfg.risk.weights, **kw)))


@pytest.fixture(scope="module")
def world(cfg):
    """10 x 8 km province; west half pine forest (312), east half farmland (211),
    a 1 km sea strip along the south edge; a fire cluster in the west."""
    province = shapely.box(10000, 10000, 20000, 18000)
    lattice = make_lattice(province, cfg)
    factor = round(cfg.region.grid.cell_size_m / cfg.risk.landcover.resolution_m)
    pixels = lattice.subdivide(factor)
    px = pixels.x0 + (np.arange(pixels.ncols) + 0.5) * pixels.cell
    py = pixels.y0 - (np.arange(pixels.nrows) + 0.5) * pixels.cell
    PX, PY = np.meshgrid(px, py)
    codes = np.where(PX < 15000, 312, 211).astype(np.uint16)
    codes[PY < 11000] = 523
    clc = ClassRaster(codes, pixels.x0, pixels.y0, pixels.cell)

    res = cfg.risk.dem.resolution_m
    x0, y0 = lattice.x0 - res, lattice.y0 + res
    w = int((lattice.ncols * lattice.cell + 2 * res) / res)
    h = int((lattice.nrows * lattice.cell + 2 * res) / res)
    X = x0 + (np.arange(w) + 0.5) * res
    dem = np.tile(1e-5 * (X - x0) ** 2, (h, 1))  # slope increases eastwards
    slope_mean, slope_max = slope_stats(dem, x0, y0, res, lattice)

    rng = np.random.default_rng(0)

    def dated(df, days):
        return df.assign(acq_date=pd.to_datetime((df["year"] * 1000 + days).astype(str), format="%Y%j"))

    # 60 scattered single-detection fires in the west (one per year-day) ...
    n = 60
    years, days = np.divmod(rng.choice(10 * 360, n, replace=False), 360)
    scattered = dated(pd.DataFrame({"x": rng.normal(12000, 400, n), "y": rng.normal(15000, 400, n),
                                    "year": 2012 + years, "type": 0, "confidence": "n"}), 1 + days)
    # ... and one large 3-day fire of 150 detections in the north-west in 2021
    nb = 150
    burst = dated(pd.DataFrame({"x": rng.uniform(11000, 11600, nb), "y": rng.uniform(17000, 17600, nb),
                                "year": 2021, "type": 0, "confidence": "h"}), 200 + np.arange(nb) % 3)
    train = pd.concat([scattered, burst], ignore_index=True)
    val = dated(pd.DataFrame({"x": rng.normal(13000, 300, 20), "y": rng.normal(13000, 300, 20),
                              "year": 2023, "type": 0, "confidence": "h"}), 150 + 7 * np.arange(20))
    noise = dated(pd.DataFrame({"x": [17000.0, 12000.0, 40000.0], "y": [15000.0, 15000.0, 15000.0],
                                "year": [2015, 2015, 2015], "type": [0, 2, 0], "confidence": ["n", "n", "n"]}),
                  np.array([100, 101, 102]))
    points = pd.concat([train, val, noise], ignore_index=True)
    return dict(province=province, lattice=lattice, clc=clc, slope_mean=slope_mean, slope_max=slope_max,
                points=points, train=train, val=val, n_scattered=n)


def _run(cfg, world, points=None):
    return compute_grid(world["province"], world["lattice"], world["clc"], world["slope_mean"],
                        world["slope_max"], world["points"] if points is None else points, cfg)


def _with_unit(cfg, unit):
    return dataclasses.replace(cfg, risk=dataclasses.replace(
        cfg.risk, density=dataclasses.replace(cfg.risk.density, unit=unit)))


def test_grid_cells_land_and_demand(cfg, world):
    res = _run(cfg, world)
    g = res.grid
    # 10 x 8 cells have their centroid in the province; the southern row is sea
    assert len(g) == 70
    assert set(GRID_COLUMNS) <= set(g.columns)
    assert g["is_demand"].sum() == 35  # the 5 western columns x 7 land rows
    cx = g.geometry.centroid.x
    assert (g.loc[cx < 15000, "forest_frac"] == 1.0).all() and (g.loc[cx > 15000, "forest_frac"] == 0.0).all()
    assert g.loc[cx < 15000, "veg_score"].eq(1.0).all()  # 312 scores 1.0
    assert g["cell_id"].is_unique and g["cell_id"].dtype == np.int64
    assert (g.geometry.area == cfg.region.grid.cell_size_m**2).all()


def test_w_properties(cfg, world):
    g = _run(cfg, world).grid
    d = g["is_demand"]
    assert abs(g.loc[d, "w"].sum() - 1.0) <= W_SUM_ATOL
    assert (g.loc[~d, "w"] == 0).all() and (g["w"] >= 0).all()
    s = w_summary(g)
    assert s["n_demand"] == 35 and s["sum"] == pytest.approx(1.0)


def test_baseline_w_is_density_plus_background(cfg, world):
    c = _with_weights(cfg, form="density_background")
    g = _run(c, world).grid
    d = g["is_demand"].to_numpy()
    dens = g.loc[d, "fire_density"].to_numpy()
    eps, n = c.risk.weights.background_share, int(d.sum())
    assert np.allclose(g.loc[d, "w"], (1 - eps) * dens / dens.sum() + eps / n)
    assert g.loc[d, "w"].min() >= eps / n
    # slope and vegetation do not enter w (but are still stored)
    flat = dict(world, slope_mean=np.zeros_like(world["slope_mean"]), slope_max=np.zeros_like(world["slope_max"]))
    assert np.array_equal(_run(c, flat).grid["w"], g["w"])
    assert {"slope_mean", "slope_max", "veg_score"} <= set(g.columns) and g["slope_mean"].notna().all()


def test_weighted_form_still_available(cfg, world):
    from wfo.grid.risk import risk_weights

    c = _with_weights(cfg, form="weighted")
    g = _run(c, world).grid
    wc = c.risk.weights
    expect, _ = risk_weights(g["fire_density"].to_numpy(), g["slope_mean"].to_numpy(), g["veg_score"].to_numpy(),
                             g["is_demand"].to_numpy(), wc.fire_density, wc.slope, wc.vegetation)
    assert np.allclose(g["w"], expect)
    assert not np.allclose(g["w"], _run(_with_weights(cfg, form="density_background"), world).grid["w"])


def test_points_filters_counts_and_density(cfg, world):
    res = _run(cfg, world)
    g, counts = res.grid, res.counts
    assert counts.loc["raw", "total"] == len(world["points"])
    assert counts.loc["in_buffer", "total"] == len(world["points"]) - 1  # x = 40 km is outside the buffer
    assert counts.loc["type0", "total"] == len(world["points"]) - 2
    # the farmland point at x = 17 km fails the wildland mask
    assert counts.loc["wildland", "total"] == len(world["points"]) - 3
    assert g["fire_count_train"].sum() == len(world["train"])
    assert g["fire_count_val"].sum() == len(world["val"])
    peak = g.loc[g["fire_density"].idxmax()].geometry.centroid  # event density peaks at the scattered cluster
    assert abs(peak.x - 12000) <= 1000 and abs(peak.y - 15000) <= 1000
    # slope rises eastwards in the synthetic DEM
    assert g.loc[g.geometry.centroid.x.idxmax(), "slope_mean"] > g.loc[g.geometry.centroid.x.idxmin(), "slope_mean"]


def test_events_and_density_unit(cfg, world):
    res = _run(cfg, world)
    g, ev = res.grid, res.events
    n_train_events = world["n_scattered"] + 1  # the 150-detection burst is one event
    assert (ev["split"] == "train").sum() == n_train_events
    assert (ev["split"] == "val").sum() == len(world["val"])  # one week apart: separate events
    assert ev["n_detections"].max() == 150 and ev.loc[ev["n_detections"].idxmax(), "duration_days"] == 3
    assert g["event_count_train"].sum() == n_train_events
    assert g["event_count_val"].sum() == len(world["val"])
    assert res.points["event_id"].isin(ev["event_id"]).all()
    # events: the scattered cluster dominates; detections: the burst does
    cell_of = lambda x, y: g.loc[g.geometry.contains(shapely.Point(x, y)).to_numpy(), "fire_density"].iloc[0]
    det = _run(_with_unit(cfg, "detections"), world).grid
    det_of = lambda x, y: det.loc[det.geometry.contains(shapely.Point(x, y)).to_numpy(), "fire_density"].iloc[0]
    assert cell_of(11500, 15500) > cell_of(11500, 17500)
    assert det_of(11500, 17500) > det_of(11500, 15500)
    assert not np.array_equal(g["w"], det["w"])
    assert abs(det.loc[det["is_demand"], "w"].sum() - 1.0) <= W_SUM_ATOL


def test_persistence_table(cfg, world):
    res = _run(cfg, world)
    p = res.persistence
    assert p["n_kept"].sum() == len(res.points)
    # the farmland point at x = 17 km passes filters 1-3 but not the wildland mask
    assert p["n_detections"].sum() == len(res.points) + 1
    assert (p["nearest_static_m"] >= 0).all() and np.isfinite(p["nearest_static_m"]).all()


def test_validation_points_never_enter_w(cfg, world):
    for unit in ("events", "detections"):
        c = _with_unit(cfg, unit)
        with_val = _run(c, world).grid
        without_val = _run(c, world, world["points"][world["points"]["year"] != 2023]).grid
        assert np.array_equal(with_val["w"], without_val["w"])
        assert np.array_equal(with_val["fire_density"], without_val["fire_density"])
        assert with_val["fire_count_val"].sum() > 0 and without_val["fire_count_val"].sum() == 0
        assert with_val["event_count_val"].sum() > 0 and without_val["event_count_val"].sum() == 0


def test_kaggle_compare_and_skip(cfg, world, tmp_path):
    d = pd.Timestamp("2020-08-01")
    kag = pd.DataFrame({"x": [0.0, 1000.0, 5000.0], "y": [0.0, 0.0, 0.0], "acq_date": [d, d, d], "year": 2020})
    fir = pd.DataFrame({"x": [100.0, 1300.0, 0.0], "y": [0.0, 0.0, 0.0],
                        "acq_date": [d, d, d + pd.Timedelta(days=1)], "year": 2020})
    t = kaggle.compare(kag, fir, 375.0)
    row = t.iloc[0]
    assert (row["n_kaggle"], row["n_firms"]) == (3, 2)  # the next-day FIRMS point is outside the overlap
    assert row["kaggle_matched_in_firms"] == pytest.approx(2 / 3)
    assert row["firms_matched_in_kaggle"] == pytest.approx(1.0)

    paths = dataclasses.replace(cfg.paths, raw=dataclasses.replace(cfg.paths.raw, kaggle=str(tmp_path / "none")))
    info = kaggle.compare_if_present(dataclasses.replace(cfg, paths=paths), world["points"], world["province"],
                                     tmp_path / "out.csv")
    assert info["status"] == "skipped" and not (tmp_path / "out.csv").exists()
