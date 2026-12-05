"""Existing helibases and lookout towers (forced into the candidate sets).

Sources
* OSM (one Overpass request, cached with its query in ``paths.raw.facilities``):
  ``aeroway=helipad|heliport`` and fire-lookout towers in the province's
  bounding box (then clipped to the province polygon). Helipads count as
  forestry sites when a name/operator tag matches ``existing.helipad_regex``.
  Towers count when ``emergency=fire_lookout``, or ``man_made=tower`` with
  ``tower:type`` observation/fire and a name matching ``existing.tower_name_regex``.
* OurAirports open data (public domain, ``airports.csv``): heliports in the
  province whose name matches ``existing.ourairports_name_regex``.

Points closer than ``existing.site_merge_radius_m`` (single linkage) form one
site placed at the members' mean position.
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

from wfo.config import ProjectConfig
from wfo.data.download import DownloadDisabledError, fetch, file_record, sha256_of, write_record
from wfo.data.events import link_components

log = logging.getLogger(__name__)

NAME_TAGS = ("name", "name:tr", "name:en", "official_name", "operator", "description")
SITE_COLUMNS = ["name", "source", "source_ids", "n_members", "x", "y"]

# A bounding box instead of area(...): area lookups timed out on the Overpass mirror.
OVERPASS_QUERY = """[out:json][timeout:{timeout}][bbox:{bbox}];
(
  nwr["aeroway"~"^(helipad|heliport)$"];
  nwr["emergency"="fire_lookout"];
  nwr["man_made"="tower"]["tower:type"~"^(observation|fire)"];
);
out center tags;"""
BBOX_DECIMALS = 4  # ~10 m; rounding only keeps the cached query text stable


def overpass_query(cfg: ProjectConfig, bounds_lonlat: tuple[float, float, float, float]) -> str:
    """Query for the box (west, south, east, north) in degrees, rounded outwards."""
    import math

    f = 10**BBOX_DECIMALS
    w, s, e, n = bounds_lonlat
    bbox = ",".join(f"{v:.{BBOX_DECIMALS}f}" for v in
                    (math.floor(s * f) / f, math.floor(w * f) / f, math.ceil(n * f) / f, math.ceil(e * f) / f))
    return OVERPASS_QUERY.format(timeout=cfg.resources.existing.overpass_timeout_s, bbox=bbox)


def fetch_osm(cfg: ProjectConfig, bounds_lonlat, *, refresh: bool = False,
              offline: bool = False) -> tuple[list[dict], dict]:
    """Overpass elements (cached raw JSON) and the download record."""
    dest = cfg.path(cfg.paths.raw.facilities)
    ex, rc = cfg.resources.existing, cfg.resources.roads
    query = overpass_query(cfg, bounds_lonlat)
    if refresh or not dest.is_file():
        if offline:
            raise DownloadDisabledError(f"{dest} is missing and downloads are disabled (--no-download)")
        headers = {"User-Agent": cfg.region.boundary.http_user_agent}
        for attempt in range(1, rc.max_retries + 1):
            try:
                r = requests.post(ex.overpass_url, data={"data": query}, headers=headers,
                                  timeout=ex.overpass_timeout_s + 60)
                r.raise_for_status()
                payload = r.json()
                break
            except (requests.RequestException, ValueError) as exc:
                if attempt == rc.max_retries:
                    raise RuntimeError(f"Overpass facilities query failed after {attempt} attempts: {exc}") from exc
                wait = rc.retry_backoff_s * 2 ** (attempt - 1)
                log.warning("Overpass facilities query failed (%s); retry %d/%d in %.0f s", exc, attempt,
                            rc.max_retries, wait)
                time.sleep(wait)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        write_record(dest, {
            "source": "OpenStreetMap contributors, via the Overpass API",
            "licence": "ODbL 1.0",
            "url": ex.overpass_url,
            "query": query,
            "osm_base": payload.get("osm3s", {}).get("timestamp_osm_base"),
            "n_elements": len(payload.get("elements", [])),
            "file": dest.name,
            "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "bytes": dest.stat().st_size,
            "sha256": sha256_of(dest),
        })
    payload = json.loads(dest.read_text(encoding="utf-8"))
    return payload.get("elements", []), file_record(dest)


def elements_table(elements: list[dict]) -> pd.DataFrame:
    """One row per OSM element: type, id, lon, lat (node position or way/relation centre), tags."""
    rows = []
    for e in elements:
        if e["type"] == "node":
            lon, lat = e.get("lon"), e.get("lat")
        else:
            c = e.get("center") or {}
            lon, lat = c.get("lon"), c.get("lat")
        if lon is None or lat is None:
            continue
        rows.append({"osm_type": e["type"], "osm_id": int(e["id"]), "lon": float(lon), "lat": float(lat),
                     "tags": e.get("tags", {})})
    return pd.DataFrame(rows, columns=["osm_type", "osm_id", "lon", "lat", "tags"])


def _text(tags: dict) -> str:
    return " | ".join(str(tags[k]) for k in NAME_TAGS if k in tags)


def _name(tags: dict) -> str:
    for k in ("name", "name:tr", "name:en", "official_name", "operator"):
        if tags.get(k):
            return str(tags[k])
    return ""


def forestry_helipads(table: pd.DataFrame, regex: str) -> pd.DataFrame:
    pat = re.compile(regex)
    keep = [t.get("aeroway") in ("helipad", "heliport") and bool(pat.search(_text(t))) for t in table["tags"]]
    return table[np.array(keep, dtype=bool)]


def fire_towers(table: pd.DataFrame, regex: str) -> pd.DataFrame:
    pat = re.compile(regex)

    def is_fire(t: dict) -> bool:
        if t.get("emergency") == "fire_lookout":
            return True
        tower_type = str(t.get("tower:type", ""))
        return (t.get("man_made") == "tower" and (tower_type.startswith("observation") or tower_type.startswith("fire"))
                and bool(pat.search(_text(t))))

    return table[np.array([is_fire(t) for t in table["tags"]], dtype=bool)]


def ourairports(cfg: ProjectConfig, *, refresh: bool = False, offline: bool = False) -> tuple[pd.DataFrame, dict]:
    """All OurAirports rows (cached CSV) and the download record."""
    dest = cfg.path(cfg.paths.raw.ourairports)
    record = fetch(cfg.resources.existing.ourairports_url, dest, cfg.paths.download, refresh=refresh, offline=offline)
    return pd.read_csv(dest, keep_default_na=False, na_values=[""], low_memory=False), record


def forestry_heliports(airports: pd.DataFrame, types: tuple[str, ...], regex: str) -> pd.DataFrame:
    pat = re.compile(regex)
    keep = airports["type"].isin(types) & airports["name"].fillna("").map(lambda s: bool(pat.search(s)))
    return airports[keep]


def merge_sites(points: pd.DataFrame, radius_m: float) -> pd.DataFrame:
    """Group points (columns x, y, name, source, source_id) closer than radius_m
    (single linkage) into sites at the members' mean position."""
    if points.empty:
        return pd.DataFrame(columns=SITE_COLUMNS)
    x, y = points["x"].to_numpy(float), points["y"].to_numpy(float)
    labels = link_components(x, y, np.zeros(x.size, dtype=np.int64), radius_m, 0)
    rows = []
    for lab in np.unique(labels):
        m = points[labels == lab]
        names = [n for n in dict.fromkeys(m["name"]) if n]
        rows.append({
            "name": "; ".join(names),
            "source": "; ".join(dict.fromkeys(m["source"])),
            "source_ids": "; ".join(map(str, m["source_id"])),
            "n_members": int(len(m)),
            "x": float(m["x"].mean()),
            "y": float(m["y"].mean()),
        })
    return pd.DataFrame(rows, columns=SITE_COLUMNS)


