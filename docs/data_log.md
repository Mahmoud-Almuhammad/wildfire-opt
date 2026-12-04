# Data log

Every dataset used by the project is recorded here: where it came from, when
it was downloaded, which version, and which filters were applied. Raw files
live in `data/raw/` (git-ignored) and are never edited.

Entry template:

```
### <dataset name>
- Source / URL:
- Downloaded on (YYYY-MM-DD), by:
- Version / product / collection:
- Spatial and temporal extent:
- Files (under data/raw/):
- Manual steps (requests, logins, forms):
- Filters applied (and point/feature counts before -> after):
- Licence / attribution requirement:
- Processing script / command:
```

## Fire detections (NASA FIRMS)
- **Source / URL**: NASA FIRMS country yearly summary files, VIIRS S-NPP 375 m, no login:
  `https://firms.modaps.eosdis.nasa.gov/data/country/viirs-snpp/{year}/viirs-snpp_{year}_Turkey.csv` (2012–2025).
- **Downloaded on**: 2026-12-04, 19:04–19:06 UTC, by the build script (`wfo.data.firms.download_country_files`).
  Server Last-Modified: 2025-06-24 for 2012–2024, 2026-10-10 for 2025. Each file has a `.source.json` record (URL, date, bytes, sha256).
- **Version / product**: VIIRS S-NPP (`satellite = N` in every row). The `version` column is `2` in every year.
  These are the country summary files, not the FIRMS archive download (decision 2026-12-04: use them now,
  compare with the archive if it arrives).
- **Columns**: latitude, longitude, bright_ti4, scan, track, acq_date, acq_time, satellite, instrument,
  confidence, version, bright_ti5, frp, daynight, type. Both `type` and `version` are present.
- **Files**: `data/raw/firms/viirs-snpp_{2012..2025}_Turkey.csv` (2.1–5.2 MB each); 605,609 rows in total, no duplicates
  (dedup on latitude, longitude, acq_date, acq_time, satellite).
- **Rows per year by `type`** (all Türkiye; 0 = presumed vegetation fire, 2 = other static land source,
  3 = offshore) and low-confidence rows:

  | year | rows | type 0 | type 2 | type 3 | confidence l |
  |---|---|---|---|---|---|
  | 2012 | 35,462 | 24,843 | 10,201 | 418 | 3,704 |
  | 2013 | 52,089 | 39,946 | 11,743 | 400 | 5,098 |
  | 2014 | 33,276 | 22,156 | 10,751 | 369 | 2,879 |
  | 2015 | 66,801 | 56,427 | 10,023 | 351 | 7,003 |
  | 2016 | 57,581 | 47,146 | 10,017 | 418 | 5,915 |
  | 2017 | 43,688 | 31,755 | 11,487 | 446 | 4,194 |
  | 2018 | 37,316 | 26,013 | 10,928 | 375 | 3,601 |
  | 2019 | 39,859 | 28,918 | 10,561 | 380 | 3,338 |
  | 2020 | 44,396 | 32,433 | 11,676 | 287 | 3,880 |
  | 2021 | 42,993 | 29,484 | 13,131 | 378 | 2,975 |
  | 2022 | 26,567 | 15,549 | 10,683 | 335 | 1,598 |
  | 2023 | 39,155 | 28,526 | 10,440 | 189 | 2,958 |
  | 2024 | 47,005 | 35,658 | 11,071 | 276 | 3,847 |
  | 2025 | 39,421 | 26,722 | 12,436 | 263 | 2,600 |

  Type-2 counts stay at 10.0k–13.1k per year, which argues against a change in labelling between years.
  There is no type-2 detection inside Muğla's bounding box (lat 36.2–37.65, lon 27.1–29.8) in any year.
