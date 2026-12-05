"""Phase 3: travel times, road classes, viewshed aggregation, candidate selection (no network)."""

import dataclasses

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely

from wfo.candidates import existing, roads, select, travel
from wfo.candidates.build import (
    allowed_fraction,
    assemble_instance,
    candidate_table,
    check_grid_alignment,
    coverage_shares,
    demand_table,
    distance_to_lines,
)
from wfo.candidates.viewshed import Dem, Viewshed, cell_pixel_counts, local_maxima, visible_fraction
from wfo.config import load_resources
from wfo.data.landcover import ClassRaster
from wfo.grid.build_grid import Lattice
from wfo.model.instance import load_instance, make_meta, save_instance


@pytest.fixture(scope="module")
def res():
    return load_resources()


# ---- helicopter ---------------------------------------------------------------


def test_heli_minutes_formula(res):
    h = res.helicopter
    cells = np.array([[0.0, 0.0], [3000.0, 4000.0]])
    cands = np.array([[0.0, 0.0], [14800.0, 0.0]])
    t = travel.heli_minutes(cells, cands, h.setup_min, h.speed_kmh)
    assert t.shape == (2, 2)
    assert t[0, 0] == pytest.approx(h.setup_min)  # distance 0 -> setup only
    assert t[0, 1] == pytest.approx(10.0 + 14.8 / 148.0 * 60.0)  # 16 min
    assert t[1, 0] == pytest.approx(10.0 + 5.0 / 148.0 * 60.0)


# ---- road classes -------------------------------------------------------------


@pytest.mark.parametrize("highway, surface, tracktype, expected", [
    ("primary", None, None, ("asphalt", "highway")),
    ("track", None, None, ("forest", "highway")),
    ("unclassified", None, None, ("gravel", "highway")),
    ("track", "asphalt", None, ("asphalt", "surface")),        # surface beats highway
    ("residential", "dirt", None, ("forest", "surface")),
    ("track", None, "grade1", ("gravel", "tracktype")),
    ("track", None, "grade4", ("forest", "tracktype")),
    ("track", "gravel", "grade5", ("gravel", "surface")),      # surface beats tracktype
    ("track", "unknown_surface", "grade2", ("gravel", "tracktype")),
    ("path", None, None, (None, None)),
    ("footway", "asphalt", None, (None, None)),
    ("primary;track", None, None, ("forest", "highway")),       # merged edge: slowest class
    (["secondary", "service"], None, None, ("gravel", "highway")),
    ("['tertiary', 'track']", None, None, ("forest", "highway")),
    ("track", float("nan"), "", ("forest", "highway")),
])  # fmt: skip
def test_road_class_mapping(res, highway, surface, tracktype, expected):
    assert roads.road_class(highway, surface, tracktype, res.engine) == expected


def test_speeds_follow_condition(res):
    e = res.engine
    assert [e.speed(c) for c in ("asphalt", "gravel", "forest")] == [50.0, 40.0, 25.0]
    good = dataclasses.replace(e, speed_condition="good")
    poor = dataclasses.replace(e, speed_condition="poor")
    assert [good.speed(c) for c in ("asphalt", "gravel", "forest")] == [60.0, 50.0, 30.0]
    assert [poor.speed(c) for c in ("asphalt", "gravel", "forest")] == [40.0, 30.0, 20.0]
    edges = pd.DataFrame({"highway": ["primary", "track", "path"], "surface": [None, None, None],
                          "tracktype": [None, "grade1", None], "length": [1000.0, 2000.0, 50.0],
                          "u": [1, 2, 3], "v": [2, 3, 4]})
    c = roads.classify_edges(edges, e)
    assert c["road_class"].tolist() == ["asphalt", "gravel"]  # the path is dropped
    assert roads.edge_minutes(c["length"], c["speed_kmh"]).tolist() == pytest.approx([1.2, 3.0])


def test_class_km_counts_two_way_roads_once(res):
    edges = pd.DataFrame({"u": [1, 2, 2], "v": [2, 1, 3], "length": [1000.0, 1000.0, 500.0],
                          "highway": ["primary", "primary", "track"], "surface": None, "tracktype": None})
    km = roads.class_km(roads.classify_edges(edges, res.engine))
    assert km.loc["asphalt", "total"] == pytest.approx(1.0)
    assert km.loc["forest", "total"] == pytest.approx(0.5)
    assert km.loc["total", "total"] == pytest.approx(1.5)