def _project(lon, lat, crs: str) -> tuple[np.ndarray, np.ndarray]:
    from pyproj import Transformer

    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    return tr.transform(np.asarray(lon, dtype=float), np.asarray(lat, dtype=float))


def existing_sites(cfg: ProjectConfig, province_m, *, refresh: bool = False, offline: bool = False):
    """(heli_sites, tower_sites, info). Sites are inside the province polygon."""
    import shapely

    import geopandas as gpd

    ex, crs = cfg.resources.existing, cfg.region.crs
    bounds_ll = tuple(gpd.GeoSeries([province_m], crs=crs).to_crs("EPSG:4326").total_bounds)
    elements, osm_record = fetch_osm(cfg, bounds_ll, refresh=refresh, offline=offline)
    table = elements_table(elements)
    airports, oa_record = ourairports(cfg, refresh=refresh, offline=offline)

    pads = forestry_helipads(table, ex.helipad_regex)
    heli_pts = pd.DataFrame({
        "lon": pads["lon"], "lat": pads["lat"], "name": [_name(t) for t in pads["tags"]],
        "source": "OSM", "source_id": [f"{t}/{i}" for t, i in zip(pads["osm_type"], pads["osm_id"])],
    })
    oa = forestry_heliports(airports, ex.ourairports_types, ex.ourairports_name_regex)
    oa_pts = pd.DataFrame({"lon": oa["longitude_deg"].astype(float), "lat": oa["latitude_deg"].astype(float),
                           "name": oa["name"], "source": "OurAirports", "source_id": oa["ident"]})
    heli_pts = pd.concat([heli_pts, oa_pts], ignore_index=True)
    towers = fire_towers(table, ex.tower_name_regex)
    tower_pts = pd.DataFrame({
        "lon": towers["lon"], "lat": towers["lat"], "name": [_name(t) for t in towers["tags"]],
        "source": "OSM", "source_id": [f"{t}/{i}" for t, i in zip(towers["osm_type"], towers["osm_id"])],
    })

    counts = {}
    out = []
    for kind, pts in (("heli", heli_pts), ("tower", tower_pts)):
        if pts.empty:
            out.append(pd.DataFrame(columns=SITE_COLUMNS))
            counts[kind] = {"points": 0, "points_in_province": 0, "sites": 0, "by_source": {}}
            continue
        x, y = _project(pts["lon"], pts["lat"], crs)
        pts = pts.assign(x=x, y=y)
        inside = shapely.contains_xy(province_m, x, y)
        n_points = len(pts)
        by_source = pts[inside].groupby("source").size().to_dict()
        pts = pts[inside].reset_index(drop=True)
        sites = merge_sites(pts, ex.site_merge_radius_m)
        counts[kind] = {"points": int(n_points), "points_in_province": int(len(pts)),
                        "by_source": {k: int(v) for k, v in by_source.items()}, "sites": int(len(sites))}
        out.append(sites)
    heli_sites, tower_sites = out
    reported = {b: [n for n in heli_sites["name"] if b.casefold() in n.casefold()] for b in ex.reported_bases}
    info = {
        "osm": {k: v for k, v in osm_record.items()},
        "ourairports": oa_record,
        "osm_elements": int(len(table)),
        "osm_helipads_all": int(sum(t.get("aeroway") in ("helipad", "heliport") for t in table["tags"])),
        "counts": counts,
        "reported_bases_found": reported,
    }
    return heli_sites, tower_sites, info
