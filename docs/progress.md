# Progress

## Current state
**Phase 3 (candidates and travel-time matrices) is done** as of 2026-12-05.
`python -m wfo.candidates.build --config-dir configs` builds `data/processed/mugla_instance.npz` (format v2: 9,822
demand cells × 105 helibase, 296 engine and 128 tower candidates, existing facilities flagged) and
`data/processed/candidates.gpkg` from grid.gpkg, CORINE, the DEM, the OSM road network and OSM/OurAirports facilities;
a `--no-download` rerun reproduces the instance exactly. Phase 2 (risk grid, baseline w) is done. 224 tests pass.
Phase 4 has not been started. Next: Phase 4 (problem model and evaluation on the synthetic instances).

## Done
### Phase 3 — candidates and travel-time matrices — 2026-12-05
- **Command**: `python -m wfo.candidates.build --config-dir configs` (1.5–5 min, mostly viewsheds; roads, facilities and OurAirports
  are downloaded once and cached; `python -m wfo.candidates.roads` fetches the road graph only). Parameters in
  `configs/resources.yaml`, Phase 4 values in `configs/scenarios.yaml`; sources in decisions.md 2026-12-05 (Phase 3).
- **Outputs**: `data/processed/mugla_instance.npz`, `data/processed/candidates.gpkg` (layers heli, engine, tower,
  heli_rules), `results/summary/phase3_summary.json` (all checks below, road km and tag mapping, timings),
  `results/figures/phase3_candidates.png`, `results/figures/phase3_time_ecdf.png`.
- **Candidates**:
  - helibases 105 = 12 existing sites (17 OSM OGM pads + the OurAirports Fethiye heliport, merged within 1 km) + 93
    generated. Rules over 12,424 grid cells (fail alone): settlement 6,819, road 6,935, elevation 3,948, slope 7,195,
    land cover 4,459; cumulative 5,605 → 3,060 → 2,766 → 1,887 → 1,684 eligible → 93 after 10 km block thinning.
  - engines 296 (55,830 eligible asphalt/gravel nodes in the largest strongly connected component, 7 km spacing).
  - towers 128 = 28 existing OSM fire-lookout towers + top 100 of 1,876 DEM peaks near roads.
  - Both reported OBM bases (Milas Denizcik, Marmaris Değirmenyanı) are among the existing helibase sites.
- **Matrices** (no NaN/inf): T_h 9,822 × 105, min/median/p90/max 10.0 / 38.0 / 68.1 / 100.4 min; T_a 9,822 × 296,
  5.2 / 161.5 / 271.4 / 461.4 min; V 128 × 9,822.
- **Nearest candidate** (all candidates open): helicopter median 12.5 min (p90 16.3, max 28.9); engine median
  19.9 min (p90 43.2, max 173.8). Engine time ≤ 15 min: 28.1 % of demand cells (30.8 % of w); ≤ 30 min: 76.5 %
  (80.1 % of w). Helicopter ≤ 15 min: 83.5 % of cells (88.6 % of w).
- **Towers**: 79.6 % of demand weight (77.9 % of cells) is visible from at least one tower candidate; existing towers
  alone 66.5 %, generated alone 54.6 %; a tower sees 403 cells on average.
- **Roads**: 46,974 km in the 15 km buffer (asphalt 22,322, gravel 8,264, forest 16,388); 81 % of the km is classed
  from `highway` only (sparse surface/tracktype tags). Off-road leg to the nearest road vertex: median 390 m, p90
  1.77 km, p99 4.14 km, max 7.57 km.
- **Hand checks** (5 random cells, seed 0, in the summary): T_a rebuilt as setup + route to the entry node + along-edge
  share + off-road leg matches the matrix exactly; road detour factors 1.2–1.7, average network speeds 47–50 km/h.
- **Instance format v2** (existing flags); v1 synthetic files still load through the same `load_instance`.
- **Overpass**: overpass-api.de was down (refused / 502), so the public mail.ru Overpass mirror was used (data_log.md).