# ---- off-road leg and engine network times ------------------------------------


def test_offroad_leg(res):
    nodes = np.array([[0.0, 0.0], [1000.0, 0.0]])
    idx, dist = travel.nearest_nodes(np.array([[0.0, 400.0], [900.0, 0.0]]), nodes)
    assert idx.tolist() == [0, 1] and dist.tolist() == pytest.approx([400.0, 100.0])
    assert travel.offroad_minutes(dist, res.engine.offroad_speed_kmh).tolist() == pytest.approx([6.0, 1.5])


def _toy_graph():
    # 0 -> 1 one-way fast (2 min); 1 -> 0 slow detour via 2 (5 + 5); node 3 only reachable (not strongly connected)
    nodes = pd.DataFrame({"node": [10, 11, 12, 13], "x": [0.0, 1000.0, 500.0, 5000.0], "y": [0.0, 0.0, 800.0, 0.0]})
    edges = pd.DataFrame({"u": [10, 11, 12, 11, 10], "v": [11, 12, 10, 13, 11],
                          "minutes": [2.0, 5.0, 5.0, 1.0, 3.0], "length": [1000.0, 950.0, 950.0, 4000.0, 1200.0]})
    return nodes, edges


def test_routing_graph_scc_and_parallel_edges():
    nodes, edges = _toy_graph()
    g = roads.routing_graph(nodes, edges)
    assert g.node_id.tolist() == [10, 11, 12]  # node 13 has no way back
    assert g.minutes[0, 1] == 2.0  # parallel edge of 3 min dropped
    assert g.length_m[0, 1] == 1000.0  # length of the chosen (fastest) edge


def _toy_with_geometry():
    nodes, edges = _toy_graph()
    xy = dict(zip(nodes["node"], zip(nodes["x"], nodes["y"])))
    geoms = [shapely.LineString([xy[u], xy[v]]) for u, v in zip(edges["u"], edges["v"])]
    # 10 -> 11 gets a middle vertex at (500, 0); its parallel 3-min edge stays straight
    geoms[0] = shapely.LineString([xy[10], (500.0, 0.0), xy[11]])
    return nodes, edges.assign(geometry=geoms)


def test_road_vertices_offsets():
    nodes, edges = _toy_with_geometry()
    g = roads.routing_graph(nodes, edges)
    ge = roads.graph_edges(g, edges)
    assert len(ge) == 4  # the edge to node 13 (outside the component) is dropped
    rv = travel.road_vertices(g.xy, ge["start"].to_numpy(), ge["minutes"].to_numpy(), ge.geometry.to_numpy())
    mid = np.flatnonzero(np.all(np.isclose(rv.xy, [500.0, 0.0]), axis=1))
    assert mid.size == 1 and rv.start[mid[0]] == 0 and rv.offset_min[mid[0]] == pytest.approx(1.0)  # half of 2 min
    assert rv.offset_min[:3].tolist() == [0.0, 0.0, 0.0]  # graph nodes themselves


def test_engine_minutes_snap_to_vertex_one_way_and_legs(res):
    nodes, edges = _toy_with_geometry()
    g = roads.routing_graph(nodes, edges)
    ge = roads.graph_edges(g, edges)
    rv = travel.road_vertices(g.xy, ge["start"].to_numpy(), ge["minutes"].to_numpy(), ge.geometry.to_numpy())
    cells = np.array([[500.0, 200.0], [1000.0, 100.0], [0.0, -200.0]])
    snap = travel.snap_cells(cells, rv)
    assert snap.dist_m.tolist() == pytest.approx([200.0, 100.0, 200.0])
    assert np.allclose(snap.vertex_xy[0], [500.0, 0.0])  # a vertex inside the simplified edge, not a node
    t = travel.engine_minutes(g.minutes, np.array([0, 1]), snap, res.engine.offroad_speed_kmh, res.engine.setup_min)
    s = res.engine.setup_min
    assert t[0, 0] == pytest.approx(s + 1.0 + 3.0)    # 10 -> half of the 2-min edge, 200 m on foot
    assert t[0, 1] == pytest.approx(s + 10.0 + 1.0 + 3.0)  # one-way: from 11 only via 12 -> 10, then along
    assert t[1, 0] == pytest.approx(s + 2.0 + 1.5)    # vertex = node 11 (entries from both edges; fastest kept)
    assert t[1, 1] == pytest.approx(s + 0.0 + 1.5)
    assert t[2, 1] == pytest.approx(s + 10.0 + 3.0)
    assert travel.best_entry(g.minutes, 1, snap, 0) == (0, pytest.approx(1.0))
    r = travel.route(g.minutes, g.length_m, 1, 0)
    assert r["nodes"] == [1, 2, 0] and r["minutes"] == pytest.approx(10.0) and r["length_m"] == pytest.approx(1900.0)
    same = travel.route(g.minutes, g.length_m, 2, 2)  # candidate node = entry node
    assert same["nodes"] == [2] and same["minutes"] == 0.0 and same["length_m"] == 0.0
    one = travel.route(g.minutes, g.length_m, 0, 1)
    assert one["minutes"] == pytest.approx(2.0) and one["length_m"] == pytest.approx(1000.0)


