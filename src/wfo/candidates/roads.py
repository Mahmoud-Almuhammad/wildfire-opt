"""OSM road network for fire-engine travel times (roadmap Phase 3).

Download (osmnx, Overpass): every way whose ``highway`` value is a key of
``engine.highway_classes`` (tracks included; paths and footways are not
drivable and are not requested) inside the province buffered by
``roads.buffer_m``. Overpass responses are cached in ``paths.raw.roads`` by
osmnx, so a failed download resumes where it stopped. The graph is simplified
keeping nodes where ``roads.simplify_differ`` tags change (one road class per
edge), projected to the region CRS and stored in ``paths.outputs.roads_graph``
(GeoPackage layers ``nodes`` and ``edges``) with a ``.source.json`` record.

Pure functions: :func:`road_class` (tag -> class), :func:`classify_edges`,
:func:`class_km`, :func:`edge_minutes` and :func:`routing_graph` (the largest
strongly connected component as a scipy CSR matrix of minutes).
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from wfo.config import ROAD_CLASSES, EngineConfig, ProjectConfig
from wfo.data.download import DownloadDisabledError, file_record, write_record
from wfo.units import M_PER_KM, travel_minutes

log = logging.getLogger(__name__)

NODES_LAYER = "nodes"
EDGES_LAYER = "edges"
GEOGRAPHIC_CRS = "EPSG:4326"
LIST_SEP = ";"  # list-valued tags of merged ways are stored as "a;b" in the GeoPackage
TAG_COLUMNS = ("highway", "surface", "tracktype")
EDGE_COLUMNS = ["u", "v", "key", "osmid", "highway", "surface", "tracktype", "oneway", "name", "length", "geometry"]
CLASS_SOURCES = ("surface", "tracktype", "highway")
# Zero-length edges would read as "no edge" in some scipy.sparse code paths;
# this floor (minutes) keeps them as edges. A numerical tolerance, not a parameter.
MIN_EDGE_MINUTES = 1e-9


# --------------------------------------------------------------------------
# Tag -> class
# --------------------------------------------------------------------------


def tag_values(value) -> list[str]:
    """Tag value(s) as a list: None/NaN/'' -> [], 'a;b' -> ['a', 'b'], lists kept."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if v is not None and str(v) != ""]
    if isinstance(value, float) and math.isnan(value):
        return []
    s = str(value)
    if s.startswith("[") and s.endswith("]"):  # osmnx list repr, e.g. "['track', 'service']"
        s = s[1:-1].replace("'", "").replace(",", LIST_SEP)
    return [v.strip() for v in s.split(LIST_SEP) if v.strip()]


def slowest(classes: list[str]) -> str:
    return max(classes, key=ROAD_CLASSES.index)


def road_class(highway, surface, tracktype, cfg: EngineConfig) -> tuple[str | None, str | None]:
    """(class, source tag) of one edge, or (None, None) if it is not drivable.

    Precedence: a mapped ``surface`` value, then a mapped ``tracktype``, then
    the ``highway`` class. A merged edge with several values gets the slowest
    class among the values of the deciding tag.
    """
    hw = [h for h in tag_values(highway) if h in cfg.highway_classes]
    if not hw:  # excluded (path, footway, ...) or unmapped
        return None, None
    for source, mapping, value in (("surface", cfg.surface_classes, surface),
                                   ("tracktype", cfg.tracktype_classes, tracktype)):
        found = [mapping[v] for v in tag_values(value) if v in mapping]
        if found:
            return slowest(found), source
    return slowest([cfg.highway_classes[h] for h in hw]), "highway"


def classify_edges(edges: pd.DataFrame, cfg: EngineConfig) -> pd.DataFrame:
    """Add ``road_class``, ``class_source`` and ``speed_kmh``; drop non-drivable edges."""
    out = [road_class(h, s, t, cfg) for h, s, t in zip(edges["highway"], edges["surface"], edges["tracktype"])]
    cls = [c for c, _ in out]
    src = [s for _, s in out]
    res = edges.assign(road_class=cls, class_source=src)
    n_drop = int(res["road_class"].isna().sum())
    if n_drop:
        log.info("dropped %d non-drivable edges (highway not in engine.highway_classes)", n_drop)
    res = res[res["road_class"].notna()].copy()
    res["speed_kmh"] = res["road_class"].map(cfg.speed).astype(float)
    return res


