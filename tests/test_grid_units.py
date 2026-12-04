"""Unit tests for the lattice, land cover, slope and risk helpers (no network)."""

import math

import numpy as np
import pytest
import shapely

from wfo.config import load_risk
from wfo.data import dem, landcover
from wfo.data.landcover import ClassRaster, LandcoverError
from wfo.grid.build_grid import Lattice, aggregate_by_centre, blocks
from wfo.grid.risk import M2_PER_KM2, density_background_weights, kde_gaussian, minmax_over, risk_weights


@pytest.fixture(scope="module")
def lc_cfg():
    return load_risk().landcover


# ---------------------------------------------------------------- lattice


def test_lattice_aligned_to_cell_multiples():
    lat = Lattice.from_bounds((1234.0, 5678.0, 4321.0, 8765.0), 1000.0)
    assert (lat.x0, lat.y0, lat.ncols, lat.nrows) == (1000.0, 9000.0, 4, 4)
    padded = Lattice.from_bounds((1234.0, 5678.0, 4321.0, 8765.0), 1000.0, pad=500.0)
    assert (padded.x0, padded.y0, padded.ncols, padded.nrows) == (0.0, 10000.0, 5, 5)
    for v in (*lat.bounds, *padded.bounds):
        assert v % 1000.0 == 0


def test_lattice_ids_centres_polygons():
    lat = Lattice(x0=0.0, y0=3000.0, cell=1000.0, nrows=3, ncols=4)
    ids = np.arange(lat.n)
    r, c = lat.rows_cols(ids)
    assert np.array_equal(ids, r * lat.ncols + c)
    cx, cy = lat.centres()
    assert (cx[0], cy[0]) == (500.0, 2500.0)  # north-west cell
    assert (cx[-1], cy[-1]) == (3500.0, 500.0)  # south-east cell
    polys = lat.polygons(ids)
    assert np.allclose(shapely.area(polys), 1000.0**2)
    assert shapely.contains_xy(polys, cx, cy).all()


def test_locate_edges_and_outside():
    lat = Lattice(x0=0.0, y0=3000.0, cell=1000.0, nrows=3, ncols=4)
    x = np.array([0.0, 1000.0, 500.0, 3999.0, -1.0, 4000.0, 500.0])
    y = np.array([3000.0, 2500.0, 2000.0, 1.0, 2500.0, 2500.0, 3000.1])
    ids, inside = lat.locate(x, y)
    # NW corner -> cell 0; vertical edge -> east cell; horizontal edge -> south cell
    assert ids.tolist()[:4] == [0, 1, 4, 11]
    assert inside.tolist() == [True, True, True, True, False, False, False]
    assert ids[~inside].tolist() == [-1, -1, -1]
    assert lat.count_points(x, y).sum() == 4


def test_blocks_maps_pixels_to_cells():
    lat = Lattice(x0=0.0, y0=200.0, cell=100.0, nrows=2, ncols=3)
    data = np.arange(4 * 6).reshape(4, 6)  # 2 x 2 pixels per cell
    b = blocks(data, lat)
    assert b.shape == (6, 4)
    assert b[0].tolist() == [0, 1, 6, 7]
    assert b[5].tolist() == [16, 17, 22, 23]
    with pytest.raises(ValueError):
        blocks(np.zeros((5, 6)), lat)


def test_aggregate_by_centre_unaligned_pixels():
    lat = Lattice(x0=0.0, y0=90.0, cell=90.0, nrows=1, ncols=2)
    # 30 m raster with a one-pixel margin around the lattice
    values = np.arange(5 * 8, dtype=float).reshape(5, 8)
    values[2, 2] = np.nan
    mean, vmax, count = aggregate_by_centre(values, -30.0, 120.0, 30.0, lat)
    cell0 = values[1:4, 1:4]
    cell1 = values[1:4, 4:7]
    assert count.tolist() == [8, 9]
    assert mean[0] == pytest.approx(np.nanmean(cell0))
    assert vmax[0] == np.nanmax(cell0)
    assert mean[1] == pytest.approx(cell1.mean()) and vmax[1] == cell1.max()


# ---------------------------------------------------------------- land cover


def test_decode_grid_codes_and_clc_codes():
    raw = np.array([[23, 24], [48, 44]])
    assert landcover.decode(raw, "grid_code").tolist() == [[311, 312], [0, 523]]
    with pytest.raises(LandcoverError, match="clc_code"):
        landcover.decode(np.array([[312]]), "grid_code")
    assert landcover.decode(np.array([[312, 999]]), "clc_code").tolist() == [[312, 0]]


def test_cell_stats(lc_cfg):
    lat = Lattice(x0=0.0, y0=200.0, cell=200.0, nrows=1, ncols=2)
    codes = np.array([[312, 0, 323, 323], [523, 211, 323, 323]], dtype=np.uint16)
    land, forest, veg = landcover.cell_stats(ClassRaster(codes, 0.0, 200.0, 100.0), lat, lc_cfg)
    # cell 0: 312 (wild, 1.0), nodata, sea, 211 (agriculture)
    assert land[0] == pytest.approx(2 / 4)
    assert forest[0] == pytest.approx(1 / 3)  # over pixels with data
    assert veg[0] == pytest.approx(1.0 / 3)
    # cell 1: all maquis
    assert (land[1], forest[1], veg[1]) == (1.0, 1.0, pytest.approx(0.9))