def test_network_minutes_matches_brute_force():
    from scipy.sparse import csr_matrix

    rng = np.random.default_rng(1)
    n = 30
    u, v = rng.integers(0, n, 120), rng.integers(0, n, 120)
    keep = u != v
    u, v = u[keep], v[keep]
    wts = rng.uniform(1, 10, u.size)
    # fastest parallel edge, as routing_graph keeps it
    df = pd.DataFrame({"u": u, "v": v, "w": wts}).groupby(["u", "v"], as_index=False)["w"].min()
    D = np.full((n, n), np.inf)
    np.fill_diagonal(D, 0.0)
    D[df["u"], df["v"]] = df["w"]
    for k in range(n):  # Floyd-Warshall
        D = np.minimum(D, D[:, [k]] + D[[k], :])
    g = csr_matrix((df["w"], (df["u"], df["v"])), shape=(n, n))
    src, tgt = np.array([0, 5, 7, 7]), np.array([3, 3, 9, 0, 29])
    got = travel.network_minutes(g, src, tgt, chunk=3)
    assert np.allclose(got, D[np.ix_(src, tgt)].T)


# ---- viewshed -> cells --------------------------------------------------------


def test_visible_fraction_aggregation_and_inclusive_threshold():
    lat = Lattice(x0=0.0, y0=200.0, cell=100.0, nrows=2, ncols=2)
    total = np.array([100, 100, 100, 100])  # 10 m pixels, 10 x 10 per cell
    vis = np.zeros((20, 20), dtype=bool)
    vis[:10, :5] = True  # half of cell 0 (NW)
    vis[10:, 10:] = True  # all of cell 3 (SE)
    f = visible_fraction(vis, 0.0, 200.0, 10.0, lat, total)
    assert f.tolist() == [0.5, 0.0, 0.0, 1.0]
    assert (f >= 0.5).tolist() == [True, False, False, True]  # threshold is inclusive
    # a window offset by one cell maps to the right ids
    f2 = visible_fraction(np.ones((10, 10), dtype=bool), 100.0, 100.0, 10.0, lat, total)
    assert f2.tolist() == [0.0, 0.0, 0.0, 1.0]


def test_cell_pixel_counts_ignore_nodata():
    vals = np.zeros((20, 20), dtype=np.float32)
    vals[:5, :5] = np.nan
    d = Dem(vals, 0.0, 200.0, 10.0, "EPSG:32635")
    lat = Lattice(x0=0.0, y0=200.0, cell=100.0, nrows=2, ncols=2)
    assert cell_pixel_counts(d, lat).tolist() == [75, 100, 100, 100]


def test_gdal_viewshed_wall_blocks_cells(res):
    pytest.importorskip("osgeo")
    resm, n = 30.0, 200  # 6 km x 6 km
    z = np.zeros((n, n), dtype=np.float32)
    z[:, 100] = 2000.0  # north-south wall at x = 3000-3030 m
    x0, y0 = 500000.0, 4100000.0
    d = Dem(z, x0, y0, resm, "EPSG:32635")
    lat = Lattice(x0=x0, y0=y0, cell=1000.0, nrows=6, ncols=6)
    vs = Viewshed(d, res.tower)
    total = cell_pixel_counts(d, lat)
    f = vs.cell_fraction(x0 + 1500.0, y0 - 3000.0, lat, total).reshape(6, 6)
    assert np.all(f[:, :3] > 0.99)  # observer side of the wall
    assert np.all(f[:, 4:] == 0.0)  # behind the wall
    assert np.all(f[:, 3] < res.tower.min_visible_frac)