def edge_minutes(length_m, speed_kmh) -> np.ndarray:
    return np.maximum(travel_minutes(np.asarray(length_m, dtype=float), np.asarray(speed_kmh, dtype=float)),
                      MIN_EDGE_MINUTES)


def class_km(edges: pd.DataFrame) -> pd.DataFrame:
    """Road km per class and per deciding tag. Two-way roads appear as two directed
    edges in the graph; they are counted once here (unique u-v pairs ignoring direction)."""
    e = _undirected(edges)
    km = e.groupby(["road_class", "class_source"])["length"].sum().div(M_PER_KM).unstack(fill_value=0.0)
    km["total"] = km.sum(axis=1)
    km.loc["total"] = km.sum(axis=0)
    return km.reindex(columns=[*[c for c in CLASS_SOURCES if c in km.columns], "total"])


def tag_mapping(edges: pd.DataFrame) -> pd.DataFrame:
    """Edges and km per (highway, surface, tracktype) -> class, for the mapping log."""
    e = _undirected(edges)
    keys = ["highway", "surface", "tracktype", "road_class", "class_source"]
    t = e.assign(**{k: e[k].fillna("") for k in keys}).groupby(keys).agg(
        n_edges=("length", "size"), km=("length", "sum"))
    t["km"] /= M_PER_KM
    return t.sort_values("km", ascending=False).reset_index()


def _undirected(edges: pd.DataFrame) -> pd.DataFrame:
    a, b = np.minimum(edges["u"], edges["v"]), np.maximum(edges["u"], edges["v"])
    return edges.assign(_a=a, _b=b).drop_duplicates(["_a", "_b", "length"]).drop(columns=["_a", "_b"])


# --------------------------------------------------------------------------
# Routing graph
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RoutingGraph:
    """Largest strongly connected component; node index i <-> ``node_id[i]``."""

    node_id: np.ndarray  # OSM node ids
    xy: np.ndarray  # (n, 2) projected coordinates
    minutes: object  # scipy.sparse.csr_matrix (n x n), directed, edge travel minutes
    length_m: object  # csr_matrix with the same pattern: length of the edge chosen for minutes
    n_nodes_total: int
    n_edges_total: int

    @property
    def n(self) -> int:
        return self.node_id.size