- **Filters** (in order; counts per step and year in `results/summary/firms_filter_counts.csv`):
  1. inside the OSM province polygon buffered by 3 × KDE bandwidth = 3 × 5000 m = 15 km (6 km before the
     2026-12-05 baseline change to h = 5 km);
  2. `type == 0`;
  3. `confidence != l`;
  4. ≥ 50 % of the CORINE pixels with data whose centre is within 190 m are wildland (classes 311–313, 321–324);
  5. year in 2012–2021 (train) or 2022–2025 (validation).

  | step | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | total |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
  | raw (Türkiye) | 35,462 | 52,089 | 33,276 | 66,801 | 57,581 | 43,688 | 37,316 | 39,859 | 44,396 | 42,993 | 26,567 | 39,155 | 47,005 | 39,421 | 605,609 |
  | in buffer (15 km) | 147 | 199 | 289 | 126 | 246 | 176 | 132 | 241 | 231 | 3,813 | 445 | 94 | 530 | 328 | 6,997 |
  | type 0 | 145 | 197 | 279 | 122 | 246 | 175 | 132 | 239 | 227 | 3,795 | 445 | 94 | 530 | 325 | 6,951 |
  | conf ≠ low | 130 | 189 | 265 | 114 | 223 | 163 | 122 | 222 | 216 | 3,541 | 408 | 88 | 490 | 301 | 6,472 |
  | wildland | 41 | 85 | 113 | 37 | 53 | 56 | 36 | 145 | 101 | 3,044 | 298 | 18 | 323 | 191 | 4,541 |

  With the earlier 6 km buffer (build of 2026-12-05 before the baseline change): 6,345 in buffer → 4,412 after
  the wildland mask (git history, commit 73fa2b6).

- **Persistent-detection check** (diagnostic, nothing removed; `results/summary/firms_persistence_check.csv`):
  detections after filters 1–3 binned on a 375 m grid, distinct years per bin. 28 bins were detected in ≥ 3 years
  (140 detections); only 7 of these detections pass the wildland mask (3 bins, ≤ 4 detections each). The most
  persistent bins (5 years: near Didim (Aydın province) and on the Kaş coast (Antalya), both in the buffer;
  4 years: Ortaca, Milas, Seydikemer) are all removed by the wildland mask.
- **Fire events** (`data/processed/firms_events.gpkg`, decision 2026-12-05): 4,541 filtered detections →
  414 events (319 train from 3,711 detections, 95 validation from 830). 2021 = 82.0 % of training detections,
  15.4 % of training events. Per-year table: `results/summary/firms_events_by_year.csv`; largest events:
  `results/summary/firms_largest_events.csv` (top: 2021-08-04 Menteşe 923 detections / 4 days; 2021-07-29
  Marmaris 704 / 6 days; 2021-07-29 Köyceğiz 597 / 15 days).
- **Licence**: NASA open data; cite "NASA FIRMS, VIIRS S-NPP 375 m active fire product (VNP14IMG)"; check the exact citation on the FIRMS citation page before publication.
- **Command**: `python -m wfo.grid.build --config-dir configs`.

## Fire detections, secondary (Kaggle Türkiye dataset)
- Optional cross-check against FIRMS (same date, within 375 m). **Skipped on 2026-12-05**: no files in
  `data/raw/kaggle/` (logged by the build and recorded in the manifest as `status: skipped`). Drop the CSVs
  there and rerun the build to get `results/summary/kaggle_vs_firms.csv`.

## Land cover (CORINE Land Cover)
- **Source**: Google Earth Engine asset `COPERNICUS/CORINE/V20/100m/2018`, band `landcover`
  (CLC class codes 111–523, int16), **version V20**. land.copernicus.eu (official
  `U2018_CLC2018_V2020_20u1.tif`) was unavailable on 2026-12-04 (decision 2026-12-05).
- **Downloaded on**: 2026-12-04 22:55 UTC (window for the 6 km buffer), downloaded again 2026-12-04 23:41 UTC
  (2026-12-05 02:41 local) for the larger window that the 15 km buffer needs, with
  `python -m wfo.data.corine_gee --config-dir configs`. The two files are pixel-identical on their overlap.
  Earth Engine Cloud project `wildfire-opt` (non-commercial, Community tier); authenticated with
  `earthengine authenticate` (credentials in the user profile, not in the repo).
- **Extent / grid**: native projection EPSG:3035, crsTransform [100, 0, 900000, 0, −100, 5500000], no resampling.
  Window = the grid lattice (province bounds + 3 × 5000 m, rounded out to whole 1 km cells) + 190 m, snapped
  outwards to native pixels: 2994 × 2381 px, origin (5811400, 1857300), one request (no tiling needed).
