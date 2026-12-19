# wildfire-opt

**Multi-objective siting of wildfire response resources in Muğla, Türkiye**

> **Özet (TR).** Bu depo, orman yangınlarına ilk müdahale kaynaklarının (helikopter üssü, arazöz bekleme noktası,
> gözetleme kulesi) Muğla'da nereye konumlandırılacağını çok amaçlı olarak inceler. Talep, NASA FIRMS uydu yangın
> noktalarından üretilen 1 km'lik bir risk gridi üzerinde tanımlanır; amaçlar risk ağırlıklı ortalama müdahale
> süresi (f1) ve büyüme ağırlıklı yanan alan göstergesidir (f2). GA, PSO ve NSGA-II, 12 alt bölge örneğinde eşit
> değerlendirme bütçesiyle (B = 50.000) ve ön kayıtlı istatistiksel testlerle karşılaştırılır; çözümler 2022–2025
> yangınlarıyla örneklem dışında sınanır. Tüm tablo ve şekiller tek komutla (`make_all --report`) yeniden üretilir.
> Ayrıntılar: `docs/proposal.md`, `docs/decisions.md`, `results/summary.md`.

## Problem and approach

- **Decisions:** which helibases, fire-engine standby points and lookout towers to open (K_h, K_a, K_t of each type)
  among candidate sites built from OSM, OurAirports and the existing facilities.
- **Demand:** 1 km grid cells with at least 30 % wildland cover (CORINE 2018), weighted by a kernel density of FIRMS
  VIIRS S-NPP fire detections of 2012–2021 plus a uniform background share.
- **Objectives:** f1 = risk-weighted mean response time (detection delay + travel time of the nearest helicopter or
  engine, from road-network and flight-time matrices); f2 = risk-weighted burned-area proxy that grows with response
  time and slope. Constraint: the selected towers must cover at least the share of demand that the existing tower
  network covers (viewsheds from the Copernicus 30 m DEM).
- **Methods:** GA and PSO (weighted sums over 5 weight vectors) and NSGA-II on one random-key encoding; random search,
  greedy and the existing layout as baselines. Every objective evaluation is counted; budgets are in evaluations.
- **Design:** 12 test instances (4 sub-regions × 3 resource levels), 20 seeds per algorithm, archive hypervolume as
  the primary metric; per-instance Mann–Whitney U with Holm and Vargha–Delaney A12, Friedman–Nemenyi across
  instances; out-of-sample validation on the 2022–2025 fire events; one-at-a-time sensitivity analyses. The design
  was fixed in `docs/decisions.md` before the runs it governs (commit hashes given there).

## Main results

Labels: **pre-registered** (fixed before the runs), **post hoc** (added after the results were known), **descriptive**.

| Result | Value | Label | Source |
|---|---|---|---|
| Ranking by archive HV, 12 instances | NSGA-II > GA > PSO on all 12; 36 of 36 pairs significant after Holm; Friedman χ² = 24.0, p = 6.1 × 10⁻⁶ | pre-registered | `results/tables/T3_tests.md`, `T4_friedman_nemenyi.md` |
| Validation, 4 base instances pooled (n = 56 events): NSGA-II vs existing layout | mean response time 18.57 vs 21.30 min; difference −2.73 min [−4.05, −1.46] | test pre-registered, CI post hoc | `results/tables/T5_validation.md` |
| Greedy vs existing layout (same events) | 19.05 vs 21.30 min; −2.24 [−3.58, −0.89] | post hoc | `T5_validation.md` |
| Risk-weighted vs uniform demand weights (NSGA-II) | 18.57 vs 20.17 min; −1.61 [−2.71, −0.53] | post hoc | `T5_validation.md` |
| Gap of f1 to the exact optimum (MILP), median / max over the 12 instances | NSGA-II 0.07 / 0.13 %; equal-budget multi-start swap search 0.00 / 0.08 % | post hoc (review) | `results/review/X2_f1_optimality_gap.md` |
| Province scale (mugla_ref, used to set B) | greedy has the lowest validation mean time (17.43 min; NSGA-II 18.09) | descriptive | `results/tables/S2_scale_case.md` |

