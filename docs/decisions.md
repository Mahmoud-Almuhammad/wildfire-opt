# Decisions log

Format: date — decision — reason — status. Changes that deviate from the approved proposal are marked ★ and must be reported to the course instructor.

## 2026-11-11 — Working mode
- **Decision:** For now the project is run by one person (Mahmud) together with Claude (chat: research, modelling decisions, writing) and Claude Code (all code). The Person 1/2/3 responsibilities in the roadmap are held by one person until tasks are delegated to the team (planned for later stages, e.g., paper writing and review).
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
- **Pending ★:** Statistical tests changed from Wilcoxon signed-rank + Friedman to Mann–Whitney U + Holm + Vargha–Delaney A12 per instance, and Friedman + Nemenyi across ≥8–12 instances (roadmap §2, item 4). Report to instructor.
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
- **Reason:** "Do not invent data or parameter values" (CLAUDE.md). Rejecting missing and unknown keys catches typos early. Decided by Mahmud on 2026-12-04.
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
