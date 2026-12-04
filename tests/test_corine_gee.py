"""Earth Engine CORINE download window: bounding box, buffer and pixel snapping (no network)."""

import numpy as np
import pytest
import shapely
from pyproj import Transformer

from wfo.config import load_all
from wfo.data.corine_gee import Window, native_window, required_bounds, split_window, window_transform

NATIVE_CRS = "EPSG:3035"
NATIVE_TRANSFORM = [100, 0, 900000, 0, -100, 5500000]  # COPERNICUS/CORINE/V20/100m/2018, landcover


@pytest.fixture(scope="module")
def cfg():
    return load_all()


@pytest.fixture(scope="module")
def province():
    return shapely.box(560123.0, 4010456.0, 790789.0, 4165012.0)  # about Muğla's extent in EPSG:32635


def test_required_bounds_cover_buffer_plus_wildland_radius(cfg, province):
    b = required_bounds(province, cfg)
    margin = cfg.risk.firms.buffer_bandwidths * cfg.risk.density.kde_bandwidth_m + cfg.risk.firms.wildland_radius_m
    px0, py0, px1, py1 = province.bounds
    assert b[0] <= px0 - margin and b[1] <= py0 - margin and b[2] >= px1 + margin and b[3] >= py1 + margin
    # and not much more than one extra grid cell on each side
    cell = cfg.region.grid.cell_size_m
    assert b[0] > px0 - margin - cell and b[2] < px1 + margin + cell


def test_native_window_is_snapped_and_covers_the_bounds(cfg, province):
    b = required_bounds(province, cfg)
    w = native_window(b, cfg.region.crs, NATIVE_CRS, NATIVE_TRANSFORM)
    t = window_transform(NATIVE_TRANSFORM, w)
    assert (t[2] - 900000) % 100 == 0 and (t[5] - 5500000) % 100 == 0  # on the native pixel grid
    win_box = shapely.box(t[2], t[5] - 100 * w.nrows, t[2] + 100 * w.ncols, t[5])
    # the required rectangle, densified and transformed, lies inside the window
    need = shapely.segmentize(shapely.box(*b), 1000.0)
    tr = Transformer.from_crs(cfg.region.crs, NATIVE_CRS, always_xy=True)
    xs, ys = tr.transform(*np.asarray(need.exterior.coords).T)
    need_native = shapely.Polygon(np.column_stack([xs, ys]))
    assert win_box.contains(need_native)
    # tight: removing one pixel on any side loses coverage
    for dx0, dy0, dx1, dy1 in [(100, 0, 0, 0), (0, 100, 0, 0), (0, 0, -100, 0), (0, 0, 0, -100)]:
        x0, y0, x1, y1 = win_box.bounds
        assert not shapely.box(x0 + dx0, y0 + dy0, x1 + dx1, y1 + dy1).contains(need_native)


def test_native_window_rejects_sheared_transform(cfg, province):
    with pytest.raises(ValueError, match="north-up"):
        native_window(province.bounds, cfg.region.crs, NATIVE_CRS, [100, 1, 900000, 0, -100, 5500000])


def test_split_window_tiles_exactly():
    w = Window(col0=10, row0=20, ncols=7, nrows=5)
    parts = split_window(w)
    assert len(parts) == 4
    cover = np.zeros((40, 40), dtype=int)
    for p in parts:
        cover[p.row0 : p.row0 + p.nrows, p.col0 : p.col0 + p.ncols] += 1
    assert cover.sum() == 35 and cover.max() == 1
    assert cover[20:25, 10:17].min() == 1
    assert len(split_window(Window(0, 0, 1, 1))) == 1
