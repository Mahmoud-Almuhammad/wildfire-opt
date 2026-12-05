"""Travel-time matrices (roadmap Phase 3).

* Helicopter: T_h[i, j] = setup + Euclidean distance(j, i) / speed.
* Engine: T_a[i, j] = setup + shortest directed network time from candidate
  node j to the road node nearest to cell i + off-road time from that node to
  the cell centroid at the off-road speed.

"Road node" = an OSM node of a drivable way, i.e. a vertex of the road
geometry. The routing graph is simplified (its nodes are junctions and
class changes), so a vertex usually lies inside a simplified edge u -> v; the
network time to it is time(j -> u) + the share of the edge's time up to the
vertex (by length). When several directed edges pass through the vertex
(two-way roads, junctions) the fastest entry is used, so one-way roads are
respected.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from wfo.units import travel_minutes

DIJKSTRA_CHUNK = 32  # sources per scipy dijkstra call (memory: chunk x n_nodes float64)


def pairwise_distance(a_xy: np.ndarray, b_xy: np.ndarray) -> np.ndarray:
    """(len(a), len(b)) Euclidean distances in metres."""
    a, b = np.asarray(a_xy, dtype=float), np.asarray(b_xy, dtype=float)
    return np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])


def heli_minutes(cell_xy: np.ndarray, cand_xy: np.ndarray, setup_min: float, speed_kmh: float) -> np.ndarray:
    """(n_cells, n_heli) minutes = setup + straight-line distance / speed."""
    return setup_min + travel_minutes(pairwise_distance(cell_xy, cand_xy), speed_kmh)


def nearest_nodes(points_xy: np.ndarray, node_xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(index of the nearest node, distance in metres) for each point."""
    from scipy.spatial import cKDTree

    dist, idx = cKDTree(np.asarray(node_xy, dtype=float)).query(np.asarray(points_xy, dtype=float))
    return idx.astype(np.int64), dist


def offroad_minutes(distance_m: np.ndarray, speed_kmh: float) -> np.ndarray:
    return travel_minutes(np.asarray(distance_m, dtype=float), speed_kmh)


def network_minutes(graph_minutes, sources: np.ndarray, targets: np.ndarray, chunk: int = DIJKSTRA_CHUNK) -> np.ndarray:
    """(len(targets), len(sources)) shortest directed path minutes from each source
    node to each target node (node indices of ``graph_minutes``)."""
    from scipy.sparse.csgraph import dijkstra

    sources = np.asarray(sources, dtype=np.int64)
    uniq, inverse = np.unique(np.asarray(targets, dtype=np.int64), return_inverse=True)
    out = np.empty((uniq.size, sources.size))
    for start in range(0, sources.size, chunk):
        src = sources[start : start + chunk]
        d = dijkstra(graph_minutes, directed=True, indices=src)
        out[:, start : start + src.size] = d[:, uniq].T
    return out[inverse]


SNAP_TIE_M = 1e-6  # vertices within this distance of the nearest one count as the same point (floating point)
SNAP_K = 16  # coincident vertex entries looked up per cell (a junction vertex belongs to several edges)


@dataclass(frozen=True)
class RoadVertices:
    """Every vertex of the routing-graph edges: position, the edge's start node
    (graph index) and the minutes from that node along the edge to the vertex."""

    xy: np.ndarray
    start: np.ndarray
    offset_min: np.ndarray


def road_vertices(node_xy: np.ndarray, edge_start: np.ndarray, edge_minutes: np.ndarray, geoms) -> RoadVertices:
    """Vertices of the edge geometries (plus the graph nodes themselves, offset 0)."""
    import shapely

    coords, eidx = shapely.get_coordinates(np.asarray(geoms), return_index=True)
    seg = np.zeros(len(coords))
    same = np.zeros(len(coords), dtype=bool)
    same[1:] = eidx[1:] == eidx[:-1]
    seg[1:] = np.where(same[1:], np.hypot(*(coords[1:] - coords[:-1]).T), 0.0)
    cum = np.cumsum(seg)
    first = np.flatnonzero(~same)  # first vertex of each edge
    cum -= np.repeat(cum[first], np.diff(np.append(first, len(coords))))
    total = np.bincount(eidx, weights=seg, minlength=len(edge_start))
    frac = np.where(total[eidx] > 0, cum / np.where(total[eidx] > 0, total[eidx], 1.0), 0.0)
    n = len(node_xy)
    return RoadVertices(
        xy=np.vstack([node_xy, coords]),
        start=np.concatenate([np.arange(n), np.asarray(edge_start)[eidx]]).astype(np.int64),
        offset_min=np.concatenate([np.zeros(n), frac * np.asarray(edge_minutes, dtype=float)[eidx]]),
    )