def test_local_maxima_toy_dem():
    yy, xx = np.mgrid[0:60, 0:80]
    z = 100 * np.exp(-((xx - 20) ** 2 + (yy - 30) ** 2) / 50.0) + 60 * np.exp(-((xx - 60) ** 2 + (yy - 15) ** 2) / 40.0)
    z = z.astype(np.float32)
    r, c = local_maxima(z, 11)
    assert sorted(zip(r.tolist(), c.tolist())) == [(15, 60), (30, 20)]
    flat = np.ones((20, 20), dtype=np.float32)
    assert local_maxima(flat, 5)[0].size == 0
    plateau = np.zeros((20, 20), dtype=np.float32)
    plateau[8:10, 8:11] = 5.0
    plateau[0, 0] = np.nan
    r, c = local_maxima(plateau, 5)
    assert (r.tolist(), c.tolist()) == ([8], [8])  # one pixel for the flat top


# ---- selection ----------------------------------------------------------------


def test_helibase_rules_and_counts(res):
    hc = res.candidates.helibase
    cells = pd.DataFrame({
        "settlement_dist_m": [1000, 6000, 1000, 1000, 1000, 1000],
        "road_dist_m": [100, 100, 600, 100, 100, 100],
        "elevation_m": [100, 100, 100, 800, 100, np.nan],
        "slope_pct": [10, 10, 10, 10, 30, 10],
        "allowed_frac": [0.9, 0.9, 0.9, 0.9, 0.9, 0.9],
    })
    rules = select.helibase_rules(cells, hc)
    assert list(rules.columns) == list(select.HELIBASE_RULES)
    assert rules.all(axis=1).tolist() == [True, False, False, False, False, False]
    boundary = cells.iloc[[0]].assign(settlement_dist_m=5000.0, road_dist_m=500.0, elevation_m=750.0,
                                      slope_pct=25.0, allowed_frac=0.5)
    assert select.helibase_rules(boundary, hc).all(axis=1).item()  # thresholds are inclusive
    c = select.rule_counts(rules)
    assert c["fail_alone"].tolist() == [1, 1, 2, 1, 0]
    assert c["remaining_cumulative"].tolist() == [5, 4, 2, 1, 1]


def test_thin_by_block_picks_point_nearest_block_mean():
    x = np.array([100.0, 900.0, 500.0, 1200.0, 4100.0])
    y = np.array([100.0, 900.0, 450.0, 300.0, 4100.0])
    pick = select.thin_by_block(x, y, 1000.0)
    assert pick.tolist() == [2, 3, 4]  # block (0,0): mean (500, 483) -> point 2
    assert select.thin_by_block([], [], 1000.0).size == 0


def test_thin_by_spacing_one_per_block_nearest_centre():
    rng = np.random.default_rng(0)
    x, y = rng.uniform(0, 21000, 500), rng.uniform(0, 14000, 500)
    pick = select.thin_by_spacing(x, y, 7000.0)
    bx, by = select.block_index(x[pick], y[pick], 7000.0)
    assert len(set(zip(bx.tolist(), by.tolist()))) == pick.size == 6
    for i in pick:  # nearest to its block centre
        b = select.block_index(x, y, 7000.0)
        same = (b[0] == b[0][i]) & (b[1] == b[1][i])
        cx, cy = (b[0][i] + 0.5) * 7000.0, (b[1][i] + 0.5) * 7000.0
        assert np.hypot(x[i] - cx, y[i] - cy) == pytest.approx(np.hypot(x[same] - cx, y[same] - cy).min())


def test_rank_drop_near_and_allowed_fraction():
    assert select.rank_by_score(np.array([0.1, 0.5, 0.5, 0.2]), 3).tolist() == [1, 2, 3]
    keep = select.drop_near([0.0, 601.0, 2000.0], [0.0, 0.0, 0.0], [100.0], [0.0], 500.0)
    assert keep.tolist() == [False, True, True]
    codes = np.array([[311, 211, 0, 0], [111, 512, 0, 0]], dtype=np.uint16)
    lat = Lattice(x0=0.0, y0=200.0, cell=200.0, nrows=1, ncols=2)
    clc = ClassRaster(codes, 0.0, 200.0, 100.0)
    f = allowed_fraction(clc, lat, (311, 512))
    assert f.tolist() == [0.5, 0.0]  # cell 2 has no data