### Phase 2 closed — baseline risk weight applied — 2026-12-05
- **Baseline w** (`weights.form: density_background`): w = 0.5·d/Σd + 0.5/N over the N demand cells, d = Gaussian
  KDE (h = 5 km) of training events 2012–2021. Slope and vegetation are no longer in w but stay in grid.gpkg
  (slope_mean, slope_max, veg_score). The old form remains available as `weights.form: weighted` (Phase 6).
- **FIRMS buffer** now 3 × 5 km = 15 km (Mahmud, 2026-12-05); CORINE downloaded again for the larger window
  (pixel-identical on the overlap). 6,997 detections in the buffer → 4,541 after all filters; 414 events
  (319 train, 95 validation); 2021 = 82.0 % of training detections, 15.4 % of training events.
- **Grid**: 12,424 cells (lattice now 181 × 269, so **cell_id values changed**; nothing downstream used them yet),
  9,822 demand cells. Land filter vs OSM district land unchanged (12,424 vs 12,429 km²).
- **w** over demand cells: Σ = 1, min 5.10e-5 (= the 0.5/N floor), median 8.35e-5, p90 1.64e-4, p99 3.65e-4,
  max 5.17e-4, max/mean 5.07 (was 2.33 with the old form).
- **Calibration rerun** on the 15 km-buffer events: the baseline ranks first, gain +0.269 (CI 0.133…0.411), without
  2021 +0.372 (CI 0.184…0.572); same 97 scored test events. Within the province, 9 of 106 test events (8.5 %) are
  outside demand cells (the 19.8 % / 36.2 % figures are dominated by buffer events outside Muğla).
- **Fix**: CORINE reprojection now uses a near-exact transformer (tolerance 1e-6 px); with GDAL's default ~0.1 % of
  pixels depended on the output extent. Tested.
- **Outputs regenerated**: grid.gpkg, firms_*.gpkg/csv, phase2_manifest.json, phase2_risk_map.png (title states the
  formula), risk_calibration.csv/json, phase2b_capture_curves.png.

### Phase 2b — risk-weight calibration (evaluation only) — 2026-12-05
- **Command**: `python -m wfo.grid.calibrate --config-dir configs` (reads grid.gpkg and firms_events.gpkg; the
  candidate grids are in `configs/risk.yaml` → `calibration`). Evaluation only; the numbers below are from the
  6 km-buffer build (commit 9d0c0f0). Mahmud chose the baseline from them (decisions.md 2026-12-05).
- **Setup**: density rebuilt from 136 fit events (start 2012–2017); scored on test events (start 2018–2021) in
  demand cells. Validation years 2022–2025 are never read (the config refuses windows outside 2012–2021; the
  latest event year read is 2021). No fit event chains into the test window.
- **Test events**: 121, of which 24 (19.8 %) lie outside demand cells (16 outside the grid, i.e. in the buffer or
  at sea, and 8 in non-demand cells). Scored: 97 (56 without 2021).
- **Results** (`results/summary/risk_calibration.csv`, `results/figures/phase2b_capture_curves.png`): log-score gain
  over uniform w (95 % bootstrap CI, 1000 resamples), all test events / without 2021:
  - best V1 density only, h = 5 km, ε = 0.5: +0.265 [0.131, 0.409] / +0.368 [0.181, 0.568]; top-10 % capture
    37 % / 39 %; max/mean 7.0. h = 8 km, ε = 0.25 is equivalent (+0.263 / +0.373).
  - best V3 combined, a = 0.75, h = 5 km: +0.169 [0.072, 0.279] / +0.199 [0.057, 0.349]; capture 25 % / 27 %.
  - current baseline (V3 a = 0.5, h = 2 km): −0.021 [−0.099, 0.061] / −0.046 [−0.159, 0.075]; capture 24 % / 27 %;
    max/mean 2.4.
  - best V2 hazard only, (slope_n + veg_n)/2: −0.195 [−0.299, −0.103] / −0.310; capture 10 % / 11 %, i.e. worse than
    uniform in log score and no better in capture.
  - V1 with ε = 0 and small h is heavily penalised (h = 1 km: −22.0), because test events fall where the
    fit-window density is almost zero.
- **Tests**: log score of uniform w = log(1/N); capture rate on a toy grid (including ties); the fit/test split
  never includes years after 2021; candidate weights sum to 1; bootstrap CI covers the gain. 162 tests pass.

