"""Province and district polygons from OpenStreetMap.

* Province: geocoded with Nominatim (osmnx); it must resolve to the OSM
  relation named in configs/region.yaml. Note that Turkish coastal province
  relations include territorial sea; the grid removes sea with CORINE.
* Districts: the province relation's ``subarea`` members, read from the OSM
  API (one small request), and their polygons fetched from Nominatim by OSM ID.
  Overpass is deliberately not used: it was repeatedly at capacity.

The result is cached in ``<raw.osm>/admin_osm.gpkg`` (layers ``province`` and
``districts``, EPSG:4326) with a JSON download record, so rebuilding needs no
network.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import requests

from wfo.config import BoundaryConfig
from wfo.data.download import DownloadDisabledError, sidecar_path

log = logging.getLogger(__name__)

CACHE_FILE = "admin_osm.gpkg"
PROVINCE_LAYER = "province"
DISTRICTS_LAYER = "districts"
GEOGRAPHIC_CRS = "EPSG:4326"
_HTTP_TIMEOUT_S = 60


class BoundaryError(RuntimeError):
    pass


def _retry(fn, cfg: BoundaryConfig, what: str):
    for attempt in range(1, cfg.max_retries + 1):
        try:
            return fn()
        except Exception as exc:  # network errors from requests/osmnx
            if attempt == cfg.max_retries:
                raise BoundaryError(f"{what} failed after {attempt} attempts: {exc}") from exc
            wait = cfg.retry_backoff_s * 2 ** (attempt - 1)
            log.warning("%s failed (%s); retry %d/%d in %.0f s", what, type(exc).__name__, attempt, cfg.max_retries, wait)
            time.sleep(wait)


def district_ids(relation_json: dict, role: str) -> list[int]:
    """IDs of relation members with the given role (e.g. 'subarea')."""
    element = relation_json["elements"][0]
    return [int(m["ref"]) for m in element["members"] if m["type"] == "relation" and m["role"] == role]


def _download(cfg: BoundaryConfig) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, dict]:
    import osmnx as ox

    ox.settings.use_cache = False
    ox.settings.log_console = False

    province = _retry(lambda: ox.geocode_to_gdf(cfg.osm_query), cfg, "Nominatim geocode")
    osm_type, osm_id = province["osm_type"].iloc[0], int(province["osm_id"].iloc[0])
    if osm_type != "relation" or osm_id != cfg.osm_relation_id:
        raise BoundaryError(
            f"'{cfg.osm_query}' resolved to {osm_type} {osm_id}, expected relation {cfg.osm_relation_id} "
            "(boundary.osm_relation_id in region.yaml)"
        )
    province = province[["osm_type", "osm_id", "name", "display_name", "geometry"]].to_crs(GEOGRAPHIC_CRS)

    url = cfg.osm_api_relation_url.format(id=cfg.osm_relation_id)

    def get_relation() -> dict:
        r = requests.get(url, timeout=_HTTP_TIMEOUT_S, headers={"User-Agent": cfg.http_user_agent})
        r.raise_for_status()
        return r.json()

    relation = _retry(get_relation, cfg, "OSM API relation request")
    ids = district_ids(relation, cfg.district_role)
    if len(ids) != cfg.expected_districts:
        raise BoundaryError(
            f"relation {cfg.osm_relation_id} has {len(ids)} '{cfg.district_role}' members, "
            f"expected {cfg.expected_districts} (boundary.expected_districts)"
        )
    districts = _retry(
        lambda: ox.geocode_to_gdf([f"R{i}" for i in ids], by_osmid=True), cfg, "Nominatim lookup of districts"
    )
    districts = districts[["osm_type", "osm_id", "name", "display_name", "geometry"]]
    districts = districts.sort_values("name").reset_index(drop=True).to_crs(GEOGRAPHIC_CRS)

    record = {
        "source": "OpenStreetMap: Nominatim (province geocode, district polygons by OSM ID) + OSM API (subarea members)",
        "osm_query": cfg.osm_query,
        "province_osm_relation_id": osm_id,
        "province_display_name": province["display_name"].iloc[0],
        "osm_api_url": url,
        "district_role": cfg.district_role,
        "district_osm_relation_ids": [int(i) for i in districts["osm_id"]],
        "district_names": list(districts["name"]),
        "osmnx_version": ox.__version__,
        "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "licence": "ODbL 1.0, (c) OpenStreetMap contributors",
    }
    return province, districts, record


def load_admin(
    cfg: BoundaryConfig, raw_dir: Path, *, refresh: bool = False, offline: bool = False
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, dict]:
    """Province and district polygons (EPSG:4326) plus their download record."""
    cache = Path(raw_dir) / CACHE_FILE
    if cache.is_file() and not refresh:
        province = gpd.read_file(cache, layer=PROVINCE_LAYER)
        districts = gpd.read_file(cache, layer=DISTRICTS_LAYER)
        record = json.loads(sidecar_path(cache).read_text(encoding="utf-8"))
    else:
        if offline:
            raise DownloadDisabledError(f"{cache} is missing and downloads are disabled (--no-download)")
        province, districts, record = _download(cfg)
        cache.parent.mkdir(parents=True, exist_ok=True)
        if cache.exists():
            cache.unlink()
        province.to_file(cache, layer=PROVINCE_LAYER, driver="GPKG")
        districts.to_file(cache, layer=DISTRICTS_LAYER, driver="GPKG")
        sidecar_path(cache).write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")

    if len(districts) != cfg.expected_districts:
        raise BoundaryError(
            f"{cache}: {len(districts)} districts, expected {cfg.expected_districts} (boundary.expected_districts)"
        )
    if int(province["osm_id"].iloc[0]) != cfg.osm_relation_id:
        raise BoundaryError(f"{cache}: cached province is not relation {cfg.osm_relation_id}; rerun with --refresh")
    return province, districts, record
