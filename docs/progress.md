# Progress

## Current state
**Phase 1 (environment and repo) is complete** as of 2026-12-04. The conda env, package skeleton, config system, environment check, instance format and synthetic generator all exist and are tested (89 tests). Next: Phase 2 (data and risk grid) and/or Phase 4 (problem model on synthetic data). They can run in parallel.

## Done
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
```

## Left to do
- Push the repo to GitHub (Mahmud).
- Phase 2: pick the pilot region and fill the TODOs in `configs/region.yaml` and `configs/risk.yaml`; request the FIRMS archive early, since it is on the critical path (roadmap §6).
- Phase 4: problem class on the synthetic instances. This needs the TODOs in `configs/scenarios.yaml` (detection delays, A(t), coverage threshold, tower coverage) and `encoding` in `configs/algorithms.yaml`.

## Open questions
- **Synthetic helicopter times barely vary**: on the 14 km `small` grid, T_h ranges only 10.1–14.8 min (the 10 min setup dominates), while T_a ranges 3.2–32.0 min. With t_i = δ_i + min(T_h, T_a), engines will dominate and helibase placement will matter little on `small`. This is fine for checking that the code is correct, but it may make algorithm comparisons on synthetic data less informative. Options for Phase 4: a larger grid or cell size for a "medium" instance, or a lower heli setup time. Values are left unchanged for now (accepted 2026-12-04).
- The f₁–f₂ conflict test (roadmap §2 item 1) needs the A(t) form. It is due in Phase 4.
- Pilot region and sub-regions are still open (decisions.md: Milas/Yatağan if Muğla).