def _brute_force_wild(x, y, clc, classes, radius):
    h, w = clc.codes.shape
    rr, cc = np.mgrid[0:h, 0:w]
    px, py = clc.x0 + (cc + 0.5) * clc.res, clc.y0 - (rr + 0.5) * clc.res
    out = []
    for xi, yi in zip(x, y):
        sel = (np.hypot(px - xi, py - yi) <= radius) & (clc.codes != 0)
        out.append(np.isin(clc.codes[sel], classes).mean() if sel.any() else 0.0)
    return np.array(out)


def test_wildland_fraction(lc_cfg):
    codes = np.full((10, 10), 211, dtype=np.uint16)
    codes[:, :5] = 312  # west half wildland
    clc = ClassRaster(codes, 0.0, 1000.0, 100.0)
    S, r = lc_cfg.forest_classes, 190.0
    frac = landcover.wildland_fraction_at_points(
        np.array([200.0, 800.0, 500.0]), np.array([550.0, 550.0, 550.0]), clc, S, r
    )
    assert frac.tolist() == [1.0, 0.0, 0.5]  # the boundary point sees exactly half
    rng = np.random.default_rng(0)
    x, y = rng.uniform(-100, 1100, 50), rng.uniform(-100, 1100, 50)
    assert np.allclose(landcover.wildland_fraction_at_points(x, y, clc, S, r), _brute_force_wild(x, y, clc, S, r))
    codes[:, 5:] = 0  # east half no data: excluded from the denominator
    assert landcover.wildland_fraction_at_points(np.array([500.0]), np.array([550.0]), clc, S, r)[0] == 1.0


def test_read_clc_missing_file_explains_download(lc_cfg, tmp_path):
    with pytest.raises(FileNotFoundError, match="corine_gee"):
        landcover.read_clc(lc_cfg, tmp_path / "nope.tif", "EPSG:32635", Lattice(0, 1000, 100, 10, 10))


@pytest.mark.parametrize("encoding, west, east, nodata", [("grid_code", 24, 12, 48), ("clc_code", 312, 211, 0)])
def test_read_clc_reprojects_and_decodes(lc_cfg, tmp_path, encoding, west, east, nodata):
    import dataclasses

    import rasterio
    from rasterio.transform import from_origin

    # source in EPSG:32635 on a 50 m grid; west half 312, east half 211; one masked corner
    src = np.full((40, 40), east, dtype=np.uint16)
    src[:, :20] = west
    src[:4, :4] = nodata
    path = tmp_path / "clc.tif"
    with rasterio.open(path, "w", driver="GTiff", height=40, width=40, count=1, dtype="uint16",
                       crs="EPSG:32635", transform=from_origin(500000, 4100000, 50, 50), nodata=nodata) as dst:
        dst.write(src, 1)
    pixels = Lattice(x0=500000.0, y0=4100000.0, cell=100.0, nrows=20, ncols=20)
    cfg = dataclasses.replace(lc_cfg, pixel_values=encoding)
    clc, info = landcover.read_clc(cfg, path, "EPSG:32635", pixels)
    assert clc.codes.shape == (20, 20)
    assert (clc.codes[:2, :2] == landcover.NODATA).all()  # masked -> no data (not land)
    assert (clc.codes[2:, :10] == 312).all() and (clc.codes[:, 10:] == 211).all()
    assert info["share_nodata"] == pytest.approx(4 / 400)


# ---------------------------------------------------------------- DEM / slope


def test_tile_names():
    names = dem.tiles_for_bounds(27.118, 36.235, 29.793, 37.602)
    assert len(names) == 6
    assert "Copernicus_DSM_COG_10_N36_00_E027_00_DEM" in names
    assert "Copernicus_DSM_COG_10_N37_00_E029_00_DEM" in names
    assert dem.tile_name(-1, -1) == "Copernicus_DSM_COG_10_S01_00_W001_00_DEM"


def test_slope_of_planar_dem():
    res, a, b = 30.0, 0.1, 0.05
    r, c = np.mgrid[0:20, 0:25]
    z = a * (c * res) + b * (-(r * res))  # rows run north -> south
    s = dem.slope_horn(z, res, res)
    expected = math.degrees(math.atan(math.hypot(a, b)))
    assert np.allclose(s[1:-1, 1:-1], expected)
    assert np.isnan(s[0]).all() and np.isnan(s[-1]).all() and np.isnan(s[:, 0]).all() and np.isnan(s[:, -1]).all()
    assert np.allclose(dem.slope_horn(np.full((5, 5), 7.0), res, res)[1:-1, 1:-1], 0.0)


def test_chunked_slope_equals_full():
    z = np.random.default_rng(1).normal(size=(53, 31)).cumsum(axis=0) * 10
    full = dem.slope_horn(z, 30.0, 30.0)
    chunked = dem.slope_horn_chunked(z, 30.0, chunk_rows=7)
    assert np.allclose(full, chunked, equal_nan=True)