def test_greedy_coverage_picks_marginal_gain_not_individual_score():
    # cells 0-3 with weights; tower 0 and 1 see almost the same cells, tower 2 sees new ones.
    w = np.array([0.4, 0.3, 0.2, 0.1])
    V = np.array([[1, 1, 0, 0],    # 0.7
                  [1, 1, 0, 1],    # 0.8 (best alone)
                  [0, 0, 1, 1],    # 0.3
                  [0, 0, 1, 0]], dtype=bool)
    picks, gains = select.greedy_coverage(V, w, 2)
    assert picks.tolist() == [1, 2]  # top-score ranking would give [1, 0]
    assert gains.tolist() == pytest.approx([0.8, 0.2])
    assert select.rank_by_score(V.astype(float) @ w, 2).tolist() == [1, 0]
    # ties -> lower index; stops when nothing is left to cover
    picks, gains = select.greedy_coverage(np.array([[1, 0], [1, 0], [0, 1]], dtype=bool), np.array([0.5, 0.5]), 3)
    assert picks.tolist() == [0, 2] and gains.tolist() == [0.5, 0.5]
    # base coverage counts as covered
    picks, _ = select.greedy_coverage(V, w, 1, base=np.array([1, 1, 0, 0], dtype=bool))
    assert picks.tolist() == [2]
    assert select.greedy_coverage(V[:0], w, 3)[0].size == 0


def test_distance_to_lines():
    lines = [shapely.LineString([(0, 0), (1000, 0)]), shapely.LineString([(0, 500), (0, 900)])]
    d = distance_to_lines(np.array([[500.0, 300.0], [-100.0, 700.0], [2000.0, 0.0]]), lines)
    assert d.tolist() == pytest.approx([300.0, 100.0, 1000.0])


# ---- existing facilities -------------------------------------------------------


def test_osm_filters_and_site_merging(res):
    ex = res.existing
    elements = [
        {"type": "node", "id": 1, "lat": 37.0, "lon": 28.0,
         "tags": {"aeroway": "helipad", "name": "Yangın Helikopter Helipad", "operator": "Orman Genel Müdürlüğü"}},
        {"type": "node", "id": 2, "lat": 37.0, "lon": 28.0, "tags": {"aeroway": "helipad", "name": "Devlet Hastanesi"}},
        {"type": "way", "id": 3, "center": {"lat": 37.1, "lon": 28.1},
         "tags": {"aeroway": "heliport", "operator": "OGM"}},
        {"type": "node", "id": 4, "lat": 37.2, "lon": 28.2,
         "tags": {"man_made": "tower", "tower:type": "observation", "emergency": "fire_lookout"}},
        {"type": "node", "id": 5, "lat": 37.3, "lon": 28.3,
         "tags": {"man_made": "tower", "tower:type": "observation", "name": "Seyir Terası"}},
        {"type": "node", "id": 6, "lat": 37.4, "lon": 28.4,
         "tags": {"man_made": "tower", "tower:type": "observation", "name": "Bencik Yangın Gözetleme Kulesi"}},
        {"type": "relation", "id": 7, "tags": {"aeroway": "helipad", "name": "Orman"}},  # no centre -> skipped
    ]
    t = existing.elements_table(elements)
    assert len(t) == 6
    assert existing.forestry_helipads(t, ex.helipad_regex)["osm_id"].tolist() == [1, 3]
    assert existing.fire_towers(t, ex.tower_name_regex)["osm_id"].tolist() == [4, 6]
    airports = pd.DataFrame({"type": ["heliport", "heliport", "small_airport"],
                             "name": ["Fethiye Forest Management Directorate Heliport", "Hospital Heliport",
                                      "Forest Airfield"]})
    assert existing.forestry_heliports(airports, ex.ourairports_types, ex.ourairports_name_regex).index.tolist() == [0]

    pts = pd.DataFrame({"x": [0.0, 300.0, 900.0, 5000.0], "y": [0.0, 0.0, 0.0, 0.0], "name": ["A", "A", "", "B"],
                        "source": ["OSM", "OSM", "OurAirports", "OSM"], "source_id": ["n/1", "n/2", "TR-1", "n/3"]})
    sites = existing.merge_sites(pts, 700.0)  # chain 0-300-900 links into one site
    assert sites["n_members"].tolist() == [3, 1]
    assert sites.loc[0, "x"] == pytest.approx(400.0)
    assert sites.loc[0, "source"] == "OSM; OurAirports" and sites.loc[0, "name"] == "A"
    assert existing.merge_sites(pts.iloc[:0], 700.0).empty