Per-instance validation tests do not survive Holm (10–24 events per instance). Gains over the existing layout are
model-based and in-sample conditional; see the limitations in `results/summary.md`.

## Repository layout

```
configs/        YAML parameters (paths, region, risk, resources, scenarios, algorithms, phase6, review, synthetic)
src/wfo/        library code: config, units, check_env, data, grid, candidates, model, algorithms, experiments, viz
tests/          pytest suite
docs/           proposal (approved topic), roadmap (phases), decisions (dated decisions log), data_log (data
                sources and download steps), literature, review (external review, 2026-12-14)
results/
  summary/      per-phase tables and JSON summaries (Phases 2-7)
  tables/       paper tables T1-T7, S1-S3 (CSV + Markdown)
  figures/      per-phase figures; paper/ = paper figures F1-F8 (PDF + PNG, 300 dpi)
  review/       review tables X1-X3 and their check against the paper draft (post hoc)
  summary.md    written synthesis of the results, every number with its source file
  runs/         raw run records (git-ignored; in the data release)
data/           raw/ interim/ processed/ (git-ignored; in the data release)
```

## Setup (Windows 11, Anaconda)

From the repo root in an Anaconda PowerShell; nothing is installed into `base`.

```powershell
conda env create -f environment.yml          # exact environment of the results (Windows x64 pins)
conda activate wildfire
python -m wfo.check_env                      # versions, GDAL/PROJ, test reprojection
pytest -q
```

- `environment.yml` is the exact export of the environment that produced the results (`conda env export
  --no-builds`; see its header). On another platform, or if that solve fails, use the unpinned specification:
  `conda env create -f environment-min.yml`.
- Both files use conda-forge only (in the exported environment scipy and pyarrow came from PyPI, so
  `environment.yml` lists them under `pip:`). The `pip:` section installs this repo in editable mode
  (`pip install -e .`), which is why the command must run from the repo root.
- Update: `conda env update -f environment.yml --prune`; remove: `conda env remove -n wildfire`.

## Data

