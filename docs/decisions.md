# Decisions log

Format: date — decision — reason — status. Changes that deviate from the approved proposal are marked ★ and must be reported to the course instructor.

## 2026-11-11 — Working mode
- **Decision:** For now the project is run by one person (Mahmud). The Person 1/2/3 responsibilities in the roadmap are held by one person until tasks are delegated to the team (planned for later stages, e.g., paper writing and review).
- **Reason:** Faster start; team members will be brought in later.
- **Status:** Active.

## 2026-11-11 — Phase 0 (literature)
- **Decision:** The paper will not claim to be "the first metaheuristic study for Türkiye". Novelty rests on: joint siting of helibases, engine standby points and lookout towers; an open FIRMS-based risk grid; an equal-budget, statistically tested comparison of GA, PSO and NSGA-II; out-of-sample validation.
- **Reason:** Karakoç et al. (2026) already used NSGA-II for resource allocation in Manavgat; the other Turkish studies use exact models or GIS analyses (docs/literature.md §4).
- **Status:** Accepted by Mahmud; instructor not yet informed.

- **Decision:** Contribution list = the three items in docs/literature.md §5.
- **Status:** Draft, accepted by Mahmud.

- **Suggestion:** If the pilot region is Muğla, define Milas and Yatağan as sub-regions so results can be compared with Maraş et al. (2023) and Avcı et al. (2024).
- **Status:** To be decided in Phase 2.

- **Pending:** Target journal (shortlist: Fire / TJFS / PAJES).
- **Pending ★:** Statistical tests changed from Wilcoxon signed-rank + Friedman to Mann–Whitney U + Holm + Vargha–Delaney A12 per instance, and Friedman + Nemenyi across ≥8–12 instances (roadmap §2, item 4). ~~Report to instructor.~~ Not reported; treated as accepted and stated in the methods section (2026-12-09).
- **To do:** Complete references [1], [2], [4] of the proposal (docs/literature.md §7).

## 2026-11-11 — Phase 1 (environment and repo)
- **Decision:** Shared instance format for synthetic and real data: one `.npz` file with `w` (cells), `T_h` (cells × helibase candidates, minutes), `T_a` (cells × engine candidates, minutes), `V` (tower candidates × cells, boolean visibility), plus cell and candidate coordinates. Loaded through one `load_instance()` function.
- **Reason:** Lets Phases 4–5 start on synthetic data before the real matrices of Phase 3 exist (roadmap §5, Phase 3 acceptance criterion).
- **Status:** Active.

## 2026-12-04 — Phase 1 (environment and repo), implementation decisions
- **Decision:** Conda environment `wildfire` uses conda-forge only (`channels: [conda-forge, nodefaults]`). No version pins except `python=3.11`.
- **Reason:** Mixing channels or pip wheels breaks GDAL/rasterio/PROJ on Windows. A dry-run solve on 2026-12-04 resolved the full package list without pins (GDAL 3.12.3, numpy 2.4, pandas 3.1, pymoo 0.6.2, mealpy 3.0.2). A pin is added only when a real incompatibility shows up, and then documented here.
- **Status:** Active.

- **Decision:** mealpy (and its dependency opfunu) is installed from conda-forge, not pip. The `pip:` section contains only `-e .`.
- **Reason:** mealpy is on conda-forge (3.0.2). This keeps pip from replacing conda-managed numpy/scipy/pandas.
- **Status:** Active.