### Phase 2 — 2026-12-04/05
(First build with h = 2 km, a 6 km buffer and the weighted w; numbers below are from that build and superseded
by "Phase 2 closed" above.)
- **Commands**: `python -m wfo.data.corine_gee --config-dir configs` (CORINE from Earth Engine, once), then
  `python -m wfo.grid.build --config-dir configs` (OSM, FIRMS and DEM are downloaded and cached under `data/raw/`
  on the first run; `--no-download` uses the cache only, `--refresh` downloads again).
- **Data** (details in docs/data_log.md): OSM province (relation 223136) + 13 districts; FIRMS VIIRS S-NPP country
  files 2012–2025 (605,609 rows, version 2 throughout); CORINE 2018 V20 from Earth Engine (EPSG:3035, native grid);
  6 Copernicus GLO-30 tiles. Kaggle cross-check skipped (no files).
- **Grid**: 12,424 cells of 1 km (land filter; OSM district land 12,429 km²), 9,823 demand cells
  (forest_frac ≥ 0.30). Columns: cell_id, geometry, forest_frac, veg_score, slope_mean, slope_max,
  fire_density, fire_count_train/val (detections), event_count_train/val, is_demand, w, land_frac.
- **FIRMS**: 6,345 detections in the buffer → 4,412 after all filters (train 3,621, validation 791).
  Persistent-detection check: no unflagged static source survives the wildland mask.
- **Events** (decision 2026-12-05): 337 events (257 train, 80 validation). 2021 is 84.0 % of training detections
  but 18.3 % of training events. Fire density = KDE (h = 2 km) of training event points.
- **w** over demand cells: Σ = 1, mean 1.02e-4, min 6.8e-6, median 1.05e-4, p90 1.36e-4, p99 1.66e-4,
  max 2.38e-4 (max/mean 2.33), no zeros.
- **Outputs**: `data/processed/{grid,admin,firms_filtered,firms_events}.gpkg`; committed:
  `results/summary/{firms_filter_counts,firms_events_by_year,firms_largest_events,firms_persistence_check}.csv`,
  `results/summary/phase2_manifest.json` (inputs with checksums, config snapshot, summary) and
  `results/figures/phase2_risk_map.png`.
- **Code**: `wfo.data.{boundary,firms,events,dem,landcover,clc_legend,corine_gee,kaggle,download}`,
  `wfo.grid.{build_grid,risk,build}`, `wfo.viz.maps`; new configs `paths.yaml` and Phase 2 keys in
  `region.yaml`/`risk.yaml`; `earthengine-api` added to environment.yml and check_env.

### Phase 1 — 2026-12-04
- **Repo**: src layout (`pip install -e .` makes `wfo` importable), roadmap §4 folders, project conventions (one-person team, Windows 11, env `wildfire`), README, .gitignore, .gitattributes, docs/data_log.md template. Git repo on `main`, no remote.
- **environment.yml**: conda-forge only (`nodefaults`), only pin `python=3.11`. mealpy also comes from conda-forge, so pip installs only `-e .`. Created on this machine in about 29 min (mostly download). Resolved versions: Python 3.11.18, numpy 2.4.6, pandas 3.1.2, scipy 1.17.1, GDAL 3.12.3 (osgeo = rasterio), PROJ 9.7.1, pyproj 3.7.2, shapely 2.2.0, geopandas 1.2.1, rasterio 1.4.4, osmnx 2.1.2, networkx 3.6.1, pymoo 0.6.2, mealpy 3.0.2, scikit-posthocs 0.17.1, matplotlib 3.11.2, pyarrow 26.0.1, pytest 9.2.0.
- **Configs** (`src/wfo/config.py`, `configs/*.yaml`): YAML is loaded into frozen dataclasses. A missing, unknown or invalid key raises `ConfigError` naming the file and the dotted key. Undecided real-data values are `null` + `TODO(Phase N)`, and `require()` raises when one is used.
- **`python -m wfo.check_env`**: system info, versions of all key packages, GDAL version match (osgeo vs rasterio), PROJ data + PROJ_LIB/PROJ_DATA, EPSG:32635 in pyproj/rasterio/osr, a GeoDataFrame round-trip reprojection, all configs load. Exits 1 on any failure.
- **Instance format** (`src/wfo/model/instance.py`): `Instance` (frozen, read-only arrays) holds w, cell_xy, T_h, T_a, V, heli/engine/tower_xy, and cell/heli/engine/tower_id. `save_instance` / `load_instance` read and write one `.npz` with meta as JSON and `format_version = 1`. Zero candidates of a type are allowed if n_heli + n_engine ≥ 1.
- **Synthetic generator** (`src/wfo/data/synthetic.py`): `small` (14×14 = 196 cells; 8 heli + 15 engine + 7 tower) and `tiny` (4×5 = 20 cells; 3 + 3 + 2), seeded, all parameters in `configs/synthetic.yaml`.
- **Tests** (`pytest -q`, 89 passing): config valid/invalid cases (file + key in the message), instance round trip (including no-tower and one-vehicle-type instances), validation of shapes/dtypes/NaN/inf/negative times/Σw/IDs/meta, rejection of n_heli = n_engine = 0, pickle refusal, generator determinism and shapes, travel-time formulas, CLI, and check_env.
- Also verified: a fresh `git clone` passes all tests, and no numeric literal in `src/` is a model parameter (the remaining ones are unit definitions, midpoints and array dimensions).