# ---------------------------------------------------------------- KDE / risk


def test_kde_peak_and_normalisation():
    h = 2000.0
    peak = kde_gaussian([0.0], [0.0], [0.0], [0.0], h)[0]
    assert peak == pytest.approx(M2_PER_KM2 / (2 * math.pi * h**2))
    pts = np.array([[0.0, 0.0], [1500.0, -800.0], [-3000.0, 2500.0]])
    step = h / 4
    g = np.arange(-8 * h, 8 * h + step, step)
    gx, gy = np.meshgrid(g, g)
    dens = kde_gaussian(pts[:, 0], pts[:, 1], gx.ravel(), gy.ravel(), h)
    integral = dens.sum() * (step**2 / M2_PER_KM2)
    assert integral == pytest.approx(len(pts), rel=1e-3)
    assert kde_gaussian([], [], [0.0], [0.0], h).tolist() == [0.0]


def test_minmax_over_demand_only():
    v = np.array([5.0, 1.0, 3.0, 100.0])
    m = np.array([True, True, True, False])
    assert minmax_over(v, m).tolist() == [1.0, 0.0, 0.5, 0.0]
    assert minmax_over(np.array([2.0, 2.0, 9.0]), np.array([True, True, False])).tolist() == [0.0, 0.0, 0.0]
    with pytest.raises(ValueError, match="NaN"):
        minmax_over(np.array([np.nan, 1.0]), np.array([True, True]))


def test_risk_weights_sum_and_zero_outside():
    rng = np.random.default_rng(2)
    n = 50
    demand = rng.random(n) > 0.4
    w, comps = risk_weights(rng.random(n), rng.random(n) * 30, rng.random(n), demand, 0.5, 0.25, 0.25)
    assert w[demand].sum() == pytest.approx(1.0, abs=1e-12)
    assert (w[~demand] == 0).all() and (w >= 0).all()
    assert set(comps) == {"density_n", "slope_n", "veg_n"}
    with pytest.raises(ValueError, match="no demand"):
        risk_weights(np.ones(3), np.ones(3), np.ones(3), np.zeros(3, bool), 0.5, 0.25, 0.25)
    with pytest.raises(ValueError, match="zero"):
        risk_weights(np.ones(3), np.ones(3), np.ones(3), np.ones(3, bool), 0.5, 0.25, 0.25)


def test_density_background_weights():
    d = np.array([3.0, 1.0, 0.0, 99.0])
    demand = np.array([True, True, True, False])
    w = density_background_weights(d, demand, 0.5)
    assert w.tolist() == pytest.approx([0.5 * 0.75 + 0.5 / 3, 0.5 * 0.25 + 0.5 / 3, 0.5 / 3, 0.0])
    assert w[demand].sum() == pytest.approx(1.0)
    assert density_background_weights(d, demand, 0.0)[2] == 0.0
    assert np.allclose(density_background_weights(d, demand, 1.0)[demand], 1 / 3)  # uniform
    assert np.allclose(density_background_weights(np.zeros(3), np.ones(3, bool), 1.0), 1 / 3)
    with pytest.raises(ValueError, match="zero on every demand cell"):
        density_background_weights(np.zeros(3), np.ones(3, bool), 0.5)
    with pytest.raises(ValueError, match="no demand"):
        density_background_weights(d, np.zeros(4, bool), 0.5)


def test_read_clc_does_not_depend_on_output_extent(lc_cfg, tmp_path):
    import dataclasses

    import rasterio
    from rasterio.transform import from_origin

    from pyproj import Transformer

    # random classes in EPSG:3035 around the lattices; read onto two EPSG:32635 lattices of different extent
    cx, cy = Transformer.from_crs("EPSG:32635", "EPSG:3035", always_xy=True).transform(631000.0, 4124000.0)
    x0, y0 = round(cx / 100) * 100 - 15000, round(cy / 100) * 100 + 15000
    rng = np.random.default_rng(5)
    src = rng.choice([211, 312, 323, 523], size=(300, 300)).astype(np.uint16)
    path = tmp_path / "clc3035.tif"
    with rasterio.open(path, "w", driver="GTiff", height=300, width=300, count=1, dtype="uint16",
                       crs="EPSG:3035", transform=from_origin(x0, y0, 100, 100), nodata=0) as dst:
        dst.write(src, 1)
    cfg = dataclasses.replace(lc_cfg, pixel_values="clc_code")
    small = Lattice(x0=620000.0, y0=4130000.0, cell=100.0, nrows=120, ncols=120)
    big = Lattice(x0=615000.0, y0=4135000.0, cell=100.0, nrows=200, ncols=200)
    a, _ = landcover.read_clc(cfg, path, "EPSG:32635", small)
    b, _ = landcover.read_clc(cfg, path, "EPSG:32635", big)
    assert (a.codes != 0).mean() > 0.9
    assert np.array_equal(b.codes[50:170, 50:170], a.codes)