# ---- assembly, alignment, round trip --------------------------------------------


def _toy_grid():
    lat = Lattice(x0=0.0, y0=3000.0, cell=1000.0, nrows=3, ncols=3)
    ids = np.array([7, 1, 4, 5, 8])
    w = np.array([0.1, 0.2, 0.0, 0.3, 0.4])
    is_demand = np.array([True, True, False, True, True])
    grid = gpd.GeoDataFrame({"cell_id": ids, "w": w, "is_demand": is_demand,
                             "slope_mean": ids * 2.0, "veg_score": np.full(ids.size, 0.5)}, geometry=lat.polygons(ids),
                            crs="EPSG:32635")
    return grid, lat


def test_assemble_instance_shapes_alignment_and_round_trip(tmp_path, res):
    grid, lat = _toy_grid()
    check_grid_alignment(grid, lat)
    demand = demand_table(grid, lat)
    assert demand["cell_id"].tolist() == [1, 5, 7, 8]  # demand cells in cell_id order
    assert demand["w"].tolist() == [0.2, 0.3, 0.1, 0.4]
    sites = pd.DataFrame({"name": ["Denizcik"], "source": ["OSM"], "source_ids": ["node/1"], "n_members": [1],
                          "x": [100.0], "y": [100.0]})
    heli = candidate_table(sites, np.array([[2500.0, 2500.0], [500.0, 2500.0]]), "rules")
    engine = candidate_table(pd.DataFrame(columns=existing.SITE_COLUMNS), np.array([[1500.0, 1500.0]]), "road_node")
    tower = candidate_table(sites.iloc[:0], np.zeros((0, 2)), "dem_peak")
    assert heli["id"].tolist() == [0, 1, 2] and heli["existing"].tolist() == [True, False, False]
    cell_xy = demand[["x", "y"]].to_numpy()
    T_h = travel.heli_minutes(cell_xy, heli[["x", "y"]].to_numpy(), res.helicopter.setup_min, res.helicopter.speed_kmh)
    T_a = np.full((4, 1), 12.0)
    V = np.zeros((0, 4), dtype=bool)
    inst = assemble_instance(demand, heli, engine, tower, T_h, T_a, V, make_meta("toy", "EPSG:32635", "test", None))
    assert (inst.n_cells, inst.n_heli, inst.n_engine, inst.n_tower) == (4, 3, 1, 0)
    assert inst.cell_id.tolist() == grid.loc[grid["is_demand"], "cell_id"].sort_values().tolist()
    assert inst.heli_existing.tolist() == [True, False, False] and not inst.engine_existing.any()
    assert np.allclose(inst.cell_xy[0], [1500.0, 2500.0])  # cell 1 = row 0, col 1
    assert inst.cell_slope_deg.tolist() == [2.0, 10.0, 14.0, 16.0]  # slope_mean follows the demand rows
    assert inst.cell_veg_score.tolist() == [0.5] * 4
    loaded = load_instance(save_instance(tmp_path / "toy.npz", inst))
    assert loaded.equals(inst)
    assert coverage_shares(T_a.min(axis=1), inst.w, (10.0, 15.0)) == {
        "<= 10 min": {"cells": 0.0, "weight": 0.0}, "<= 15 min": {"cells": 1.0, "weight": pytest.approx(1.0)}}


def test_grid_alignment_mismatch_raises():
    grid, lat = _toy_grid()
    shifted = Lattice(x0=lat.x0 + 500.0, y0=lat.y0, cell=lat.cell, nrows=lat.nrows, ncols=lat.ncols)
    with pytest.raises(RuntimeError, match="does not match the lattice"):
        check_grid_alignment(grid, shifted)