- **File**: `data/raw/corine/clc2018_mugla_3035.tif` (uint16, deflate, 573,909 bytes,
  sha256 8cd10bfbf698f0027bef83ff65c14156b50bf127387cd0e7747f06b62d5fa430), with `.source.json`
  (asset, version, URLs, date, checksum, pixel value counts).
- **Masked pixels**: written as 0 (`unmask(0)`), nodata = 0, decoded as no data = not land. In the first
  window 456,937 px were masked, all in the southern half (open sea beyond CORINE's coastal sea class), none
  inside the OSM district polygons; the larger window has 654,548 masked px. Only 1,524 px (0.1 %) inside the districts are sea (523).
- **Use in the build**: read through a WarpedVRT onto the 100 m pixel lattice of the grid (EPSG:32635, aligned to the
  1 km cells), nearest neighbour with a near-exact transformer (tolerance 1e-6 px, so pixels do not depend on
  the output extent); nodata share on that lattice 3.3 %.
- **To do**: compare with the official 20u1 GeoTIFF if land.copernicus.eu comes back (set `landcover.path` and
  `pixel_values: grid_code`, rerun, compare `grid.gpkg`).
- **Licence**: Copernicus Land Monitoring Service, free, full and open access; cite "© European Union,
  Copernicus Land Monitoring Service 2018, European Environment Agency (EEA)".

## Elevation (Copernicus DEM / SRTM)
- **Source**: Copernicus DEM GLO-30, public AWS bucket, no login:
  `https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif`.
- **Downloaded on**: 2026-12-04, 19:06 UTC, by the build script. Server Last-Modified 2022-05-09.
- **Files**: `data/raw/dem/Copernicus_DSM_COG_10_N{36,37}_00_E{027,028,029}_00_DEM.tif` (6 tiles, all exist;
  9–44 MB each), each with a `.source.json` record.
- **Processing**: `gdal.Warp` to EPSG:32635 at 30 m, bilinear, over the province bounds + 1 pixel; Horn slope in
  degrees; slope_mean and slope_max over the 30 m pixels whose centre lies in each 1 km cell. Warped grid
  5035 × 7969 px, no NaN.
- **Licence**: Copernicus DEM, © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under
  COPERNICUS by the European Union and ESA; free licence.

## Road network (OpenStreetMap via osmnx)

## Administrative boundaries (OSM / GADM)
- **Source**: OpenStreetMap. Province: Nominatim geocode of "Muğla, Türkiye" (osmnx), checked to be **relation
  223136**. Districts: the province relation's `subarea` members from the OSM API
  (`https://api.openstreetmap.org/api/0.6/relation/223136.json`), polygons from Nominatim by OSM ID.
  Overpass was not used: every endpoint failed on 2026-12-04 (at capacity, empty response, SSL error).
- **Downloaded on**: 2026-12-04T19:14:49Z (User-Agent `wfo-research-client/0.1`).
- **District relation IDs (13)**: Bodrum 1827275, Dalaman 1827399, Datça 1645432, Fethiye 1827656,
  Kavaklıdere 1624125, Köyceğiz 1827377, Marmaris 1827293, Menteşe 1827294, Milas 1827276, Ortaca 1827378,
  Seydikemer 3671798, Ula 1827295, Yatağan 1613889.
- **Files**: `data/raw/osm/admin_osm.gpkg` (layers province, districts; EPSG:4326) + `.source.json`;
  processed copy in EPSG:32635: `data/processed/admin.gpkg`.
- **Notes**: the province polygon includes territorial sea (17,762 km²); the districts are land only
  (12,429 km²). The grid removes sea with the CORINE land filter; the 12,424 grid cells (12,424 km²) agree with
  the district land area to within 0.04 %.
- **Licence**: ODbL 1.0, © OpenStreetMap contributors.

## Existing helibases and lookout towers (OGM, public sources)

## Synthetic instances
Generated, not downloaded: `python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all`.
Parameters and seeds are in `configs/synthetic.yaml`; each `.npz` stores its
generating parameters in `meta`.