def routing_graph(nodes: pd.DataFrame, edges: pd.DataFrame) -> RoutingGraph:
    """Directed CSR graph of edge minutes (``edges['minutes']``) restricted to the
    largest strongly connected component. Parallel edges keep the fastest one."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components

    node_id = nodes["node"].to_numpy(np.int64)
    index = pd.Series(np.arange(node_id.size), index=node_id)
    u = index.reindex(edges["u"].to_numpy()).to_numpy()
    v = index.reindex(edges["v"].to_numpy()).to_numpy()
    if np.isnan(u.astype(float)).any() or np.isnan(v.astype(float)).any():
        raise ValueError("edges refer to nodes that are not in the nodes table")
    t = edges["minutes"].to_numpy(float)
    length = edges["length"].to_numpy(float)
    keep = u != v
    u, v, t, length = u[keep].astype(np.int64), v[keep].astype(np.int64), t[keep], length[keep]
    order = np.lexsort((t, v, u))  # fastest parallel edge first
    u, v, t, length = u[order], v[order], t[order], length[order]
    first = np.ones(u.size, dtype=bool)
    first[1:] = (u[1:] != u[:-1]) | (v[1:] != v[:-1])
    u, v, t, length = u[first], v[first], t[first], length[first]

    n = node_id.size
    _, labels = connected_components(csr_matrix((t, (u, v)), shape=(n, n)), directed=True, connection="strong")
    big = np.argmax(np.bincount(labels))
    in_big = labels == big
    new = np.full(n, -1, dtype=np.int64)
    new[in_big] = np.arange(int(in_big.sum()))
    ok = in_big[u] & in_big[v]
    m = int(in_big.sum())
    shape = (m, m)
    minutes = csr_matrix((t[ok], (new[u[ok]], new[v[ok]])), shape=shape)
    lengths = csr_matrix((length[ok], (new[u[ok]], new[v[ok]])), shape=shape)
    xy = nodes[["x", "y"]].to_numpy(float)[in_big]
    log.info("routing graph: %d of %d nodes and %d of %d directed edges in the largest strongly connected component",
             m, n, int(ok.sum()), u.size)
    return RoutingGraph(node_id[in_big], xy, minutes, lengths, n, int(u.size))


def graph_edges(graph: RoutingGraph, edges: pd.DataFrame) -> pd.DataFrame:
    """Edges with both ends in the routing graph, with their start/end graph indices."""
    index = pd.Series(np.arange(graph.n), index=graph.node_id)
    start = index.reindex(edges["u"].to_numpy()).to_numpy()
    end = index.reindex(edges["v"].to_numpy()).to_numpy()
    ok = ~np.isnan(start) & ~np.isnan(end)
    return edges[ok].assign(start=start[ok].astype(np.int64), end=end[ok].astype(np.int64))


# --------------------------------------------------------------------------
# Download and cache
# --------------------------------------------------------------------------


def custom_filter(cfg: EngineConfig) -> str:
    hw = "|".join(sorted(cfg.highway_classes))
    return f'["highway"~"^({hw})$"]["area"!~"yes"]'


def query_polygon(province_m, cfg: ProjectConfig):
    """Province + roads.buffer_m, simplified, in EPSG:4326 (the polygon sent to Overpass)."""
    rc = cfg.resources.roads
    poly = province_m.buffer(rc.buffer_m).simplify(rc.query_simplify_m)
    return gpd.GeoSeries([poly], crs=cfg.region.crs).to_crs(GEOGRAPHIC_CRS).iloc[0]


def _flatten(df: pd.DataFrame) -> pd.DataFrame:
    """List-valued columns -> 'a;b' strings (GeoPackage has no list type)."""
    out = df.copy()
    for c in out.columns:
        if c == "geometry":
            continue
        if out[c].map(lambda v: isinstance(v, (list, tuple))).any():
            out[c] = out[c].map(lambda v: LIST_SEP.join(map(str, v)) if isinstance(v, (list, tuple)) else v)
    return out


def _configure_osmnx(cfg: ProjectConfig) -> None:
    import osmnx as ox

    rc = cfg.resources.roads
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(cfg.path(cfg.paths.raw.roads))
    ox.settings.overpass_url = rc.overpass_url
    ox.settings.requests_timeout = rc.requests_timeout_s
    ox.settings.http_user_agent = cfg.region.boundary.http_user_agent
    ox.settings.log_console = False
    tags = list(ox.settings.useful_tags_way)
    for t in TAG_COLUMNS:
        if t not in tags:
            tags.append(t)
    ox.settings.useful_tags_way = tags


def download_graph(cfg: ProjectConfig, province_m) -> dict:
    """Download, simplify, project and store the road graph. Returns the record."""
    import osmnx as ox

    rc = cfg.resources.roads
    _configure_osmnx(cfg)
    poly = query_polygon(province_m, cfg)
    filt = custom_filter(cfg.resources.engine)
    log.info("downloading OSM roads via %s (filter %s); responses cached in %s",
             rc.overpass_url, filt, ox.settings.cache_folder)
    for attempt in range(1, rc.max_retries + 1):
        try:
            G = ox.graph_from_polygon(poly, custom_filter=filt, simplify=False, retain_all=True)
            break
        except Exception as exc:  # network / Overpass errors; cached sub-queries are reused on retry
            if attempt == rc.max_retries:
                raise RuntimeError(f"OSM road download failed after {attempt} attempts: {exc}") from exc
            wait = rc.retry_backoff_s * 2 ** (attempt - 1)
            log.warning("road download failed (%s: %s); retry %d/%d in %.0f s",
                        type(exc).__name__, str(exc)[:200], attempt, rc.max_retries, wait)
            time.sleep(wait)
    n_raw_nodes, n_raw_edges = G.number_of_nodes(), G.number_of_edges()
    G = ox.simplify_graph(G, edge_attrs_differ=list(rc.simplify_differ))
    G = ox.project_graph(G, to_crs=cfg.region.crs)
    nodes, edges = ox.graph_to_gdfs(G)
    nodes = nodes.reset_index().rename(columns={"osmid": "node"})[["node", "x", "y", "geometry"]]
    edges = edges.reset_index()
    for c in EDGE_COLUMNS:
        if c not in edges.columns:
            edges[c] = None
    edges = _flatten(edges[EDGE_COLUMNS])

    dest = cfg.path(cfg.paths.outputs.roads_graph)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part.gpkg")
    if tmp.exists():
        tmp.unlink()
    nodes.to_file(tmp, layer=NODES_LAYER, driver="GPKG")
    edges.to_file(tmp, layer=EDGES_LAYER, driver="GPKG")
    tmp.replace(dest)
    record = {
        "source": "OpenStreetMap contributors, via the Overpass API (osmnx.graph_from_polygon)",
        "licence": "ODbL 1.0",
        "overpass_url": rc.overpass_url,
        "custom_filter": filt,
        "query_polygon": f"province (OSM relation {cfg.region.boundary.osm_relation_id}) buffered by "
                         f"{rc.buffer_m:g} m, simplified {rc.query_simplify_m:g} m",
        "query_polygon_bounds_lonlat": list(poly.bounds),
        "osmnx_version": ox.__version__,
        "osmnx_cache_folder": cfg.paths.raw.roads,  # relative to the project root
        "n_cached_responses": len(list(Path(ox.settings.cache_folder).glob("*.json"))),
        "raw_nodes": n_raw_nodes,
        "raw_edges": n_raw_edges,
        "simplify_edge_attrs_differ": list(rc.simplify_differ),
        "nodes": int(len(nodes)),
        "edges": int(len(edges)),
        "crs": cfg.region.crs,
        "file": dest.name,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    write_record(dest, record)
    log.info("road graph: %d raw nodes / %d raw edges -> %d nodes / %d edges after simplification",
             n_raw_nodes, n_raw_edges, len(nodes), len(edges))
    return record


def load_graph(cfg: ProjectConfig, province_m, *, refresh: bool = False, offline: bool = False):
    """(nodes, edges, record) from the cached GeoPackage; downloads it if missing."""
    dest = cfg.path(cfg.paths.outputs.roads_graph)
    if refresh or not dest.is_file():
        if offline:
            raise DownloadDisabledError(f"{dest} is missing and downloads are disabled (--no-download)")
        download_graph(cfg, province_m)
    nodes = gpd.read_file(dest, layer=NODES_LAYER)
    edges = gpd.read_file(dest, layer=EDGES_LAYER)
    return nodes, edges, file_record(dest)


def main(argv: list[str] | None = None) -> int:
    """python -m wfo.candidates.roads --config-dir configs: download (or refresh) the road graph only."""
    import argparse
    import sys

    from wfo.config import default_config_dir, load_all
    from wfo.data import boundary

    sys.stdout.reconfigure(errors="backslashreplace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="python -m wfo.candidates.roads", description=main.__doc__)
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args(argv)
    cfg = load_all(args.config_dir)
    province_ll, _, _ = boundary.load_admin(cfg.region.boundary, cfg.path(cfg.paths.raw.osm))
    province_m = province_ll.to_crs(cfg.region.crs).geometry.union_all()
    nodes, edges, record = load_graph(cfg, province_m, refresh=args.refresh)
    print(f"{len(nodes)} nodes, {len(edges)} edges; raw {record.get('raw_nodes')} / {record.get('raw_edges')}")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
