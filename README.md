# wildfire-opt

Multi-objective siting of wildfire response resources (helibases, fire-engine
standby points, lookout towers) on a FIRMS-based risk grid in a Turkish pilot
region. GA, PSO and NSGA-II are compared under equal objective-evaluation
budgets. Course project and paper; see `docs/roadmap.md` for the phases.

## Setup (Windows 11, Anaconda)

Run from the repo root in an Anaconda PowerShell (or any shell where `conda`
works). Nothing is installed into `base`.

```powershell
conda env create -f environment.yml
conda activate wildfire
```

- `environment.yml` is the exact environment of the results (`conda env export --no-builds`, Windows x64 pins;
  see its header). On another platform, or if that solve fails, use the unpinned specification:
  `conda env create -f environment-min.yml`.
- The environment uses conda-forge only (`nodefaults` in `environment.yml`).
  To also force strict channel priority for this one command without touching
  your global `.condarc`:
  `$env:CONDA_CHANNEL_PRIORITY = "strict"; conda env create -f environment.yml`
- The `pip:` section installs this repo in editable mode (`pip install -e .`),
  which is why the command must run from the repo root.
- Update after `environment.yml` changes:
  `conda env update -f environment.yml --prune`
- Remove: `conda env remove -n wildfire`

## Checks

```powershell
conda activate wildfire
python -m wfo.check_env    # versions, GDAL/PROJ, test reprojection; exit code 1 on failure
pytest -q                  # unit tests
```

## Data

`data/` and `results/runs/` are not in git. They are attached to the release
[data-v1](https://github.com/Mahmoud-Almuhammad/wildfire-opt/releases/tag/data-v1) (the repo is private, so sign in
to a GitHub account with access). After the setup above:

1. Download the five zips from the release:
   - `wildfire-opt_instances.zip`: problem instances
   - `wildfire-opt_data_processed.zip`: grid, districts, candidates, FIRMS layers
   - `wildfire-opt_data_interim.zip`: road network
   - `wildfire-opt_data_raw.zip`: raw downloads
   - `wildfire-opt_results_runs.zip`: optimisation run files; step 3 fails without them
2. Unzip them in the repo root, so that the files land in `data/` and `results/runs/`. "Extract All" in Windows would
   put each zip in its own folder; use this from the repo root instead (change the path if the zips are elsewhere):

   ```powershell
   Get-ChildItem "$HOME\Downloads\wildfire-opt_*.zip" | ForEach-Object { Expand-Archive $_.FullName -DestinationPath . -Force }
   ```
3. Rebuild every table and figure:

   ```powershell
   python -m wfo.experiments.make_all --report
   ```

Sources, download dates and licenses are in `DATA_SOURCES.md` in the same release; `docs/data_log.md` has the details.

## Rebuild every table and figure (no optimisation)

With the run files in `results/runs/` (git-ignored; from the release above, or produced by the run order below):

```powershell
python -m wfo.experiments.make_all --report   # ~2 min
```

This runs the report steps of Phase 6b, 6c, 6d and 7 in order and writes `results/summary/phase6*_*.csv|json`,
`results/tables/` (T1-T7, S1-S3; CSV and Markdown) and `results/figures/paper/` (F1-F8; PDF and PNG at 300 dpi).
`results/summary.md` is the written synthesis of these results (not generated).

## Run order (full reproduction)

Approximate times on a 10-core laptop; `--jobs` only changes wall time, never results. Inputs that are downloaded
once are listed in `docs/data_log.md`.

```powershell
# Phase 1-2: data and risk grid (needs `earthengine authenticate` once for CORINE)
python -m wfo.data.corine_gee --config-dir configs
python -m wfo.grid.build --config-dir configs
# Phase 3: candidates and travel-time matrices (OSM / OurAirports downloaded once; --no-download afterwards)
python -m wfo.candidates.build --config-dir configs
# Phase 4: synthetic instances, conflict test, baselines (~2 min)
python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all
python -m wfo.experiments.phase4 --config-dir configs
# Phase 5 / 5b: tuning on synthetic_medium and the budget check (each stage ~1-2 min)
python -m wfo.experiments.phase5 tune --jobs 12
python -m wfo.experiments.phase5 budget --jobs 12
python -m wfo.experiments.phase5b edges --jobs 12
python -m wfo.experiments.phase5b budget --jobs 15
# Phase 6a-6b: sub-region instances, gates, main runs (~30 min with --jobs 10)
python -m wfo.experiments.phase6a subregions
python -m wfo.experiments.phase6b instances
python -m wfo.experiments.phase6b gates
python -m wfo.experiments.phase6c uniform-instances --write-config   # Phase 6c control instances and bounds
python -m wfo.experiments.make_all --jobs 10        # every Phase 6 arm (resumable); --dry-run counts the runs
# Phase 6c: sequential timing (run with nothing else running)
python -m wfo.experiments.phase6c timing
# Phase 6d: sensitivity scenarios (~20 min with --jobs 10)
python -m wfo.experiments.phase6d prepare
python -m wfo.experiments.phase6d run --jobs 10
# Phase 7: every table and figure
python -m wfo.experiments.make_all --report
```

`docs/progress.md` lists every command per phase, including the diagnostic ones.

## Synthetic instances

Small synthetic problems let the model and algorithms (Phases 4-5) be
developed before the real matrices (Phase 3) exist. All parameters are in
`configs/synthetic.yaml`.

```powershell
# ~200 cells, 30 candidates
python -m wfo.data.synthetic --config configs/synthetic.yaml --out data/processed/synthetic_small.npz
# ~20 cells, 8 candidates (brute-force tests)
python -m wfo.data.synthetic --config configs/synthetic.yaml --instance tiny
# both, to the paths configured in synthetic.yaml
python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all
```

Load an instance in Python:

```python
from wfo.model.instance import load_instance
inst = load_instance("data/processed/synthetic_small.npz")
inst.n_cells, inst.n_heli, inst.n_engine, inst.n_tower
```

## Layout

```
configs/      YAML parameters (region, risk, scenarios, algorithms, synthetic)
data/         raw/ interim/ processed/ (git-ignored)
docs/         proposal, roadmap, progress, decisions, data_log, literature
src/wfo/      library code (config, check_env, data, grid, candidates, travel,
              model, algorithms, experiments, viz)
tests/        pytest suite
notebooks/    exploration only
results/      runs/ (raw logs, git-ignored) summary/ (per-phase tables, summary.md)
              tables/ (paper tables) figures/ (figures; paper/ = F1-F8)
paper/        figures/ tables/ draft/
```

## Troubleshooting

- **`proj.db` / PROJ errors**: another program (QGIS, PostgreSQL/PostGIS) may
  set `PROJ_LIB` or `PROJ_DATA` globally. `python -m wfo.check_env` prints
  these variables. Remove them from the user environment, or clear them in
  the session (`Remove-Item Env:PROJ_LIB`), and retry.
- **GDAL version mismatch** reported by `check_env`: a pip wheel of GDAL or
  rasterio got mixed in. Recreate the environment from `environment.yml`.
- **Slow solve**: conda >= 23.10 uses the libmamba solver by default; check
  with `conda config --show solver`.
