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
results/      runs/ (raw logs, git-ignored) summary/ (tables)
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