@dataclass(frozen=True)
class Snap:
    """Cells snapped to their nearest road vertex: one row per (cell, entry)."""

    cell: np.ndarray  # entry -> cell index
    start: np.ndarray  # entry -> graph node index
    offset_min: np.ndarray  # entry -> minutes from that node to the vertex
    dist_m: np.ndarray  # per cell: distance to the nearest vertex (off-road leg)
    vertex_xy: np.ndarray  # per cell: the nearest vertex


def snap_cells(cell_xy: np.ndarray, rv: RoadVertices, k: int = SNAP_K) -> Snap:
    from scipy.spatial import cKDTree

    k = min(k, len(rv.xy))
    d, idx = cKDTree(rv.xy).query(np.asarray(cell_xy, dtype=float), k=k)
    d, idx = d.reshape(len(cell_xy), k), idx.reshape(len(cell_xy), k)
    nearest = rv.xy[idx[:, 0]]
    # entries = all vertices at the nearest vertex's position
    tie = np.hypot(*(rv.xy[idx] - nearest[:, None, :]).transpose(2, 0, 1)) <= SNAP_TIE_M
    cell, col = np.nonzero(tie)
    e = idx[cell, col]
    return Snap(cell, rv.start[e], rv.offset_min[e], d[:, 0], nearest)


def engine_minutes(graph_minutes, cand_nodes: np.ndarray, snap: Snap, offroad_speed_kmh: float,
                   setup_min: float) -> np.ndarray:
    """(n_cells, n_engine) minutes = setup + network time to the cell's road vertex + off-road time."""
    n_cells = len(snap.dist_m)
    d = network_minutes(graph_minutes, cand_nodes, snap.start) + snap.offset_min[:, None]
    t = np.full((n_cells, len(cand_nodes)), np.inf)
    np.minimum.at(t, snap.cell, d)
    t += offroad_minutes(snap.dist_m, offroad_speed_kmh)[:, None] + setup_min
    if not np.all(np.isfinite(t)):
        raise ValueError(f"{int((~np.isfinite(t)).sum())} engine times are infinite (node outside the graph component?)")
    return t


def best_entry(graph_minutes, cand_node: int, snap: Snap, cell: int) -> tuple[int, float]:
    """(graph node, offset minutes) of the fastest entry from ``cand_node`` to ``cell``'s vertex."""
    rows = np.flatnonzero(snap.cell == cell)
    d = network_minutes(graph_minutes, np.array([cand_node]), snap.start[rows])[:, 0] + snap.offset_min[rows]
    r = rows[int(np.argmin(d))]
    return int(snap.start[r]), float(snap.offset_min[r])


def route(graph_minutes, graph_length, source: int, target: int) -> dict:
    """Shortest-time path from ``source`` to ``target``: node indices, minutes, metres."""
    from scipy.sparse.csgraph import dijkstra

    dist, pred = dijkstra(graph_minutes, directed=True, indices=source, return_predecessors=True)
    if not np.isfinite(dist[target]):
        raise ValueError(f"node {target} is not reachable from {source}")
    path = [target]
    while path[-1] != source:
        path.append(int(pred[path[-1]]))
    path.reverse()
    edges = list(zip(path[:-1], path[1:]))  # empty when source == target
    minutes = sum(float(graph_minutes[u, v]) for u, v in edges)
    metres = sum(float(graph_length[u, v]) for u, v in edges)
    return {"nodes": path, "minutes": minutes, "length_m": metres, "dijkstra_minutes": float(dist[target])}
