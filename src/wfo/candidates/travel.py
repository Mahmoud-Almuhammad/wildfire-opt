"""Travel-time matrices (roadmap Phase 3).

* Helicopter: T_h[i, j] = setup + Euclidean distance(j, i) / speed.
* Engine: T_a[i, j] = setup + shortest directed network time from candidate
  node j to the road node nearest to cell i + off-road time from that node to
  the cell centroid at the off-road speed.
"""

from __future__ import annotations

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


def engine_minutes(
    graph_minutes, cand_nodes: np.ndarray, cell_nodes: np.ndarray, cell_offroad_min: np.ndarray, setup_min: float
) -> np.ndarray:
    """(n_cells, n_engine) minutes = setup + network time + off-road time."""
    t = network_minutes(graph_minutes, cand_nodes, cell_nodes)
    t += np.asarray(cell_offroad_min, dtype=float)[:, None] + setup_min
    if not np.all(np.isfinite(t)):
        raise ValueError(f"{int((~np.isfinite(t)).sum())} engine times are infinite (node outside the graph component?)")
    return t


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
    a, b = np.array(path[:-1]), np.array(path[1:])
    minutes = np.asarray(graph_minutes[a, b]).ravel()
    metres = np.asarray(graph_length[a, b]).ravel()
    return {"nodes": path, "minutes": float(minutes.sum()), "length_m": float(metres.sum()),
            "dijkstra_minutes": float(dist[target])}