`data/` and `results/runs/` are not in git. They are attached to the release
[data-v2](https://github.com/Mahmoud-Almuhammad/wildfire-opt/releases/tag/data-v2):

| Asset | Contents |
|---|---|
| `wildfire-opt_instances.zip` | problem instances (`data/processed/phase6`, `phase6d`, `mugla_instance.npz`) |
| `wildfire-opt_data_processed.zip` | grid, districts, candidates, FIRMS layers (`data/processed`) |
| `wildfire-opt_data_interim.zip` | road network and intermediate layers (`data/interim`) |
| `wildfire-opt_data_raw.zip` | raw downloads with their `.source.json` records (`data/raw`) |
| `wildfire-opt_results_runs.zip` | run records (`results/runs`), needed by every report command |
| `DATA_SOURCES.md` | origin, download date and license of each raw source |

Unzip every archive in the repo root, so the files land in `data/` and `results/runs/`. "Extract All" in Windows
would put each zip in its own folder; from the repo root use instead:

```powershell
Get-ChildItem "$HOME\Downloads\wildfire-opt_*.zip" | ForEach-Object { Expand-Archive $_.FullName -DestinationPath . -Force }
```

Download steps, versions and filters: `docs/data_log.md`.

## Reproduce

**Every table and figure from the run records** (no optimisation, about 2 min):

```powershell
python -m wfo.experiments.make_all --report
```

This runs the report steps of Phases 6b, 6c, 6d and 7 and writes `results/summary/phase6*`, `results/tables/` and
`results/figures/paper/`. `results/summary.md` is written by hand from these outputs.

**Review outputs from the stored records** (under a minute):

```powershell
python -m wfo.experiments.review report         # X1-X3 from results/review/review_baselines.json and review_summary.json
python -m wfo.experiments.review_check report   # X_exact_gaps, X_engines93, review_check.md from results/runs/review
```

To recompute them (MILP and local search): `python -m wfo.experiments.review {friedman,baselines,synthetic}` and
`python -m wfo.experiments.review_check {exact,multistart,engines}` (settings in `configs/review.yaml`). For solver
times comparable with ours, pin the process to one core (`start /affinity 1 /wait /b ...` in `cmd`).

**Full run order** (approximate times on a 10-core laptop; `--jobs` changes wall time only, never results):

```powershell
# Phase 1: synthetic instances (tiny, small, medium)
python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all
# Phase 2: data and risk grid (needs `earthengine authenticate` once for CORINE)
python -m wfo.data.corine_gee --config-dir configs
python -m wfo.grid.build --config-dir configs
# Phase 3: candidates and travel-time matrices (OSM and OurAirports downloaded once; --no-download afterwards)
python -m wfo.candidates.build --config-dir configs
# Phase 4: conflict test and baselines (~2 min)
python -m wfo.experiments.phase4 --config-dir configs
# Phase 5: normalisation, tuning on synthetic_medium, budget study (each stage ~1-2 min)
python -m wfo.experiments.phase5 normalise --check
python -m wfo.experiments.phase5 tune --jobs 12
python -m wfo.experiments.phase5 budget --jobs 12
python -m wfo.experiments.phase5 run --budget 25000 --jobs 12
python -m wfo.experiments.phase5 report --budget 25000
# Phase 5b: checks before fixing B
python -m wfo.experiments.phase5b edges --jobs 12
python -m wfo.experiments.phase5b budget --jobs 15
python -m wfo.experiments.phase5b seeded --jobs 10
python -m wfo.experiments.phase5b districts
# Phase 6a-6b: sub-regions, instances, gates
python -m wfo.experiments.phase6a subregions
python -m wfo.experiments.phase6b instances
python -m wfo.experiments.phase6b gates
# Phase 6c: uniform-w control instances and bounds
python -m wfo.experiments.phase6c uniform-instances --write-config
# Phase 6b-6c: every Phase 6 arm (resumable; --dry-run counts the runs; ~40 min with --jobs 10)
python -m wfo.experiments.make_all --jobs 10
# Phase 6c: sequential timing (run with nothing else running)
python -m wfo.experiments.phase6c timing
# Phase 6d: sensitivity scenarios (~20 min with --jobs 10)
python -m wfo.experiments.phase6d prepare
python -m wfo.experiments.phase6d run --jobs 10
# Phase 7: every table and figure
python -m wfo.experiments.make_all --report
```

## Conventions

- Library code in `src/wfo/` (src layout, `pip install -e .`).
- Every parameter lives in `configs/*.yaml`, loaded into frozen dataclasses by `wfo.config`; unknown values are
  `null` with a `TODO`, and `wfo.config.require()` fails loudly on them. No parameter values are invented.
- Projected CRS EPSG:32635 (UTM 35N); distances in metres, times in minutes (conversions in `wfo.units`).
- Problem instances use one `.npz` format (`wfo.model.instance.save_instance` / `load_instance`).
- Every objective evaluation goes through `Problem.evaluate`, which counts it; budgets are in evaluations.
- Every run is seeded and written to `results/runs/` (one file per algorithm × instance × seed).
- Raw data in `data/raw` is never edited; downloads are recorded in `docs/data_log.md`.
- Changes to the problem definition are recorded in `docs/decisions.md` with date and reason.

## Team

Şeyma Yücel Altay, Nurseli Bağcık, Sedanur Uzun, Mahmud Elmuhammed.

## Troubleshooting

- **`proj.db` / PROJ errors**: another program (QGIS, PostgreSQL/PostGIS) may set `PROJ_LIB` or `PROJ_DATA`
  globally. `python -m wfo.check_env` prints these variables; remove them from the Windows environment, or clear
  them in the session (`Remove-Item Env:PROJ_LIB`), and retry.
- **GDAL version mismatch** reported by `check_env`: a pip wheel of GDAL or rasterio got mixed in; recreate the
  environment from `environment.yml`.
- **Slow solve**: conda >= 23.10 uses the libmamba solver by default (`conda config --show solver`).