## How to reproduce
From the repo root, in an Anaconda PowerShell:
```powershell
conda env create -f environment.yml
conda activate wildfire
python -m wfo.check_env
pytest -q
python -m wfo.data.synthetic --config configs/synthetic.yaml --out data/processed/synthetic_small.npz
python -m wfo.data.synthetic --config configs/synthetic.yaml --instance tiny
# or both at once:  python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all
python -c "from wfo.model.instance import load_instance; print(load_instance('data/processed/synthetic_small.npz').summary())"
# Phase 2 (needs `earthengine authenticate` once for the CORINE download)
python -m wfo.data.corine_gee --config-dir configs
python -m wfo.grid.build --config-dir configs
# Phase 3 (downloads OSM roads/facilities and OurAirports once; --no-download afterwards)
python -m wfo.candidates.build --config-dir configs
```

## Left to do
- Push the repo to GitHub (Mahmud).
- Replace/extend the existing facilities with the official OGM locations when they arrive, and rebuild Phase 3.
- Phase 4: problem class on the synthetic instances. This needs the remaining TODOs in `configs/scenarios.yaml` (A(t), tower coverage; delays and T are set) and `encoding` in `configs/algorithms.yaml`; add the "medium" synthetic instance.
- When available: compare CORINE V20 (Earth Engine) with the official 20u1 GeoTIFF; compare the FIRMS country files with the FIRMS archive; add the Kaggle files for the cross-check.

## Open questions
- **Engine reach**: long off-road legs where OSM maps no road (111 demand cells > 4 km from a road vertex, 65 in
  Köyceğiz) make the nearest-engine time up to 174 min; check OSM track coverage against official forest-road data
  if it can be obtained.
- **Tower candidates cluster** in the high-w west because they are ranked by individual visible weight (brief);
  a coverage-aware pre-selection is an alternative if Phase 5/6 results show redundancy.
- **Helibase block 10 km** (105 candidates incl. 12 existing) and engine spacing 7 km (296) were chosen to hit the
  target ranges (decisions.md); confirm.
- **Report to instructor**: the baseline w deviates from the approved proposal (slope and vegetation removed from
  w; decisions.md 2026-12-05 ★), as do the statistical tests (decisions.md, pending ★).
- **Slope and vegetation** are out of w; Phase 4 may use them in A(t) as a cell-specific growth rate (option in
  decisions.md). Phase 6 sensitivity: h ∈ {3, 8} km, ε = 0.25, and the old weighted form.
- **Synthetic helicopter times barely vary**: on the 14 km `small` grid, T_h ranges only 10.1–14.8 min (the 10 min setup dominates), while T_a ranges 3.2–32.0 min. The planned "medium" instance (~100 km) addresses this in Phase 4.
- The f₁–f₂ conflict test (roadmap §2 item 1) needs the A(t) form. It is due in Phase 4.
- Sub-regions (Milas/Yatağan suggested) are decided in Phase 6; district polygons are in `data/processed/admin.gpkg`.