- **Decision:** Config convention. Every key in configs/*.yaml must be present, and unknown keys are rejected. A value not decided yet is `null` with a `# TODO(Phase N)` comment (only fields typed Optional may be null). `wfo.config.require()` raises if code uses a TODO value. Example values from the roadmap (1 km cells, 30 % forest share, budget 10 000, M = 5, random-key encoding, FIRMS/CORINE filters) stay TODO until decided in their phase. Filled values: `crs: EPSG:32635` (roadmap §4) and `n_runs: 20` (approved proposal).
- **Reason:** "Do not invent data or parameter values" (project conventions). Rejecting missing and unknown keys catches typos early. Decided by Mahmud on 2026-12-04.
- **Status:** Active.

- **Decision:** Instance format details (format_version 1). Arrays: `w` (float64, ≥ 0, Σ = 1 within 1e-9), `cell_xy`, `T_h`, `T_a` (float64, minutes, ≥ 0, finite), `V` (bool), `heli_xy`/`engine_xy`/`tower_xy` (float64), and integer ID arrays `cell_id`, `heli_id`, `engine_id`, `tower_id` (int64, 1-D, unique, length = matching matrix dimension). Meta is stored as JSON (`name, crs, source, seed, created` + extras). Files are read with `allow_pickle=False`. Arrays are read-only after construction.
- **Reason:** `cell_id` maps instance rows to `data/processed/grid.gpkg` (Phase 3) and candidate IDs map columns to `candidates.gpkg`. These are needed for maps (Phase 7) and out-of-sample validation (Phase 6). The ID arrays were requested by Mahmud on 2026-12-04. No pickle means loading a file never executes code.
- **Status:** Active.

- **Decision:** A candidate type may have zero candidates (`T_h` of shape (n_cells, 0), `V` of shape (0, n_cells), `*_xy` of shape (0, 2)). Required: n_cells ≥ 1 and n_heli + n_engine ≥ 1.
- **Reason:** Allows scenarios without towers (or without one vehicle type) for sensitivity analysis. At least one vehicle type is needed for the arrival time min(T_h, T_a) to be defined. Requested by Mahmud on 2026-12-04.
- **Status:** Active.

- **Decision:** Synthetic instances (configs/synthetic.yaml) use illustrative parameters: helicopter 10 min setup + 200 km/h; engine 3 min setup + 50 km/h × detour 1.4; tower radius 6 km with 30 % random occlusion; 3 Gaussian risk hotspots (small) / 1 (tiny). small = 14×14 cells (1 km), 8 heli + 15 engine + 7 tower; tiny = 4×5 cells, 3 + 3 + 2. Coordinates are local metres (meta crs `local-metres`); IDs are 0..n−1.
- **Reason:** Only for developing and testing Phases 4–5 before the real matrices exist. These values are not used in results. Accepted by Mahmud on 2026-12-04.
- **Status:** Active.

## 2026-12-04 — Phase 2 (data and risk grid), decided by Mahmud
- **Decision:** Pilot region Muğla, whole province (OSM relation 223136). Grid of 1 km squares in EPSG:32635, aligned to multiples of 1000 m; a cell is kept if its centroid is in the province. Demand cell = forest_frac ≥ 0.30, where forest_frac is the share of CORINE pixels in S = {311, 312, 313, 321, 322, 323, 324}.
- **Status:** Active. No sub-regions yet (Phase 6).

- **Decision:** FIRMS: VIIRS S-NPP only. Filters in order: province buffered by 3 × KDE bandwidth, `type == 0`, `confidence != low`, ≥ 50 % of CORINE pixels within 190 m in S. ~~All detections are kept (density reflects detection counts, so large fires weigh more; no event clustering).~~
- **Status:** Filters active. "All detections kept" **superseded on 2026-12-05** by fire events (below).

- **Decision:** Train 2012–2021, validation 2022–2025. Validation counts never enter w.
- **Status:** Active (tested: removing validation points leaves w unchanged, for both density units).

- **Decision:** Risk weight w = 0.5·density_n + 0.25·slope_n + 0.25·veg_n, each component min–max normalised over demand cells, w = 0 off demand, Σw = 1. Vegetation scores 312: 1.0, 323: 0.9, 313: 0.8, 324: 0.7, 322: 0.6, 311: 0.5, 321: 0.4, other classes 0. Weights and scores are assumptions; sensitivity analysis in Phase 6.
- **Status:** Active.

- **Decision:** Second-objective fallback (roadmap §2 item 1): if Spearman ρ(f1, f2) > 0.95 in Phase 4, f2 becomes the risk weight not reachable within T minutes (option a). T is set in Phase 4 from a cited source. No cost data is collected.
- **Status:** Conditional (Phase 4).

- **Decision:** Phase 4 adds a "medium" synthetic instance (~100 km extent).
- **Status:** To do in Phase 4.

- **Decision:** The OGM fire inventory 2013–2025 (Zenodo DOI 10.5281/zenodo.21887740, CC BY 4.0, embargoed until publication) is a candidate external validation source.
- **Status:** Candidate.

- **Decision:** FIRMS input = the FIRMS country yearly summary files (no login), not the archive download.
- **Reason:** Scripted download works, and `type` and `version` are present; `version` = 2 in every year 2012–2025, and type-2 counts are stable (10.0k–13.1k per year), so there is no sign of mixed processing versions. Decided by Mahmud on 2026-12-04; rerun and compare when the archive arrives.
- **Status:** Active.

- **Decision:** CORINE land filter: a grid cell is kept only if its centroid is in the province AND ≥ 50 % of its CORINE pixels are land (not sea 523, not no data) (`grid.min_land_frac: 0.5`).
- **Reason:** The OSM province relation includes territorial sea (17,762 km² vs ~12,650 km² of land). Decided by Mahmud on 2026-12-04. Result: 12,424 cells vs 12,429 km² of OSM district land (agreement within 0.04 %).
- **Status:** Active.

## 2026-12-04 — Phase 2, implementation decisions
- **Decision:** `slope_mean` (not `slope_max`) enters w (`weights.slope_stat: mean`); both are stored in grid.gpkg.
- **Reason:** The mean describes the terrain of the whole cell; the max is driven by single 30 m pixels (cliffs, road cuts). Switchable for Phase 6.
- **Status:** Active.

- **Decision:** KDE = exact Gaussian kernel sum at cell centroids, in points per km² (each kernel integrates to 1); `fire_density` stores this raw density, and only its min–max normalised value enters w.
- **Reason:** A unit-bearing raw density is interpretable and comparable across bandwidths; normalisation makes w independent of the unit.
- **Status:** Active.

- **Decision:** File locations live in `configs/paths.yaml` (raw inputs, outputs, download retries), loaded with the other configs.
- **Reason:** No paths hard-coded in code; Phase 3 reuses it.
- **Status:** Active.

- **Decision:** CORINE pixel decoding is configurable: `grid_code` (official GeoTIFF, values 1–44, 48 = nodata, mapped to CLC codes with the standard legend) or `clc_code` (values 111–523). Unknown values are no data (= not land). Unexpected values under `grid_code` raise an error.
- **Reason:** The official GeoTIFF and the Earth Engine asset store different values; decoding the wrong way would silently mislabel classes.
- **Status:** Active (`clc_code` for the Earth Engine file).

- **Decision:** Districts = the province relation's `subarea` members (OSM API) with polygons from Nominatim by OSM ID; Overpass is not used.
- **Reason:** Overpass failed at every endpoint on 2026-12-04, and osmnx's tag query (OR semantics) returned 90 polygons including neighbourhoods and an island. The subarea list gives exactly the 13 districts.
- **Status:** Active.

## 2026-12-05 — Phase 2: fire events and CORINE source (decided by Mahmud)
- **Decision:** The baseline fire density uses **fire events**, replacing "all detections kept". After all FIRMS filters (including the wildland mask), two detections are linked if they are within 1000 m and their acquisition dates differ by at most 1 day; events are the connected components (chaining allowed; cKDTree + union-find). Event point = centroid of the event's first-day detections. Baseline density = Gaussian KDE (h = 2 km) of training event points, weight 1 each. Detection-based density stays available (`density.unit: detections`) as a Phase 6 sensitivity variant.
- **Reason:** 2021 dominated the detections: 3,775 of 6,345 in-buffer detections (59.5 %) and, after all filters, 3,041 of 3,621 training detections (84.0 %), so detection density mostly mapped the 2021 burn scars. The model is about initial attack, which depends on ignition frequency, not fire size. With events, 2021 is 47 of 257 training events (18.3 %).
- **Status:** Active.

- **Decision:** CORINE source = Google Earth Engine `COPERNICUS/CORINE/V20/100m/2018`, band `landcover`, version **V20**, downloaded in its native EPSG:3035 grid without resampling (`python -m wfo.data.corine_gee`), not the 20u1 GeoTIFF from the Copernicus site, which was unavailable on 2026-12-04. Masked pixels (written as 0) are no data = not land. Compare with 20u1 later if the site comes back. Logged in data_log.md.
- **Status:** Active.

## 2026-12-05 — Phase 2, implementation decisions
- **Decision:** Training and validation detections are clustered into events separately; an event's split is its start year.
- **Reason:** Keeps "validation never enters w" strict: a validation detection on 1 Jan 2022 cannot chain two training detections into one event. The cost is that a fire burning across New Year 2021/22 would count as two events (none was seen in the data).
- **Status:** Active.

- **Decision:** `duration_days` = last − first acquisition date + 1 (a single-day event has duration 1). Event ids are ordered by start date. grid.gpkg stores `event_count_train` / `event_count_val` (event points per cell) next to the detection counts.
- **Status:** Active.

- **Decision:** Persistent-detection check, as a diagnostic only: detections after filters 1–3 are binned on a 375 m grid (one VIIRS pixel), and each bin's distinct years, the number of detections that pass the wildland mask, and the distance to the nearest FIRMS type-2 detection are reported (`results/summary/firms_persistence_check.csv`). Nothing is removed.
- **Reason:** Detects static heat sources (power plants, mines, landfills) that the `type` flag missed; there is no type-2 detection in or near Muğla. Result: the 24 bins detected in ≥ 3 years hold 119 detections, of which 7 pass the wildland mask; no filter change needed.
- **Status:** Active.

- **Decision:** The Earth Engine download window = grid lattice (province bounds + 3 × KDE bandwidth, rounded out to whole cells) + wildland radius (190 m), transformed to EPSG:3035 with densified edges and snapped outwards to native pixels. Too-large requests are split into four tiles recursively (`gee.max_split_depth: 4`). Earth Engine credentials stay in the user profile; the Cloud project ID is in `landcover.gee.project`. Signed download URLs are kept only in the git-ignored `.source.json`.
- **Status:** Active.

## 2026-12-05 — Phase 2: baseline risk weight from the Phase 2b calibration (decided by Mahmud)
- **Decision ★:** Baseline w = 0.5·(event KDE share, h = 5 km, train years 2012–2021) + 0.5·uniform over demand cells, i.e. w = (1 − ε)·d/Σd + ε/N with ε = 0.5 (`weights.form: density_background`, `density.kde_bandwidth_m: 5000`). Slope and vegetation are removed from w (slope_mean, slope_max and veg_score are still computed and stored in grid.gpkg). The previous form stays available as `weights.form: weighted`.
- **Reason:** Phase 2b out-of-sample calibration (fit 2012–2017, test 2018–2021, 2022–2025 untouched): the previous form (a = 0.5, h = 2 km) was no better than uniform (gain −0.021, CI −0.099…0.061); hazard-only candidates were worse than uniform; density with a wide bandwidth plus a uniform background was best (h = 5 km, ε = 0.5: gain +0.265, CI 0.131…0.409; without 2021 +0.368). Exact h and ε were chosen from the best family as round values; the winner was selected on the same test events, so its gain is optimistic. Deviates from the approved proposal; **report to instructor** (2026-12-09: not reported to the instructor; treated as accepted and stated in the methods section).
  - Note: these numbers are from the 6 km-buffer build (commit 9d0c0f0). Rerun on the 15 km-buffer events (below): the baseline ranks first, gain +0.269 (CI 0.133…0.411), without 2021 +0.372 (CI 0.184…0.572); top-10 % capture 37 % (39 % without 2021); same 97 scored test events.
- **Status:** Active.

- **Decision:** Phase 6 sensitivity of w: h ∈ {3, 8} km, ε = 0.25, and the old weighted form with slope and vegetation.
- **Status:** To do in Phase 6.

- **Decision (option):** In Phase 4, slope and vegetation may enter the burned-area indicator A(t) as a cell-specific growth rate (risk = likelihood × consequence) instead of w.
- **Status:** Option for Phase 4.

- **Decision:** Limitation to report: 19.8 % of 2018–2021 test events fell outside demand cells (16 outside the grid, 8 in non-demand cells).
  - Note: the events outside the grid are almost all in the FIRMS buffer, i.e. outside Muğla, not gaps in the demand definition. With the 15 km buffer: 152 test events, 47 outside the grid (46 outside the province polygon, 1 in a coastal cell dropped by the land filter), 8 in non-demand cells. Within the province, 9 of 106 test events (8.5 %) are outside demand cells; that is the figure that measures the demand definition.
- **Status:** Active (limitation).

- **Decision:** The FIRMS buffer stays at 3 × KDE bandwidth, so with h = 5 km it is 15 km (was 6 km). The grid lattice padding and the Earth Engine CORINE window follow the same rule; CORINE was downloaded again for the larger window (pixel-identical on the overlap).
- **Reason:** The 2026-12-04 rule avoids KDE edge effects: at 6 km a 5 km kernel still has about half its peak weight at the buffer edge, so border cells would be biased low. Chosen by Mahmud on 2026-12-05. Result: 6,997 detections in the buffer → 4,541 after all filters; 319 training events (2021: 15.4 %), 95 validation events.
- **Status:** Active.

## 2026-12-05 — Phase 2, implementation decisions
- **Decision:** CORINE is reprojected onto the grid's 100 m lattice with a near-exact transformer (WarpedVRT `tolerance = 1e-6` px instead of GDAL's 0.125 px).
- **Reason:** With the default, ~0.1 % of nearest-neighbour pixels (4,399 of 4.09 million) changed when the output extent changed (6 km vs 15 km padding), which moved 1–2 demand cells. With 1e-6 the pixels are identical on the overlap (tested). rasterio rejects 0.
- **Status:** Active.

- **Decision:** One function, `wfo.grid.risk.density_background_weights`, computes the baseline w in the grid build and the V1 candidates in the calibration, so the baseline is exactly the calibrated candidate.
- **Status:** Active.

## 2026-12-05 — Phase 3: resources, travel times and candidates (decided by Mahmud)
- **Decision:** Helicopter: T_h[i, j] = 10 min setup + Euclidean distance / 148 km/h. Speed 148 km/h (80 kt) from
  Maraş et al. 2023 (Aerospace 10(3):305, doi 10.3390/aerospace10030305; Milas); setup 10 min from Akay & Bilici 2022
  (doi 10.57165/artgrid.1201452). Sensitivity value for Phase 6: 225 km/h.
- **Status:** Active (`configs/resources.yaml: helicopter`).

- **Decision:** Fire engine: T_a[i, j] = 5 min setup + shortest directed road-network time + off-road leg from the
  nearest road node to the cell centroid at 4 km/h (walking speed; assumption). Road speeds by class, "medium"
  condition, from the Turkish forest-road literature (doi 10.33904/ejfe.952174, Table 1): asphalt 50, gravel 40,
  forest road 25 km/h; good/poor kept for sensitivity (60/50/40, 50/40/30, 30/25/20). Paths and footways are excluded.
- **Deviation (minor):** no separate slope correction of engine speeds, unlike the proposal/roadmap ("eğimle
  düzeltme katsayısı"); the road-class speeds already reflect forest terrain.
- **Status:** Active (`resources.yaml: engine`).

- **Decision:** Tower visibility: GDAL viewshed (`osgeo.gdal.ViewshedGenerate`) on the 30 m Copernicus DEM, observer
  10 m, target 100 m (smoke column), range 20 km (Coşgun et al. 2023, doi 10.3390/fire6080305, following OGM guidance
  and Communiqué No. 285). V[k, i] = True if ≥ 50 % of the cell's DEM pixels are visible (configurable).
- **Status:** Active (`resources.yaml: tower`).

- **Decision:** Values for Phase 4, stored now in `scenarios.yaml`: δ_tower = 2 min (OGM statement), δ_none = 10 min
  (assumption; sensitivity 5 and 15), coverage threshold T = 15 min (OGM strategy: intervene by the 15th minute;
  sensitivity 20 min, OGM Fire Action Plan 2008, degree I).
- **Status:** Active.

- **Decision:** Candidates. Helibases: Maraş et al. 2023 rules on grid cells (within 5 km of a settlement, within
  500 m of a road, elevation ≤ 750 m, mean slope ≤ 25 %, not forest, wetland or water), thinned to one per block.
  Settlements = CORINE urban fabric (111, 112). Engines: drivable non-track road nodes thinned by spacing, aiming for
  150–300; spacing starts at ~7 km. Towers: DEM local maxima within 1 km of a road, ranked by visible demand weight,
  top N = 100. Existing facilities (OSM forestry helipads, OurAirports forestry heliports, the two reported OBM bases,
  OSM fire-lookout towers) are forced in with existing = True. Build the matrices for the whole province once;
  Phase 6 sub-regions are subsets.
- **Status:** Active.

## 2026-12-05 — Phase 3, implementation decisions
- **Decision:** "Nearest road node" = the nearest OSM node of a drivable way in the routing graph, i.e. the nearest
  vertex of the edge geometries (the simplified graph keeps the original vertices in each edge's geometry). The
  network time to a vertex inside edge u→v is time(j→u) + the length share of the edge's time; when several directed
  edges pass through the vertex the fastest entry counts (one-way roads respected).
- **Reason:** The simplified graph's nodes are only junctions and class changes; snapping to them put 63 % of demand
  cells more than 500 m from a "node" although roads passed closer (off-road median 694 m → 390 m, engine coverage
  ≤ 30 min 66 % → 76 % of cells after the fix).
- **Status:** Active.

- **Decision:** Helibase block = **10 km** (93 generated + 12 existing = 105 candidates). 5 km gave 240 generated,
  8 km 124, 12 km 80; 10 km is the round value nearest the "around 50–100" target. Engine spacing stays at **7 km**:
  296 candidates (within 150–300). Blocks are aligned to multiples of the block size in EPSG:32635; a helibase block
  keeps the eligible cell nearest to the mean of its eligible cells, an engine block the node nearest its centre.
- **Status:** Active (`candidates.helibase.block_m`, `candidates.engine.spacing_m`).

- **Decision:** Helibase rules are evaluated per grid cell (all 12,424 land cells in the province, not only demand
  cells): settlement distance = cell centroid to the nearest CORINE 111/112 pixel centre; road distance = centroid to
  the nearest asphalt or gravel road geometry (truck access, not forest tracks); elevation = mean of the 30 m DEM
  pixels in the cell; slope = mean of per-pixel Horn slope in percent; land cover = share of the cell's CORINE pixels
  outside forest (311–313), wetland (411–423) and water (511–523) ≥ 0.5. The candidate point is the cell centre.
  Rule counts (fail alone): settlement 6,819, road 6,935, elevation 3,948, slope 7,195, land cover 4,459; 1,684 cells
  pass all.
- **Status:** Active.

- **Decision:** OSM tag → road class: `surface` wins (paved kinds → asphalt; compacted, fine_gravel, gravel,
  pebblestone, unpaved, rock → gravel; dirt, ground, earth, grass, sand, mud, … → forest), then `tracktype`
  (grade1–2 → gravel, grade3–5 → forest), else `highway` (motorway…tertiary, residential, living_street → asphalt;
  unclassified, service, road → gravel; track → forest). A merged edge with several values takes the slowest class.
  Access tags are not used (fire engines may use forestry and private roads).
- **Reason:** Surface and tracktype describe the running surface directly but are present on only 19 % of the km.
  The highway defaults (unclassified/service as gravel, residential as asphalt) are assumptions; 81 % of the km is
  classed from `highway` alone.
- **Status:** Active (mapping in `resources.yaml`).

- **Decision:** Engine candidates are restricted to the largest strongly connected component of the directed graph
  (88,739 of 105,097 nodes) and inside the province; cells snap to vertices of that component's edges, so every T_a
  is finite.
- **Status:** Active.

- **Decision:** Viewshed details: DEM no-data (missing sea tiles) is filled with 0 m for the line-of-sight
  computation and excluded from the pixel counts; curvature coefficient 0.85714 (GDAL's value for visible light);
  pixels beyond 20 km are not visible. Tower peaks: 33 × 33 px (≈ 1 km) local maxima, flat plateaus give one pixel;
  4,461 maxima → 2,485 in the province → 1,909 within 1 km of any drivable road (tracks included) → 1,876 more than
  1 km from an existing tower; ~~the top 100 by Σ w over cells with V = 1 are kept~~ (superseded 2026-12-05, Phase 4:
  greedy marginal coverage, below).
- **Note:** ranking by individual score clusters the generated towers on the high-w west (Milas/Bodrum); overlap
  between towers is left to the optimisation. A coverage-aware pre-selection (greedy) would be an alternative.
- **Status:** Viewshed details active; the top-100 ranking is superseded.

- **Decision:** Existing sites: OSM points within 1 km are one site (mean position); the OurAirports Fethiye heliport
  merges with the OSM Değirmenbaşı/Fethiye pads. Generated candidates closer than 1 km to an existing site of the
  same type are dropped. Result: 12 helibase sites (17 OSM pads + 1 OurAirports), 28 towers, no existing engine
  sites. The two reported OBM bases were found in OSM by name, so no geocoding was needed.
- **Status:** Active; replace/extend with the official OGM list when it arrives.

- **Decision:** Overpass endpoint = the public mirror `maps.mail.ru/osm/tools/overpass/api`; the facilities query
  uses the province bounding box instead of an `area(...)` lookup.
- **Reason:** overpass-api.de refused connections and then answered 502 on 2026-12-05; the area lookup timed out on
  the mirror. Same Overpass API and OSM data, no new dependency (data_log.md).
- **Status:** Active.

- **Decision:** Instance format version 2: per-type `heli_existing`, `engine_existing`, `tower_existing` flags;
  version-1 files still load (flags all False). The real instance is `data/processed/mugla_instance.npz` (rows =
  demand cells in grid.gpkg `cell_id` order, w from grid.gpkg); other candidate attributes are in
  `data/processed/candidates.gpkg` (layers heli, engine, tower, heli_rules).
- **Status:** Active.

- **Limitation:** long off-road legs where OSM has no mapped road: p90 1.8 km, p99 4.1 km, max 7.6 km (111 demand cells
  > 4 km, 65 of them in Köyceğiz). At 4 km/h these dominate T_a for remote cells (max nearest-engine time 174 min). OSM
  track coverage may be incomplete there, which would overstate engine times.
- **Status:** Active (limitation; check against official forest-road data if available).

## 2026-12-05 — Phase 4: problem model (decided by Mahmud)
- **Decision:** Burned-area indicator A_i(t) = (v_i·s_i·t)², with v_i·s_i normalised to mean 1 over the instance's
  (demand) cells, so f2 = Σ w_i A_i(t_i) is in min². Slope factor s_i = exp(0.069·min(θ_i, 20°)), θ_i = `slope_mean`
  in degrees (McArthur's rule, spread doubles every 10° upslope, as formalised by Noble, Bary & Gill 1980, Aust. J.
  Ecol. 5:201–203). Fuel factor v_i = veg_score_i / mean(veg_score). Quadratic growth from the elliptical fire-shape
  model (Van Wagner 1969; **check the exact citation before the paper**).
  - The 20° cap is an assumption (Phase 6 sensitivity: no cap; `burned_area.slope_cap_sensitivity: [null]`); 29 % of
    the real demand cells are steeper than 20°.
  - The fuel factor from veg_score is an assumption; wind is not modelled (limitation).
- **Reason:** keeps slope and vegetation in the model as consequence (spread rate) after they were removed from w
  (Phase 2b), and makes f2 differ from f1 cell by cell (roadmap §2 item 1).
- **Status:** Active (`scenarios.yaml: model.burned_area`).

- **Decision:** Fallback second objective f2_alt = Σ w_i·1[t_i > T], T = 15 min (roadmap §2 item 1 option a); a cell
  with t_i = T counts as reached. Computed alongside f2; which one is used is decided after the conflict test.
- **Status:** Decided 2026-12-07: f2 stays the objective; f2_alt is a secondary metric only (below).

- **Decision:** Tower constraint g = c − coverage(S_t) ≤ 0, coverage = Σ w_i over cells seen by ≥ 1 selected tower,
  c = coverage of the instance's existing tower network (policy reading: a new plan must not see less risk than
  today; the proposal gives no value). Per-scenario override `tower_coverage_min`. Returned as a pymoo-style
  inequality. ~~Single-objective methods use a static penalty f + λ·max(0, g) with λ = `model.penalty_weight`
  (TODO Phase 5).~~ Superseded 2026-12-07: Deb's feasibility rules in all algorithms, no penalty (below). Replaces
  the `tower_min_coverage_frac` TODO.
- **Status:** Active (constraint); penalty superseded.

- **Decision:** Reference scenario `mugla_ref`: the real instance with K_h = 12, K_t = 28 (= the existing counts) and
  K_a = 30 (placeholder until Phase 6).
- **Status:** Active (K_a placeholder).

- **Decision:** Generated tower candidates are chosen by greedy marginal coverage: from an empty set, repeatedly add
  the eligible DEM peak (1,876) that sees the most not-yet-covered demand weight until 100 are chosen; existing
  towers' coverage does not count as covered (empty start, plan Q&A 2026-12-05), existing towers are still forced
  in. Replaces the top-100 ranking by individual visible weight (`resources.yaml: candidates.tower.selection`).
  Result: w visible from the generated towers 54.6 % → 98.9 %, from all candidates 79.6 % → 99.2 %; 11 peaks are in
  both sets; cells per generated tower 388 → 302 (`results/figures/phase3_towers_greedy.png`).
- **Status:** Active.

## 2026-12-05 — Phase 4, implementation decisions
- **Decision:** Instance format version 3 adds optional per-cell `cell_slope_deg` and `cell_veg_score` (both or
  neither; v1/v2 files load with both absent). The real instance takes them from grid.gpkg `slope_mean` and
  `veg_score`. `Problem` refuses an instance without them (f2 undefined).
- **Status:** Active.

- **Decision:** Random-key decoder: per type the K largest keys; ties → lower candidate index (stable sort); keys
  must be finite and in [0, 1]. `algorithms.yaml: encoding: random_key`.
- **Status:** Active.

- **Decision:** One `EvaluationCounter` per run counts every evaluation (`Problem.evaluate`, `evaluate_selection`,
  and greedy's `addition_f1`, which counts one evaluation per candidate addition scored). Budget modes: `raise`
  (request larger than the remainder → BudgetExhausted, nothing evaluated) and `stop` (exactly the remainder is
  evaluated). In the pymoo adapter, rows beyond the budget get F = G = +inf and are not evaluated.
- **Status:** Active.

- **Decision:** Greedy baseline: start empty; each step adds the candidate of any type with remaining capacity that
  gives the lowest f1; ties → lowest global index (helibases, then engines, then towers). With no vehicle selected
  f1 = ∞, so the first pick is a vehicle. The tower constraint is checked at the end, not repaired.
  Existing-anchored: existing helibases and towers fixed (12 + 28; medium 4 + 8), the remaining capacity (engines)
  filled greedily.
- **Status:** Active.

- **Decision:** Pilot NSGA-II for the conflict test uses pymoo's NSGA2 defaults (population 100, float random
  sampling, SBX, polynomial mutation), untuned; the distinct non-dominated selections and spreads are taken from
  the feasible members of the final population. Normalised spread of an objective = (front max − front min) /
  (max − min over the 1,000 random solutions). Phase 5 sets the real operators and parameters.
- **Status:** Pilot only.

- **Decision:** Medium synthetic instance (`synthetic.yaml: medium`): 50 × 50 cells of 2 km (100 km), 30 helibase /
  80 engine / 40 tower candidates, seed 3, 3 hotspots (σ 10–25 km); the first 4 helibases and 8 towers are flagged
  existing; scenario `synthetic_medium` K = 4 / 8 / 8. Real travel parameters (helicopter 10 min + 148 km/h; engine
  5 min + distance × 1.454 / 56.3 km/h; tower radius 20 km). Calibrated on the real instance:
  - engine: the median over demand cells of the least-squares slope of T_a[i, :] on straight-line distance is
    1.5505 min/km (38.7 km/h straight-line); detour 1.454 = mean of the 4 non-zero Phase 3 hand checks; speed =
    1.454 × 60 / 1.5505 = 56.3 km/h (the ratio, not the split, is what the data fix).
  - occlusion 0.537 = 1 − mean share of demand cells within 20 km that a real tower candidate sees (0.4627).
  - synthetic slope and veg_score fields (Gaussian bumps) span the real demand-cell ranges (0–41°, 0.12–1.0); drawn
    last, so the other arrays of `small` and `tiny` are unchanged. Per-instance `travel`/`visibility` blocks
    override the global ones (null = global).
  - Hotspot σ, existing counts and K are illustrative.
- **Status:** Active (development and testing only, not in the paper's results).

## 2026-12-07 — Phase 4 results → decisions (decided by Mahmud)
- **Decision ★-check:** f2 stays as in the approved proposal: f2 = Σ w_i A_i(t_i).
- **Reason:** the pre-set switch rule (Spearman ρ > 0.95, roadmap §2 item 1 / decisions 2026-12-04) is not met (real
  0.895, medium 0.446); among the best 10 % by f1, ρ = 0.472 (real), so the objectives conflict where it matters.
- **Status:** Active.

- **Decision:** f2_alt is not used as an objective. It is reported as a secondary metric (share of w not reached within
  T, i.e. coverage within T).
- **Reason:** with δ_none = 10 min and engine setup 5 min, no untowered cell can be reached within T = 15 min, so f2_alt
  mainly measures tower placement.
- **Status:** Active.

- **Decision (pre-registered):** if the tuned NSGA-II on the tuning instance (Phase 5) yields fewer than 5 distinct
  non-dominated solutions or a normalised spread below 5 % in either objective, f2 is revisited before Phase 6.
  - Operationalised (plan approved 2026-12-07): measured on the external archive of the tuned NSGA-II
    on synthetic_medium at the proposed budget B, as the **median over the 10 final-run seeds**; distinct = distinct
    (f1, f2) vectors; normalised spread of objective k = (max − min of f_k on the archive) / (nadir_k − ideal_k) with
    the scenario's fixed normalisation bounds.
- **Status:** Pre-registered (evaluated in Phase 5).

- **Decision:** Constraint handling = Deb's feasibility rules in all three algorithms: a feasible solution beats an
  infeasible one; among infeasible solutions the lower violation max(0, g) wins; among feasible ones the better
  objective wins. No penalty weight (`model.penalty_weight` removed).
- **Status:** Active.

- **Decision:** Tuning instance = the medium synthetic instance (`synthetic_medium`); it shares no data with the real
  test instances. Algorithms are never tuned on real instances.
- **Status:** Active.

- **Decision:** Greedy is a reference method, reported with its evaluation count, not an equal-budget competitor.
- **Status:** Active.

## 2026-12-07 — Phase 5 (algorithms), chosen in the plan Q&A (Mahmud)
- **Decision:** Hypervolume reference point = (1.1, 1.1) after normalising each objective with the scenario's fixed
  ideal and nadir (10 % beyond the nadir, a common convention, so extreme front points still count).
- **Note:** the nadir is the worst feasible reference solution (mostly random solutions), so every HV includes a large
  box shared by all algorithms; 1 % of HV is a modest front improvement.
- **Status:** Active.

- **Decision:** PSO = own implementation of the constriction-coefficient PSO of Clerc & Kennedy (2002, IEEE Trans.
  Evol. Comput. 6(1):58–73): χ = 0.7298, c1 = c2 = 1.49618, gbest topology, synchronous updates, positions clipped to
  [0, 1] with the velocity kept, velocity clamped per component (clamp tuned), initial velocity 0 (Engelbrecht 2012,
  "Particle swarm optimization: velocity initialization", IEEE CEC). pbest/gbest updates use Deb's rules.
- **Reason:** a short own implementation keeps the random-key decoder, the evaluation counter and the feasibility
  rules identical to GA/NSGA-II (roadmap §2 item 6 allows mealpy or own).
- **Status:** Active.


## 2026-12-07 — Phase 5, implementation decisions and results
- **Decision:** normalisation bounds (scenarios.yaml, `python -m wfo.experiments.phase5 normalise`, seed 0):
  synthetic_medium ideal (20.509, 543.5), nadir (35.695, 1181.4) from 579 feasible reference solutions;
  mugla_ref ideal (18.286, 410.4), nadir (25.781, 919.3) from 101. On mugla_ref greedy sets both ideal components.
- **Note:** algorithms find points better than the reference-set ideal (normalised values < 0), so HV can exceed
  1.21 = 1.1²; the bounds stay fixed, so HV values remain comparable within a scenario.
- **Decision:** GA and PSO sub-runs (one per weight vector, budget split_budget(B, 5)) are interleaved one
  generation / iteration at a time and share one archive; the state at any total b then equals a run with budget b
  (tested), so one 100,000-evaluation run per seed gives the whole HV-vs-budget curve.
- **Decision:** GA uses pymoo PM with per-individual probability 1.0 and per-variable probability k/n (the tuned
  quantity); SBX/PM distribution indices and SBX probabilities are pymoo defaults (prob 0.9, eta 15, prob_var 0.5;
  PM eta 20).
- **Decision (tuning, synthetic_medium, 10 seeds × 20,000 evaluations, max median archive HV; phase5_tuning.csv):**
  GA pop 100, mutation 1/n (median HV 1.3601, IQR 0.0068); NSGA-II pop 200, mutation 1/n (1.3718, 0.0075); PSO
  swarm 100, clamp 0.2 (1.2576, 0.0213). NSGA-II pop size and both PSO values are at the edge of the grid; the grid
  was fixed by the brief and was not extended. 1/n vs 5/n differs by less than one IQR for GA and NSGA-II at pop 100–200.
- **Proposal (not yet confirmed by Mahmud):** B = 20,000 evaluations. Smallest checkpoint where the median HV is
  within 1 % of the 100,000-evaluation value: GA 16,000, PSO 13,000, NSGA-II 12,000; max 16,000, rounded up to 20,000.
- **Pre-registered f2 check at B = 20,000** (median over seeds 20–29): synthetic_medium NSGA-II 66.5 distinct
  non-dominated solutions, spreads 14.5 % (f1) / 19.4 % (f2) → **not triggered; f2 stays.** For information,
  mugla_ref: 14 solutions, spreads 0.7 % / 0.6 % (would trigger; not part of the rule).
- **Status:** Active (B fixed at 50,000 on 2026-12-09, Phase 6a).

## 2026-12-09 — Phase 5b decisions (Mahmud)
- **Decision:** mugla_ref (whole province) will not be a Phase 6 test instance; the Phase 6 test instances will be
  sub-regions. Using mugla_ref for the Phase 5b budget check therefore does not leak into the test results.
- **Status:** Active.

- **Decision:** The course instructor was not informed of the deviations marked ★ (statistical tests, 2026-11-11;
  baseline risk weight w, 2026-12-05). They are treated as accepted and will be stated, with their reasons, in the
  methods section of the course report and of the paper. This replaces "report to instructor" for those entries.
- **Status:** Active.

## 2026-12-09 — Phase 5b, checks before B is fixed
- **Decision (grid edges, synthetic_medium, seeds 0–9, 20,000 evaluations, same rule as tuning):** NSGA-II pop 400
  (median HV 1.3768, IQR 0.0067) beats pop 200 (1.3718, 0.0075) → **NSGA-II pop_size 400**; PSO clamp 0.3 with swarm
  100 (1.2813, 0.0282) beats swarm 200 with clamp 0.2 (1.2698) and the old choice (1.2576) → **PSO velocity_clamp
  0.3**, swarm stays 100. Both winners are again at the edge of the tried values; swarm 200 with clamp 0.3 was not
  tried. Differences: NSGA-II less than one IQR, PSO about one IQR. algorithms.yaml updated.
- **Consequence:** the Phase 5 budget study and final runs were rerun with the new settings (phase5_summary.json now
  reflects them; the 2026-12-07 numbers are in git history, commit 4835bd7). **Proposed B on synthetic_medium is now
  25,000** (first checkpoint within 1 %: GA 16,000, NSGA-II 21,000, PSO 18,000), replacing the 20,000 proposal.
  Pre-registered f2 check at 25,000: 51.5 distinct solutions, spreads 14.7 % / 18.9 % → still not triggered.
- **Result (budget check, mugla_ref, seeds 10–14, 100,000 evaluations):** median HV relative to 100k at 20k / 50k:
  GA 0.958 / 0.990, PSO 0.989 / 0.999, NSGA-II 0.925 / 0.995. The Phase 5 rule applied to mugla_ref would give
  50,000 (GA 48,000, NSGA-II 45,000, PSO 20,500). NSGA-II's best f1 approaches greedy's (18.30 vs 18.29 at 100k) and
  its best f2 passes greedy's after ~25k (399.0 vs 410.4 at 100k); runs with an archive point not dominated by greedy:
  NSGA-II 0 / 1 / 4 / 4 of 5 at 10k / 20k / 50k / 100k; GA and PSO 0 of 5 throughout.
- **Decision:** "not dominated by greedy" and "dominates greedy" use a relative tolerance of 1e-9: the same selection
  evaluated singly (greedy) and in a batch differs by ~3e-13 in f2, which otherwise counts as an improvement
  (found in the seeded pilot). `wfo.algorithms.runner.DOMINANCE_RTOL`.
- **Result (greedy-seeded pilot, diagnostic only, mugla_ref, seeds 20–24, 20,000 evaluations):** the greedy keys
  (selected candidates 1.0, the others uniform random < 1) are the first individual of every initial population (GA:
  each of the 5 sub-runs). Archives with points dominating greedy: GA 1 of 5, NSGA-II 1 of 5; largest gains f1
  −0.084 min (−0.46 %), f2 −8.45 min² (−2.06 %). In the other 8 runs greedy's selection itself stays in the archive.
  Greedy's own 26,966 evaluations are not counted in the budget.
- **Decision (district table, results/summary/district_stats.csv):** a demand cell, candidate or event belongs to the
  district whose OSM polygon contains its centroid; items in no polygon form a row "(outside districts)": 39 demand
  cells (0.3 % of w) and 130 events (100 training, 30 validation), 129 of them outside the province (FIRMS events come
  from the province buffered by 15 km; 2026-12-05).
- **Status:** Active (B fixed at 50,000 on 2026-12-09, Phase 6a).

## 2026-12-09 — Phase 6a: Phase 6 design fixed before any Phase 6 run (Mahmud)
- **Decision (budget):** B = 50,000 evaluations for every Phase 6 instance (`scenarios.yaml`
  experiment.budget_evaluations). Reason: the Phase 5b budget check on mugla_ref, the largest instance — NSGA-II at
  20,000 reached only 92.5 % of its 100,000-evaluation HV and 99.5 % at 50,000; the Phase 5 rule (first checkpoint
  within 1 %) gives 48,000 on mugla_ref (GA 48,000, NSGA-II 45,000, PSO 20,500). The sub-regions are smaller, so 50,000
  is conservative for them. This replaces the 25,000 proposal from synthetic_medium.
- **Decision (tuning closed):** the tuning grid was extended once, in Phase 5b; NSGA-II pop 400 vs 200 differs by less
  than one IQR of median HV. The pre-registered rule (max median archive HV, ties by lower IQR) was applied and the
  grid is not extended further, because tuning is not a contribution of the study. Settings: GA pop 100, mutation
  1/n; PSO swarm 100, clamp 0.3; NSGA-II pop 400, mutation 1/n.
- **Decision (pre-registered arms, `configs/phase6.yaml`):** main = GA, PSO, NSGA-II, seeds 100–119 (disjoint from
  every tuning and check seed; the loader checks this), budget B; baselines = random search (B, same seeds), greedy
  (deterministic, its evaluation count reported), existing layout (existing helibases and towers fixed, the rest
  greedy; only where K ≥ the existing count per type). Every stochastic run saves its full archive at 10,000, 25,000
  and 50,000 evaluations.
- **Decision (greedy-seeded arm, secondary):** NSGA-II with one initial individual encoding greedy's selection
  (selected candidates' keys 1.0, the rest uniform random), budget B − greedy's evaluations on that instance, same
  seeds; snapshots at the same total cost (greedy's evaluations included). Reported separately, not in the main
  Friedman test.
- **Decision (metrics and statistics):** primary = archive HV with each instance's fixed normalisation; secondary =
  best f1, best f2, archive size, best f2_alt; per run the number of archive points that dominate greedy and,
  separately, the number that are mutually non-dominated with greedy (relative tolerance 1e-9). Per instance
  Mann–Whitney U (two-sided) on HV for the three pairs of main-arm algorithms, Holm within the instance, Vargha–Delaney
  A12; across instances Friedman + Nemenyi on the median HV per algorithm and instance (main arm). The significance
  level is not set yet (phase6.yaml statistics.alpha null + TODO).
- **Decision (sub-regions, `region.yaml`):** R1 West = Bodrum, Milas; R2 North = Menteşe, Yatağan, Kavaklıdere;
  R3 South = Marmaris, Datça, Ula, Köyceğiz; R4 East = Fethiye, Seydikemer, Dalaman, Ortaca. Demand cells, candidates,
  existing facilities and events belong to the district whose OSM polygon contains their centroid; the 39 demand
  cells in no polygon go to the nearest district (Marmaris 11, Datça 6, Milas 6, Fethiye 4, Köyceğiz 4, Bodrum 3,
  Dalaman 3, Ortaca 1, Seydikemer 1; median distance in phase6a_summary.json). Checks (all four groups pass):
  contiguous in admin.gpkg (district polygons within 1 m count as neighbours), ≥ 2 candidates of each type,
  ≥ 10 validation events (2022–2025): R1 29, R2 11, R3 12, R4 13.
- **Decision (instance construction):** demand = the sub-region's cells with the mugla_ref w renormalised to sum to 1
  (no new KDE); candidates and existing facilities = those inside the sub-region; travel matrices, viewsheds, slope and
  vegetation are sliced from the mugla_ref instance, not recomputed; c = coverage of the existing towers inside the
  sub-region; normalisation bounds by the mugla_ref procedure (1,000 random + greedy + existing-anchored where
  defined), computed before any algorithm run. The f2 growth factor g_i is normalised by its mean over the
  instance's cells (the Problem's rule for every instance), so f2 values are comparable only within an instance.
- **Assumption / limitation (independence):** each sub-region is an independent planning unit. Facilities outside it
  are ignored, although in practice a helicopter or engine from a neighbouring district can respond, and towers
  outside it can see its cells. Results describe sub-region plans, not the province-wide network.
- **Decision (resource levels):** K per type = round_half_up(f × mugla_ref K × the sub-region's share of total w),
  f = 0.5 / 1 / 1.5 (low / base / high), at least 1, at most the candidates of the type; equal levels are separated by 1
  (none needed). Count semantics (scenarios.yaml): K is the number of sites of a type in a solution; existing sites
  are ordinary candidates (flagged, not fixed). In mugla_ref K_h 12 = existing helibases, K_t 28 = existing towers and
  K_a 30 is a placeholder, so every K_a derives from that placeholder.
- **Result (feasibility; c not changed, as instructed):** greedy is infeasible on R2_low, R3_low and R3_base. Exact
  enumeration of all K_t-tower subsets shows that **no solution is feasible** there: the best K_t towers cover 0.639
  (R2_low, K_t 3) and 0.512 / 0.686 (R3_low K_t 3, R3_base K_t 6) of w, below c = 0.785 (R2, 8 existing towers) and
  0.748 (R3, 10 existing towers). R3_high is feasible (greedy coverage 0.783 ≥ 0.748) but none of the 1,000 random
  solutions is, so the normalisation rule (≥ 2 feasible reference solutions) fails. Cause: K_t scaled by the share of
  w falls below the existing tower count in R2 and R3 (R3 has 36 % of the towers but 21 % of w). These four instances
  are **blocked** (scenarios.yaml normalisation null + TODO) until Mahmud decides; R2_base has only 4 feasible
  reference solutions (3 random + greedy) and R4_low 11.
- **Finding (Phase 5b, recorded for reporting; checked against the run files):** unseeded, on mugla_ref within
  100,000 evaluations (seeds 10–14), GA and PSO produced no archive point that dominates greedy or is mutually
  non-dominated with it. NSGA-II produced points mutually non-dominated with greedy (lower f2, higher f1) in 4 of 5
  runs, first at 18,500–26,500 evaluations, and in **1 of 5 runs (seed 14) points that dominate greedy**: 17 at
  100,000, largest gains f1 −0.032 min (−0.18 %) and f2 −9.5 min² (−2.3 %), not before ~52,000 evaluations (the first
  checkpoint where its best f1 is below greedy's). So no unseeded run dominated greedy within 50,000 evaluations; the
  Phase 6a brief's wording "no point dominating greedy within 100k" holds for GA and PSO only. Reports must
  distinguish "dominates greedy" from "not dominated by greedy" (Phase 6 metrics record both).
- **Status:** Superseded for the count rule and the blocked instances by 2026-12-09, Phase 6b; the rest stays active.

## 2026-12-09 — Phase 6b: count rule anchored on the existing network (Mahmud)
- **Decision:** the Phase 6a count rule (every K scaled by the sub-region's share of w) produced infeasible
  instances: K_t fell below the existing tower count (R2: 8, R3: 10 towers) while c is the coverage of the whole
  existing tower network of the sub-region. It is replaced by a rule anchored on the existing network, consistent with
  mugla_ref (K_h = existing helibases, K_t = existing towers): base K_h = existing helibases, K_t = existing towers,
  K_a = round_half_up(30 × share of total w); low K_h, K_a = round_half_up(0.5 × base), at least 1, K_t = existing;
  high K_h, K_a = round_half_up(1.5 × base), K_t = round_half_up(1.5 × existing towers); at most the candidates of the
  type; levels whose factors differ but round to the same K are separated by 1 (not needed). For K_a the factor
  multiplies the unrounded base 30 × share (Mahmud, 2026-12-09: the literal "0.5 × rounded base" would give R1 5/14
  and R2 4/11 engines at low/high instead of 4/13 and 3/10); the designed equality of K_t at low and base is not
  separated. Counts (K_h/K_a/K_t, low / base / high): R1 1/4/3, 2/9/3, 3/13/5; R2 2/3/8, 3/7/8, 5/10/12; R3 2/3/10,
  3/6/10, 5/9/15; R4 2/4/7, 4/8/7, 6/12/11. The base levels add up to mugla_ref's 12/30/28. c is unchanged.
- **Meaning of the levels:** low = cut in helibases and engines; base = relocation at the size of the existing
  network; high = expansion. Towers never fall below the existing count, because c is defined by the existing network.
- **Assumption:** engine counts are still derived from mugla_ref's placeholder K_a = 30 (no OGM data yet); this is a
  stated assumption of the study.
- **Decision (normalisation reference set, all 12 instances):** 1,000 uniform random solutions (seed 0, feasible
  ones kept) + 1,000 random solutions whose tower part is the existing towers (plus random extra towers when
  K_t > existing; helibase and engine parts uniform; seed 1) + greedy + the existing layout where defined. Reason:
  uniform random solutions are rarely feasible when K_t equals the existing tower count (R1 23/1000, R3 0/1000).
  These evaluations are preprocessing and count toward no algorithm's budget. At the low and base levels (K_t =
  existing) the tower-anchored solutions all use exactly the existing towers, so apart from the uniform ones the
  feasible reference set varies only helibases and engines.
- **Decision (existing layout):** existing helibases and towers fixed, greedy chooses the rest; defined where
  K_h ≥ existing helibases and K_t ≥ existing towers, i.e. at the base and high levels (8 instances), not at low.
- **Decision (numerical tolerance of the tower constraint):** a selection that sees exactly the cells of the existing
  network has coverage equal to c, but the two sums differ by ~1e-16 (summation order), which made the existing
  layout "infeasible" on R1_base and R2_base and all 1,000 tower-anchored solutions on R1. A shortfall of at most
  1e-12 now counts as g = 0 (`wfo.model.problem.COVERAGE_ATOL`). The Phase 5 normalisation bounds recompute unchanged.
- **Decision:** α = 0.05, two-sided, for Mann–Whitney U with Holm (within each instance over the 3 pairs) and for
  Nemenyi (Friedman / Nemenyi on the main arm only).
- **Result (gates, all passed before any Phase 6 run):** greedy feasible on all 12 instances, existing layout
  feasible on all 8 where defined, 1,001–1,998 feasible reference solutions per instance (≥ 500), finite bounds with
  nadir > ideal in both objectives, 389 tests pass (phase6b_summary.json gates).
- **Status:** Active.

## 2026-12-09 — Phase 6c: pre-registration and Phase 6b descriptive results (Mahmud)
Written to `configs/phase6.yaml` (arms `nsga2_uniform_w`, `scale`, `scale_existing`; section `phase6c`) and here
before any Phase 6c computation.
- **Phase 6b results (descriptive until Phase 7):** by median archive HV the order is NSGA-II > GA > PSO > random
  search on all 12 instances; NSGA-II's archive contains points dominating greedy in all 20 runs on 11 instances and
  in 15 of 20 on R3_base; seeding NSGA-II with greedy's selection gives no HV gain (median HV −0.010 … +0.004 vs
  unseeded). No test has been run on these results.
- **Scale finding:** on mugla_ref (province scale, Phase 5b) greedy was hard to beat; on the sub-regions it is beaten
  routinely. This contrast is treated as a finding about scale and is reported through the descriptive scale case
  below, not through a test.
- **Existing layout (reporting rules):** its gains are in-sample (training w) and conditional on the model. Reports
  must not compare the existing layout's single-point HV with archive HV, and must state that existing sites may
  reflect constraints the model does not include (airports, water access, land ownership, service beyond the
  sub-region) and that sub-regions are treated as independent.
- **Wall times:** wall times of parallel runs are not reported (they vary ~10× with load from the other workers);
  only the sequential timing below is.
- **Validation design (pre-registered):**
  - Events: the 2022–2025 FIRMS events (split `val`, never used in w). A sub-region's events are those whose point
    lies in one of its districts' OSM polygons (as in the Phase 6a checks); for mugla_ref, those in the province
    polygon. Each event is mapped to the grid lattice cell containing its point (the Phase 2b rule for the test
    events) and used if that cell is a demand cell of the instance; otherwise it is excluded and counted by reason
    (outside the grid, non-demand cell, demand cell of another sub-region).
  - Solution per run: primary = the minimum-f1 point of the run's final archive (ties: lower f2); secondary = the
    minimum-f2 point (ties: lower f1). Greedy and the existing layout are evaluated as they are.
  - Metrics per solution, unweighted (each event counts once): mean and median response time t at the event cells,
    share of events with t ≤ 15 min (`model.coverage_threshold_min`), mean A(t) = mean (g_i t_i)².
  - Comparisons: per instance, each arm's 20 selected solutions vs greedy and vs the existing layout, descriptive
    (median and IQR over seeds). Event-level paired comparison at the base level: per event, t under the NSGA-II
    median-run solution (main arm) vs the existing layout; median run = the run whose primary solution has the median
    validation mean t, with 20 runs the lower median (10th in ascending order, ties by lower seed); Wilcoxon
    signed-rank, two-sided, α = 0.05, zero differences dropped (`zero_method="wilcox"`, n with and without zeros
    reported), pooled over the 4 base instances and per instance. The per-instance n is small (tens of events).
- **Uniform-w control (pre-registered):** on all 12 instances, NSGA-II with w replaced by uniform weights 1/N on the
  instance's demand cells, B = 50,000, seeds 400–419. w is replaced everywhere it enters (f1, f2, f2_alt and the
  tower coverage, so c = the existing towers' coverage under uniform w; the definition of c is unchanged), so the
  control uses no fire history at all. Normalisation bounds are recomputed for the uniform-w objectives with the
  Phase 6b reference-set procedure (1,000 uniform + 1,000 tower-anchored random solutions + greedy + existing layout
  where defined, same seeds) and fixed before any uniform-w run; scenarios `<instance>_uw`. Its primary solutions
  are evaluated on the same validation events; per instance Mann–Whitney U (two-sided) on validation mean t, 20 vs
  20 seeds against the main arm's NSGA-II, Holm across the 12 instances, α = 0.05; effect size A12 = P(t_risk >
  t_uniform) + 0.5·P(=). This tests whether the fire-history weights generalise to later fires.
- **Scale case mugla_ref (descriptive only):** GA, PSO, NSGA-II and random search, B = 50,000, seeds 300–319, plus
  greedy and the existing layout; Phase 6b sanity columns and the validation metrics on all 2022–2025 events in the
  province. mugla_ref was used to set B, so it enters no test and is labelled descriptive everywhere. Its
  normalisation bounds stay those of Phase 5 (1,000 random + greedy + existing, 101 feasible), so its HV is
  comparable only within mugla_ref.
- **Sequential timing:** one worker, nothing else running: GA, PSO, NSGA-II, random search and greedy on R1_low,
  R4_high and mugla_ref, seeds 500–502 (timing only, not used elsewhere); median wall time per run and the machine
  (CPU, cores, RAM, Python, numpy).
- **Status:** Active.

## 2026-12-10 — Phase 6c: results and implementation notes (design as pre-registered 2026-12-09)
- **Implementation:** arms in `phase6.yaml` may carry their own `instances` and `seeds` (null = the Phase 6 ones);
  `make_all` runs greedy on every instance of the design (uniform-w scenarios and mugla_ref included). The Phase 6b
  commands (`phase6b run`, `phase6b report`) stay restricted to the Phase 6b arms, and `phase6b_sanity.csv` regenerates
  byte-identical. Validation uses `Problem.cell_response` (per-cell t and A(t) of one complete selection; counted, not
  passed to the observers).
- **Uniform-w instances:** `<R>_uw.npz` = the sub-region instance with w = 1/N; c under uniform w: R1 0.506 (risk-w
  0.517), R2 0.766 (0.786), R3 0.742 (0.748), R4 0.530 (0.511). All gates pass (greedy feasible, existing layout
  feasible where defined, 1,008–1,995 feasible reference solutions, finite non-degenerate bounds); bounds written to
  scenarios.yaml before any uniform-w run.
- **Validation events:** 65 events of 2022–2025 lie in the province; each lies in exactly one sub-region (R1 29, R2 11,
  R3 12, R4 13). Used (cell is a demand cell of the instance): R1 24, R2 10, R3 12, R4 10, province 56. Excluded:
  outside the grid R1 1, R4 1 (province 2); non-demand cell R1 4, R2 1, R4 2 (province 7); demand cell of another
  sub-region: none. The 30 validation events outside the province (15 km FIRMS buffer) are not used.
- **Result (event-level paired test, base level, NSGA-II median run vs existing layout, Wilcoxon, α = 0.05):** pooled
  n = 56 events (45 non-zero), NSGA-II faster at 32, existing faster at 13, median difference −0.81 min, mean −2.73
  min, p = 0.00042. Per instance (n small): R1_base n 24, p = 0.012; R2_base n 10 (5 non-zero), p = 0.19; R3_base n 12
  (8 non-zero), p = 0.44; R4_base n 10, p = 0.049.
- **Result (uniform-w control):** the risk-weighted NSGA-II has a lower validation mean t than the uniform-w control on
  all 12 instances (median differences 0.00–2.87 min; A12 0.00–0.32), Holm-adjusted p ≤ 0.0084 everywhere. **Reading
  of this test:** the 20 seeds vary only the optimiser; the validation events are fixed. Most arms reach the same
  min-f1 solution in most seeds (IQR 0 on many instances), so the p-values say that the difference is consistent
  across runs, not that it would hold for another sample of fires. The event samples are small (10–24 per
  sub-region). Reports must state this; an event-level comparison (e.g. bootstrap over events) would address the
  sampling of fires and is not part of the pre-registered design (to decide in Phase 7).
- **Result (existing layout, base and high instances, `phase6c_existing.csv`; difference = method − existing):**
  in-sample (training w), the median best f1 of GA and NSGA-II and greedy's f1 are below the existing layout's on all
  8 instances (NSGA-II −0.8 … −14.9 %), PSO on 7 (R3_high +0.4 %); median best f2 of all three main algorithms is lower
  on all 8 (NSGA-II −4.7 … −25.7 %), greedy's f2 on 7 (R1_base +3.7 %). On the validation mean t (min-f1 solutions)
  GA is lower on all 8 (−0.2 … −16.1 %), NSGA-II and PSO on 7 (R3_high +1.6 % / +1.5 %), greedy on 7 (R1_high
  +0.6 %). These are in-sample or model-conditional comparisons (reporting rules: decisions.md 2026-12-09, Phase 6c).
- **Result (scale case mugla_ref, descriptive only):** median HV NSGA-II 1.219 > greedy 1.210 > GA 1.149 > PSO 1.036 >
  random 0.794 > existing layout 0.767; NSGA-II archives dominate greedy in 3 of 20 runs and contain points mutually
  non-dominated with it in 19 of 20; GA 0 / 1, PSO 0 / 0. On the 56 province validation events greedy has the lowest
  mean t (17.43 min; NSGA-II median 18.09, GA 18.37, PSO 18.74, random 19.92, existing layout 20.81).
- **Result (sequential timing, one worker, nothing else running; i7-13620H, 10 cores / 16 threads, 31.8 GB RAM,
  Python 3.11.18, numpy 2.4.6, MKL BLAS at its default 10 threads):** median wall time per run (B = 50,000) R1_low GA
  4.0 s, PSO 1.5 s, NSGA-II 5.3 s, random 1.1 s, greedy < 0.01 s; R4_high 5.2 / 2.4 / 6.8 / 2.4 / 0.02 s; mugla_ref
  18.0 / 12.8 / 23.8 / 15.3 / 0.31 s. Parallel wall times (Phase 6b) were up to ~15× longer and are not reported.
- **Status:** Active.

## 2026-12-10 — Phase 6d: Phase 7 post hoc analyses and sensitivity design (Mahmud; recorded before any Phase 6d computation)
- **Decision (post hoc, recorded before any new result; `phase6.yaml` phase7_post_hoc):** Phase 6c showed that the
  20 seeds of an arm reach few distinct outcomes: NSGA-II's min-f1 solutions give 2–8 distinct validation mean t values
  per instance (uniform-w control 1–10; 2–20 distinct selections, which often differ only away from the event cells).
  Seed-level tests therefore treat optimiser repetitions as independent samples (pseudo-replication) and say nothing
  about other samples of fires. Phase 7 adds, **labelled as post hoc**: (a) event-level paired comparisons of the
  median-run solutions (Phase 6c rule) for risk-w NSGA-II vs uniform-w NSGA-II, risk-w greedy vs uniform-w greedy,
  NSGA-II vs the existing layout and greedy vs the existing layout: Wilcoxon signed-rank (two-sided, zeros dropped) per
  instance and pooled over the 4 base instances; (b) a bootstrap over validation events (10,000 resamples, events
  resampled within each sub-region, percentile 95 % CI) of the difference in mean validation t for the same pairs, per
  instance and pooled. The bootstrap seed is not set yet (null + TODO, Phase 7). The seed-level Mann–Whitney results
  stay in the report and are described as consistency across optimiser runs.
- **Sensitivity design (pre-registered; `phase6.yaml` phase6d):** the 4 base instances; GA, PSO, NSGA-II and random
  search with 10 seeds (600–609, not used before; the loader checks disjointness), B = 50,000, tuned settings, the
  Phase 6 snapshots; greedy; existing layout. Each scenario changes one parameter of the main setting and keeps
  everything else: K per instance, candidates and existing sites, validation events and their mapping. c keeps its
  definition (coverage of the existing towers) and is recomputed under the scenario's w. Normalisation bounds per
  scenario and instance by the Phase 6b procedure (1,000 uniform + 1,000 tower-anchored random solutions + greedy +
  existing layout; the Phase 6b gates must pass, otherwise the scenario-instance is reported and not run). Validation
  metrics are computed under the scenario's own model (t, A(t), threshold); the median run is the lower median of 10
  (5th by validation mean t, ties by lower seed).
- **Scenarios, from decisions.md and the configs** (class in brackets):
  - helicopter speed 225 km/h (2026-12-05, Phase 3; `resources.yaml`) [matrices: T_h = setup + distance / speed
    recomputed from the instance coordinates];
  - engine road speeds at the "good" and "poor" columns of the speed table (60/50/30 and 40/30/20 km/h for asphalt /
    gravel / forest road; 2026-12-05, Phase 3) [rebuild of T_a on the cached road network, same graph and
    candidates; ~3 s in Phase 3];
  - no slope cap in A(t) (2026-12-05, Phase 4; `slope_cap_sensitivity: [null]`) [rerun];
  - KDE bandwidth h = 3 and 8 km; background share ε = 0.25; the earlier weighted form w = 0.5·density_n +
    0.25·slope_n + 0.25·veg_n; detection-based density (`density.unit: detections`) (all 2026-12-05, Phase 2)
    [weights: w recomputed on the same grid from the same training events / detections, then sliced and
    renormalised per sub-region as in Phase 6a];
  - δ_none = 5 and 15 min (2026-12-05, Phase 3) [rerun];
  - T = 20 min (2026-12-05, Phase 3) [re-evaluation only: f1, f2 and the archives do not change, so rankings, HV,
    gains, Jaccard and regret equal the main ones by construction; f2_alt and the validation share within T are
    recomputed for the main runs];
  - grid 2 km (`region.yaml`) [rebuild of grid, candidates and instances; **not run**, cost estimate only, waiting
    for Mahmud's decision].
- **Differences from the brief's description (decisions.md followed):** (1) "slope cap changed (and no cap)": only
  "no cap" is defined; no other cap value is run. (2) Engine speeds: the lower/upper values are the "poor"/"good"
  columns, i.e. −20/−25/−20 % and +20/+25/+20 % per road class (the roadmap's "±20 %" is approximate). (3) The
  earlier w form keeps the main density (events, h = 5 km); when it was the baseline it used h = 2 km — only the
  form changes here. (4) Detection-based density is a Phase 6 sensitivity variant in decisions.md (2026-12-05) but
  not in the brief's list; it is included. (5) For h = 3 and 8 km only the KDE bandwidth changes: the FIRMS buffer
  (15 km), grid lattice and events stay as built (the 3·h buffer rule would give 9 and 24 km; at 8 km the 15 km
  buffer is < 3·h, so border cells may be biased low — limitation).
- **Not defined in the project documents, so not run (listed, not guessed):** another slope-cap value; a lower
  helicopter speed (roadmap "±20 %"; only 225 km/h is defined); risk weights a, b, c other than the earlier form
  (roadmap); other vegetation scores per class (`risk.yaml` says "tested in the Phase 6 sensitivity analysis" but
  gives no alternative); another slope coefficient of A(t) (roadmap "A(t) parameter").
- **Outputs (descriptive, no tests):** per scenario and instance: median HV per arm and the ranking of GA, PSO,
  NSGA-II and random search; Kendall's τ-b against the main ranking (Phase 6b medians on the same instance) and the
  number of scenario-instance pairs where NSGA-II ranks first; in-sample (f1, f2) and validation (mean t) gains of
  greedy and of the NSGA-II median-run min-f1 solution over the existing layout (min and %); Jaccard similarity per
  resource type between the main NSGA-II median-run min-f1 solution (Phase 6c) and the scenario's; regret = the main
  median-run solution evaluated under the scenario's model, f1 and validation mean t relative to the scenario's own
  median-run solution (%, with its feasibility under the scenario's constraint).
- **Status:** Active.

## 2026-12-10 — Phase 6d: sensitivity results (descriptive, no tests) and implementation notes
- **Reproduction first.** Before any scenario was built, `phase6d prepare` recomputed w (training events, h = 5 km,
  ε = 0.5), T_h (148 km/h) and T_a (medium road speeds, cached OSM graph) with the main settings: all three equal the
  mugla_ref arrays exactly (max |difference| 0). Changed inputs are recomputed at province level the same way and
  sliced into the 4 base sub-regions by cell and candidate id (w renormalised per sub-region); c is recomputed as
  the existing towers' coverage under the scenario's w (changes only in the w scenarios). All 44 scenario-instances
  pass the Phase 6b gates (1,002–1,660 feasible reference solutions). Bounds per scenario-instance were fixed in
  `prepare`, before any run.
- **Runs:** 11 scenarios × 4 instances × (4 algorithms × 10 seeds 600–609 + greedy + existing layout) = 1,848 runs,
  B = 50,000, tuned settings, all complete. threshold_20 re-evaluates the main Phase 6 runs (no new runs). grid 2 km
  not run (cost estimate in `phase6d_summary.json` → prepare.grid_2km_estimate; decision pending).
- **The "main" reference row** uses the Phase 6 runs (20 seeds 100–119); the scenarios use 10 seeds. The main
  median-run seeds reproduce Phase 6c (R1 111, R2 104, R3 112, R4 119).
- **Results (descriptive):**
  - Algorithm ranking by median archive HV is NSGA-II > GA > PSO > random search in all 48 scenario-instance pairs
    (Kendall's τ-b = 1 against the main ranking in 48/48; NSGA-II first in 48/48). Margins of NSGA-II over GA are
    0.005–0.042 in HV.
  - In-sample, greedy and the NSGA-II median-run min-f1 solution have lower f1 than the existing layout in all 48
    pairs (NSGA-II 3.3–18.7 %, median 6.4 %; greedy 0.5–18.3 %, median 5.2 %).
  - On the validation events (mean t, unweighted), greedy is faster than the existing layout in 48/48 pairs
    (0.6–19.7 %, median 9.9 %) and the NSGA-II solution in 47/48 (−0.6 to 20.2 %, median 12.9 %); the exception is
    the earlier weighted w form on R3_base (−0.6 %, i.e. 0.1 min slower). The gains are smallest under the
    detection-based density (NSGA-II 0.6–4.0 % on R1–R3) and δ_none = 5 min (1.9–11.0 %) and largest under
    δ_none = 15 min (10.6–20.2 %): a larger penalty for cells without tower coverage widens the gap to the existing
    layout. NSGA-II is faster than greedy on the validation events in 36/48 pairs.
  - Solution stability (Jaccard, main NSGA-II median-run solution vs the scenario's): median 1.0 for helibases and
    towers and 0.56 for engines; the w-form and detection-density scenarios change the most (mean Jaccard over
    types 0.46 and 0.53), the travel-time and δ scenarios the least (0.75–0.84).
  - Regret of the main solution under each scenario's model: in-sample f1 −0.7 to +5.7 % (largest under
    detection-based density on R2, 5.7 %); validation mean t −14.2 to +4.7 %. The main solution stays feasible
    under every scenario's tower constraint. Negative values occur because the scenario's median run is chosen by
    validation mean t, not by f1; under the weighted form and the detection-based density the main solution is
    faster on the validation events than the scenario's own (−2.7 to −14.2 %), consistent with the Phase 2b
    calibration that selected the event-based density_background w.
  - T = 20 min changes only the threshold metrics: the share of validation events reached within T improves over
    the existing layout by 0–33 percentage points.
- **Reading.** These are one-at-a-time changes on the 4 base instances, 10 seeds each, with no tests; they show the
  direction and size of the changes, not significance. The validation events are the same 56 (R1 24, R2 10, R3 12,
  R4 10) in every scenario.
- **Status:** Active.

## 2026-12-12 — Phase 7: grid 2 km left out; analysis details fixed before computing (Mahmud; details recorded before any Phase 7 computation)
- **Grid 2 km is left out of Phase 6d.** Reason: code cost (a config-directory variant of the Phase 2, 3 and 6
  builders), and at 2 km the helibase candidate cells and the mapping of validation events to cells change, so the
  pre-registered comparisons (same candidates, same event mapping, Jaccard and regret against the main solution)
  would not hold. Reported as a limitation (the results are for the 1 km grid only).
- **Bootstrap seed = 0** (`phase6.yaml` phase7_post_hoc.bootstrap.seed; was a TODO). Arbitrary, as the Phase 2b
  bootstrap seed; fixed here before any Phase 7 computation. Each (pair, instance or pool) draws its own stream
  `SeedSequence([0, pair index, instance index])` (pool index = 12), and all metrics of it (mean t, shares within 15
  and 20 min, and both solutions' own means) use the same resampled events. The per-solution CIs shown in figure F6
  use `SeedSequence([0, 4 + solution index, instance index])`. Results therefore do not depend on the order of
  computation. (Wording made exact on 2026-12-12, still before any Phase 7 computation.)
- **Main comparison (pre-registered, phase6.yaml statistics):** scipy `mannwhitneyu` (two-sided, method "auto",
  continuity correction) on the 20 final archive HVs per algorithm; A12(X, Y) = P(X > Y) + 0.5 P(X = Y) with X the
  first algorithm of the pair (GA–PSO, GA–NSGA-II, PSO–NSGA-II); Holm over the 3 pairs within each instance.
  Friedman on the 12 × 3 table of median HV (rank 1 = highest HV, ties averaged); Nemenyi critical difference
  CD = q_α √(k(k+1)/(6N)) with q_α = studentized range quantile(1 − α; k, ∞)/√2 (Demšar 2006), k = 3, N = 12,
  α = 0.05; a pair differs if its mean-rank difference exceeds CD.
- **Secondary (pre-registered):** greedy-seeded vs unseeded NSGA-II, the same test on final HV per instance,
  A12(seeded, unseeded), Holm over the 12 instances.
- **Exploratory:** median HV and ranking at the 10k, 25k and 50k archive snapshots; no tests.
- **Post hoc validation analyses** (decided 2026-12-10, Phase 6d item 1; the Phase 7 brief dates it 2026-12-09):
  median-run min-f1 solutions (Phase 6c rule) and greedy / the existing layout as they are; per-event difference
  t(a) − t(b). Per instance wherever the pair is defined (risk vs uniform: 12 instances; vs existing: the 8 base
  and high instances): Wilcoxon signed-rank (two-sided, zero_method "wilcox"; no test when every difference is 0) and
  the bootstrap (10,000 resamples of the sub-region's events with replacement, percentile 95 % CI of the difference
  in mean t); Holm across the instances within each pair. Pooled only over the 4 base instances: Wilcoxon on the 56
  pooled differences; bootstrap resampling events within each sub-region, statistic = difference in the mean over
  all pooled events (each event once). Levels of the same sub-region share their events and are never pooled.
  Secondary: the same bootstrap for the difference in the share of events reached within 15 and within 20 min.
- **Pre-registered vs post hoc labels:** the Phase 6c event-level Wilcoxon of NSGA-II vs the existing layout at the
  base level (per instance and pooled) was pre-registered (Phase 6c) and keeps that label; its Holm adjustment, the
  high-level instances, the bootstrap and the other three pairs are post hoc. The Phase 6c seed-level Mann–Whitney
  tests (risk-w vs uniform-w NSGA-II) stay in the tables, described as consistency across optimiser runs.
- **Status:** Active.

## 2026-12-12 — Phase 7: results and implementation notes (design as recorded above)
- **Results** (details and sources in `results/summary.md` and `results/tables/`):
  - [pre-registered] Main comparison: all 36 per-instance pairs significant after Holm; NSGA-II > GA > PSO on every
    instance (A12 GA–PSO 0.90–1.00, GA–NSGA-II 0.0025–0.11, PSO–NSGA-II 0–0.026); Friedman χ² = 24.0,
    p = 6.1e-06, mean ranks 1/2/3, Nemenyi CD 0.957, every pair differs.
  - [pre-registered] Greedy-seeded NSGA-II: lower HV than unseeded on 5 of 12 instances after Holm (A12 0.05–0.24),
    no difference on 7.
  - [post hoc] Event-level, pooled over the 4 base instances (n = 56): risk-w vs uniform-w NSGA-II −1.61 min
    [−2.71, −0.53], p = 0.025; risk-w vs uniform-w greedy −1.54 [−2.75, −0.40], p = 0.042; NSGA-II vs existing
    −2.73 [−4.05, −1.46], p = 0.00042 (pre-registered Wilcoxon); greedy vs existing −2.24 [−3.58, −0.89],
    p = 0.0021. No per-instance test survives Holm in any pair (n = 10–24), unlike the seed-level Mann–Whitney tests
    of Phase 6c, which are reported as consistency across optimiser runs.
  - [exploratory] The ranking NSGA-II > GA > PSO > random search holds at 10k, 25k and 50k evaluations on all 12
    instances.
- **Environment file:** `environment.yml` is now the exact environment of the results (`conda env export --no-builds`,
  Phase 7 brief item 9) with three edits so it can be created from the repo root: channel `defaults` → `nodefaults`,
  the local package `wfo==0.1.0` → `-e .`, the machine-specific `prefix:` line removed. It pins Windows x64 packages
  (ucrt, vc14_runtime, mkl). The previous unpinned conda-forge specification is kept as `environment-min.yml`
  (portable fallback). Finding: scipy 1.17.1 and pyarrow 26.0.1 are installed from PyPI in the `wildfire` env (conda
  list channel pypi), contrary to the conda-forge-only rule; the export records this faithfully. Not changed
  (results were computed with these builds); recreating the env from environment-min.yml would restore conda-forge
  builds.
- **Rebuild command:** `python -m wfo.experiments.make_all --report` runs the report steps of Phase 6b, 6c, 6d and 7
  (~2 min) and regenerates every table and figure from the run files; the Phase 6b–6d CSVs and figures regenerate
  byte-identical. `results/summary.md` is written by hand from these outputs, not generated.
- **Figures:** one palette and method order (GA blue, PSO orange, NSGA-II aqua, random search grey; greedy, existing
  layout, uniform-w and seeded NSGA-II with their own markers); F1 uses neutral greys for the sub-regions so no
  colour means both a sub-region and an algorithm. F7 reuses the Phase 6c maps (facility colours by type).
- **Status:** Active.

## 2026-12-14 — External review: additions and open questions (Nurseli; branch inceleme-duzeltmeleri)
Everything in this entry was decided after every Phase 6–7 result was known: **post hoc (review)**. Nothing here
changes the model, a config value, a pre-registered analysis or an existing run file. Full review: `docs/review.md`.
- **Added (code):** `wfo.algorithms.local_search` (greedy + same-type swap local search, Teitz & Bart 1968; equal-budget
  multi-start variant), `wfo.algorithms.milp` (exact f1 optimum with HiGHS via `scipy.optimize.milp`, no new
  dependency), `wfo.experiments.review` (commands `friedman`, `baselines`, `synthetic`), `tests/test_review.py`
  (MILP = brute force on `synthetic_tiny`, swap result is a local optimum, budgets exact).
- **Added (outputs):** `results/review/X1_friedman_subregion_blocks` (Friedman–Nemenyi with the 4 sub-regions as
  blocks), `results/review/X3_synthetic_medium_f1_gap` (synthetic illustration), `results/review/review_summary.json`.
  `results/review/X2_f1_optimality_gap` (computed 2026-12-14 from the released instance files, after checking that
  greedy reproduces the Phase 6 greedy f1 exactly on all 12 instances): exact f1 optimum on every instance in
  79–182 s (solver restricted to one core, Intel i7-13620H); NSGA-II median gap 0.00–0.13 %, GA 0.24–0.77 %, PSO
  0.85–2.39 %; equal-budget multi-start swap 0.00–0.08 % (results/summary.md §7).
- **Clarified:** `results/summary.md` §5 (the pooled NSGA-II vs existing Wilcoxon is pre-registered, its CI post hoc);
  source notes in `configs/scenarios.yaml` comments (10 min OGM target, 2 min statement, 2008 plan not found; values
  unchanged); `docs/literature.md` §9 (missing references, Zenodo inventory is not an OGM product).
- **Open for Mahmud (not decided here):** (1) how to report X2 in the paper (f1 is solvable exactly at sub-region size); (2) whether the comparison section adds
  single-objective f1 runs or multi-objective competitors (MOEA/D, SMS-EMOA) at equal settings; (3) whether to use
  the real Muğla asset counts (Governor, 2026-07-20: 36 towers, 93 engines) for K_a and the existing layout;
  (4) whether to report T4 with 4 blocks (X1) next to the pre-registered 12-block version; (5) inform the instructor
  of the ★ deviations before the course report is submitted (2026-12-09 entry chose not to).
- **Environment note:** with numpy 2.5.3 (review machine) `tests/test_baselines.py::test_greedy_matches_step_by_step_brute_force`
  fails on a near-tie between helibases 0 and 2 on `synthetic_tiny`; with the pinned numpy 2.4.6 it is expected to pass.
- **Corrected 2026-12-19** (entry below; `results/review/review_check.md`): output paths moved from `results/tables/`
  and `results/summary/` to `results/review/`; the NSGA-II gap was computed on the greedy-seeded arm (0.00–0.28 %)
  and is 0.00–0.13 % on the main arm; the MILP times (65–167 s on the review machine) are 79–182 s on one core of
  an Intel i7-13620H. With numpy 2.4.6 the full test suite passes.
- **Status:** Proposed; Mahmud to accept, change or reject.

## 2026-12-19 — Greedy tie-breaking made deterministic; R2_high_uw recomputed (Mahmud's decision)
- **Change:** greedy (`wfo.algorithms.baselines.greedy`, also used for the engines of the existing layout) now treats
  candidates whose f1 after addition lies within `np.isclose(rtol = 1e-12, atol = 1e-12)` of the step's minimum as
  tied and adds the one with the lowest index (helibase, engine, tower order). Before, the exact minimum won and only
  bit-identical values went to the lowest index, so float noise (~2e-16 relative) could decide a step.
- **Check** (`results/summary/greedy_tie_check.md`, before/after CSVs): 73 instances (12 sub-region instances,
  12 uniform-w twins, mugla_ref, 48 Phase 6d scenario instances), 138 greedy and existing-layout constructions. The old
  code met 9 near-ties (relative gap ≤ 1e-9), all on uniform-w instances: 3 exact, 6 at ~2e-16. Selections are
  unchanged everywhere except greedy on R2_high_uw: one tower (12 → 5) and the later steps, f1 16.996284 → 16.937123,
  f2 394.6785 → 388.4248, coverage 0.9297 → 0.9371 (c = 0.7658). Greedy is feasible (coverage ≥ c) on all 73
  instances, before and after.
- **Recomputed** (only what depends on greedy on R2_high_uw):
  - `configs/scenarios.yaml`, R2_high_uw normalisation: same reference-set procedure and seed; the ideal was the old
    greedy point and is now the new one, ideal [16.99628440589025, 394.67845853824576] → [16.937122532430926,
    388.42482541126014]; nadir unchanged [24.416576128005623, 854.3049935219301]; 1,954 feasible references; all
    gates pass. The other 11 uniform-w bounds were rebuilt and are unchanged.
  - `results/summary/phase6c_summary.json`, uniform_instances row R2_high_uw: greedy_f1, greedy_f2, greedy_coverage,
    ideal_f1, ideal_f2.
  - Run files (git-ignored): `results/runs/phase6/greedy/R2_high_uw/greedy.json` rerun; the 20 uniform-w NSGA-II runs
    `results/runs/phase6/nsga2_uniform_w/R2_high_uw/nsga2__seed400..419.json` not rerun: hv, spread,
    best_per_weight and metrics (final and the 10k/25k/50k snapshots) recomputed from the stored archives with the new
    bounds and greedy point, new spec_hash, old values kept under `recomputed_2026_12_19`. NSGA-II's search does not
    depend on the bounds (non-dominated sorting and crowding are invariant to the per-objective affine
    normalisation), so the archives stand. Their convergence logs keep the old bounds (not used by any Phase 6/7
    report). Median HV over the 20 seeds 1.2425 → 1.2185 (range 1.2101–1.2205); the HV of this arm is not in any
    table.
  - `results/summary/phase6c_validation_runs.csv`, the two uniform-w greedy rows of R2_high: in-sample f1/f2 only.
    The validation metrics are unchanged (mean t 16.933947 min, share ≤ 15 min 0.3, mean A(t) 372.857), because the
    changed tower does not change t at the 10 validation event cells. So `phase6c_uniform_w.csv`, the R2_high row of
    the post hoc pair "risk-w greedy vs uniform-w greedy" in T5 and its Holm adjustment over the 8 instances are
    unchanged; no Holm decision changed.
  - `results/tables/T2_settings.csv/.md`: greedy text (all three types together at each step, largest f1 reduction
    among types with remaining quota, ties within 1e-12 to the lowest index, tower constraint checked only at the end,
    no repair: coverage < c is reported as infeasible).
- **Unchanged:** headline and base-instance results, the existing-layout and greedy validation means (21.30 and
  19.05 min), the pooled post hoc results, T3, T4, S2, the greedy-seeded NSGA-II arm, the scale case and every
  figure (PNG byte-identical; PDFs differ only in their creation date and were not committed).
- **Status:** Active.

## 2026-12-19 — Review merged and checked; repository clean-up (Mahmud)
- **Review code merged** into main (branch verify/review-93): `wfo.algorithms.local_search`, `wfo.algorithms.milp`,
  `wfo.experiments.review` (Nurseli, 2026-12-14) and `wfo.experiments.review_check` (the check of the review against
  the paper draft and the 93-engine analysis; settings `configs/review.yaml`). The review's docs (`docs/review.md`,
  the 2026-12-14 entry above, `docs/literature.md` §9, `results/summary.md` §7) were taken from
  inceleme-duzeltmeleri unchanged (commit authored by Nurseli) and then corrected; that branch's result files were
  not taken, all review outputs were regenerated under `results/review/`.
- **Fix:** `review._sanity` keyed `results/summary/phase6b_sanity.csv` by (instance, algorithm), so the NSGA-II
  greedy-seeded arm overwrote the main arm. Rows are now keyed by (instance, algorithm, arm) and GA, PSO and NSGA-II
  are read from the main arm. Rerun of `review friedman`, `review baselines` and `review synthetic` on one core of an
  Intel i7-13620H: NSGA-II f1 gap to the MILP optimum 0.00 / 0.07 / 0.13 % (min / median / max, max on R3_high);
  every other X2 number as in the review; MILP 80–179 s per instance in this run (79–182 s in the check run,
  `results/review/X_exact_gaps.csv`). X1 is identical to the review's; X3's GA, PSO and NSGA-II values differ from
  the review machine's (numpy 2.5.3 there, 2.4.6 here).
- **Check of the paper draft** (`results/review/review_check.md`): 32 of 38 numbers match. Corrected: NSGA-II gap
  (above); MILP time 79–182 s, solver restricted to one core; 93-engine bootstrap CIs (−4.02; −1.50) with 30 and
  (−3.38; −0.77) with 93 engines (T5 procedure); a(30) − a(93) = 0.92 min.
- **Not merged:** nurselibagcik-patch-1 (d8d47bd, "Revise proposal.md with research question details") only replaces
  a blank line in `docs/proposal.md` §1 with the text "dfffffrfff"; kept as the tag archive/nurselibagcik-patch-1.
- **Clean-up:** `docs/progress.md` removed (lasting content in the next entry); local tool-configuration
  files removed from the repository and its history; tool references removed from `docs/roadmap.md` and this log; empty placeholder folders (`notebooks/`, `paper/`) and the unused empty package
  `wfo.travel` removed; `wfo.experiments.verify_review` renamed `wfo.experiments.review_check`; README rewritten.
- **History rewritten** (2026-12-19): every commit hash changed; commit hashes cited in this log and in `results/`
  refer to the old history; old → new: `docs/commit_map_2026-12-19.csv` (an empty new hash = commit dropped because
  it only touched removed files).
- **Status:** Active.

## 2026-12-19 — Project notes (moved from docs/progress.md)
`docs/progress.md` was the running state file of Phases 1–7. It was removed in the repository clean-up of
2026-12-19 and its lasting content moved here; the per-phase command list is in `README.md` (Reproduce). Its
per-phase "done" log repeated the dated entries above and was not kept (it stays in the git history).
- **State:** Phases 0–7 are done (Phase 7 on 2026-12-12). Review additions of 2026-12-14 (entry above) and their
  check of 2026-12-19 (`results/review/review_check.md`: 32 of 38 numbers of the paper draft match; the NSGA-II
  f1 gap, the MILP times, the two 93-engine bootstrap CIs and a(30) − a(93) are corrected) are post hoc. Next:
  the course report and the paper from `results/summary.md` (methods must state the ★ deviations).
- **Phase index** (date — main module — entries above):

  | Phase | Date | Module | |
  |---|---|---|---|
  | 1 environment, repo, synthetic instances | 2026-12-04 | `wfo.data.synthetic`, `wfo.check_env` | 2026-12-04 |
  | 2 data and risk grid (2b weight calibration) | 2026-12-04/05 | `wfo.data.*`, `wfo.grid.build` | 2026-12-04, 2026-12-05 |
  | 3 candidates and travel times | 2026-12-05 | `wfo.candidates.build` | 2026-12-05 |
  | 4 problem model, conflict test, baselines | 2026-12-05 | `wfo.experiments.phase4` | 2026-12-05 |
  | 5 algorithms, tuning, budget | 2026-12-07 | `wfo.experiments.phase5` | 2026-12-07 |
  | 5b checks before fixing B | 2026-12-09 | `wfo.experiments.phase5b` | 2026-12-09 |
  | 6a–6d design, main runs, validation, sensitivity | 2026-12-09/10 | `wfo.experiments.phase6a` … `phase6d`, `make_all` | 2026-12-09, 2026-12-10 |
  | 7 tests, paper tables and figures | 2026-12-12 | `wfo.experiments.phase7`, `make_all --report` | 2026-12-12 |
  | review and its check (post hoc) | 2026-12-14/19 | `wfo.experiments.review`, `wfo.experiments.review_check` | 2026-12-14, 2026-12-19 |

- **Left to do:**
  - Replace or extend the existing facilities with the official OGM locations when they arrive, and rebuild
    Phase 3.
  - K_a: every Phase 6 K_a derives from the mugla_ref placeholder 30 (stated assumption; the 93-engine analysis in
    `results/review/` is post hoc).
  - Optional: recreate the env from `environment-min.yml` so scipy and pyarrow come from conda-forge, and check
    that `make_all --report` reproduces the tables.
  - Check the exact Van Wagner (1969) citation before the paper.
  - When available: compare CORINE V20 (Earth Engine) with the official 20u1 GeoTIFF; compare the FIRMS country
    files with the FIRMS archive; add the Kaggle files for the cross-check.
- **Open questions:**
  - Reference sets at the low and base levels: the tower-anchored reference solutions use exactly the existing
    towers (K_t = existing), so the nadir there reflects helibase and engine variation only; HV is still comparable
    within an instance.
  - Engine reach: long off-road legs where OSM maps no road (111 demand cells > 4 km from a road vertex, 65 in
    Köyceğiz) make the nearest-engine time up to 174 min; check OSM track coverage against official forest-road
    data if it can be obtained.
  - Real-instance fronts are narrow: on mugla_ref the NSGA-II fronts span about 1 % of the normalised range, GA and
    PSO never reach greedy within 100,000 evaluations, and NSGA-II beats greedy only after about 25–50k (Phase 5b).
    Phase 6c scale case (20 seeds, B = 50,000): NSGA-II dominates greedy in 3 of 20 runs; greedy (26,966
    evaluations) still has the lowest validation mean t. Reported as a descriptive scale finding.
  - Grid edges: after the Phase 5b check, NSGA-II pop (400) and PSO clamp (0.3) are again at the edge of the values
    tried; swarm 200 with clamp 0.3 was not tried (tuning closed, entry 2026-12-09).
  - Feasibility: only 9.9 % of random solutions meet the tower constraint on mugla_ref (c = existing coverage with
    K_t = existing count).
  - Helibase block 10 km (105 candidates incl. 12 existing) and engine spacing 7 km (296) were chosen to hit the
    target ranges; confirm.
  - ★ deviations (baseline w; statistical tests): not reported to the instructor; treated as accepted and stated
    with reasons in the methods sections (entry 2026-12-09). The review (entry 2026-12-14) suggests informing the
    instructor before the course report is submitted.
- **Status:** Notes.
