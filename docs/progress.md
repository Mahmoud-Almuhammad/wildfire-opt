# Progress

## Current state
**Phase 7 is done** as of 2026-12-12: pre-registered tests, post hoc event-level validation analyses, paper tables
(`results/tables/`) and figures (`results/figures/paper/`), and the written synthesis `results/summary.md`. Every
table and figure is rebuilt by `python -m wfo.experiments.make_all --report`. 2026-12-19: greedy tie-breaking made
deterministic and the results that depend on greedy on R2_high_uw recomputed (below). Next: writing (course report,
paper). 439 tests pass.

## Done
### Verification of the review (branch verify/review-93, not merged) — 2026-12-19
- Review code of origin/inceleme-duzeltmeleri (bc1ad7a, 06b5c34) run with main d60fddc through
  `python -m wfo.experiments.verify_review {exact,multistart,engines,report}` (settings `configs/review.yaml`);
  outputs `results/review/` (X_exact_gaps.csv, X_engines93.csv, review_check.md/.json); raw records in
  `results/runs/review/` (git-ignored).
- 34 of 38 draft numbers match. Wrong: the NSGA-II f1 gap (review._sanity takes the greedy-seeded arm; main arm
  min / median / max 0.00 / 0.07 / 0.13 %, not 0.06 / 0.28 %), a(30) − a(93) = 0.92 min (not 0.93), the MILP times
  (machine: 79–182 s on one core here), and the two bootstrap CIs (seed stream; T5 procedure gives (−4.02; −1.50)
  and (−3.38; −0.77)). Details and the paper sentences affected: `results/review/review_check.md`.

### Greedy tie-breaking — 2026-12-19
- Greedy ties: f1 values within `np.isclose(rtol = atol = 1e-12)` of the step minimum go to the lowest index
  (helibase, engine, tower order). Checked on 73 instances (`results/summary/greedy_tie_check.md`): only greedy on
  R2_high_uw changed (one tower; f1 16.996284 → 16.937123), feasible on all 73.
- Recomputed: R2_high_uw bounds (`configs/scenarios.yaml`; ideal = new greedy point), its row in
  `phase6c_summary.json`, the HV and metrics of the 20 uniform-w NSGA-II runs from their stored archives (median HV
  1.2425 → 1.2185; no rerun), the uniform-w greedy rows of R2_high in `phase6c_validation_runs.csv` (in-sample
  f1/f2 only; validation metrics unchanged) and the T2 greedy text. T3–T7, S1–S3 and every figure are unchanged.
  Details: decisions.md 2026-12-19.
- The data-v1 release's `wildfire-opt_results_runs.zip` still holds the 21 R2_high_uw run files from before this
  change; with it, `make_all --dry-run` reports them as stale.

### Phase 7 — statistical tests, paper tables and figures, synthesis — 2026-12-12
- **Recorded first** (commits 82051cd, ce3619e, before any Phase 7 computation): grid 2 km left out of Phase 6d
  (limitation); bootstrap seed 0; test details (decisions.md 2026-12-12). Results: decisions.md 2026-12-12 (Phase 7
  results).
- **Commands**: `python -m wfo.experiments.phase7 report` (tables, figures, `results/summary/phase7_summary.json`);
  `python -m wfo.experiments.make_all --report` (Phase 6b, 6c, 6d and 7 report steps, ~2 min).
- **Tables** (`results/tables/`, CSV + Markdown): T1 instances, T2 settings and budget, T3 per-instance tests (main +
  seeded), T4 Friedman/Nemenyi, T5 validation tests and CIs, T6 sensitivity, T7 timing; S1 anytime HV
  (exploratory), S2 scale case (descriptive), S3 HV per method.
- **Figures** (`results/figures/paper/`, PDF + PNG 300 dpi): F1 study area, F2 HV box plots, F3 CD diagram, F4
  anytime HV, F5 fronts on R4_base (with zoom), F6 validation means with bootstrap CIs, F7 maps (4 base instances),
  F8 sensitivity heatmap.
- **Results**: main comparison 36/36 pairs significant after Holm, NSGA-II > GA > PSO on all 12 instances; Friedman
  χ² 24.0, p 6.1e-06, CD 0.957, all pairs differ. Seeded NSGA-II worse on 5/12 instances, equal on 7. Post hoc,
  pooled base (n = 56): risk-w beats uniform-w by 1.6 min (NSGA-II) and 1.5 min (greedy), NSGA-II and greedy beat the
  existing layout by 2.7 and 2.2 min (all CIs exclude 0); no per-instance test survives Holm. Details:
  `results/summary.md`.
- **Environment**: `environment.yml` = exact export (Windows x64; three edits documented in its header);
  `environment-min.yml` = previous unpinned spec. scipy and pyarrow come from PyPI in the current env (finding,
  decisions.md 2026-12-12).
- **README**: rebuild command and full run order.

### Phase 6d — sensitivity analyses — 2026-12-10
- **Pre-registration first** (commit 16b5651, before any Phase 6d computation): `configs/phase6.yaml` sections
  `phase7_post_hoc` and `phase6d`, decisions.md 2026-12-10 (Phase 6d). Results: decisions.md 2026-12-10 (Phase 6d
  results).
- **Commands**: `python -m wfo.experiments.phase6d {prepare, run --jobs N, report}`. Changed instances in
  `data/processed/phase6d/<scenario>/R{1..4}_base.npz`; runs in `results/runs/phase6d/` (not committed). Outputs
  `results/summary/phase6d_sensitivity.csv` (one row per scenario × instance, incl. the main row),
  `phase6d_regret.csv`, `phase6d_summary.json`; figure `results/figures/phase6d_sensitivity.png`.
- **Reproduction check**: w, T_h and T_a recomputed with the main settings equal mugla_ref exactly; all 44
  scenario-instances pass the gates.
- **Classes**: matrices (heli_225), rebuild of T_a (engine_good, engine_poor), weights (kde_h3, kde_h8,
  background_025, w_weighted, density_detections), rerun (slope_no_cap, delta_none_5, delta_none_15), re-evaluation
  (threshold_20), not run (grid_2km).
- **Results** (validation mean t gain of the NSGA-II median-run min-f1 solution over the existing layout, %):

| scenario | R1_base | R2_base | R3_base | R4_base | mean Jaccard (3 types) |
|---|---|---|---|---|---|
| main | 13.0 | 14.7 | 6.5 | 16.8 | 1.00 |
| heli_225 | 12.8 | 13.6 | 7.3 | 19.0 | 0.80 |
| engine_good | 13.4 | 14.7 | 2.4 | 14.6 | 0.84 |
| engine_poor | 12.2 | 14.7 | 6.3 | 19.5 | 0.82 |
| slope_no_cap | 13.0 | 16.2 | 6.5 | 16.1 | 0.72 |
| kde_h3 | 12.2 | 16.2 | 6.5 | 17.3 | 0.72 |
| kde_h8 | 9.0 | 16.2 | 6.5 | 16.1 | 0.72 |
| background_025 | 12.5 | 16.4 | 10.8 | 17.3 | 0.71 |
| w_weighted | 9.3 | 12.4 | −0.6 | 13.1 | 0.46 |
| density_detections | 4.0 | 0.6 | 2.6 | 14.3 | 0.53 |
| delta_none_5 | 6.6 | 11.0 | 1.9 | 10.8 | 0.80 |
| delta_none_15 | 17.9 | 17.8 | 10.6 | 20.2 | 0.75 |
| threshold_20 | 13.0 | 14.7 | 6.5 | 16.8 | 1.00 |

- Ranking NSGA-II > GA > PSO > random by median HV in all 48 scenario-instance pairs (τ-b = 1 everywhere).
  Greedy beats the existing layout on validation in 48/48 pairs, NSGA-II in 47/48. Regret of the main solution: f1
  −0.7 to +5.7 %, validation mean t −14.2 to +4.7 % (negative: the main solution is faster on the validation
  events; largest under detection-based density and the weighted form). Details in decisions.md.
- **grid 2 km cost estimate** (no rebuild): Phase 3 at 1 km took 88 s (viewsheds 67 s); Phase 2 build time was not
  logged; preparing one instance took ~2 s; the 168 runs would take at most ~11 min sequentially (1 km R4_high
  timings). The main cost is code: a config-directory variant of the Phase 2/3/6 builders with redirected outputs
  (helibase candidates and event mapping change with the cells, so Jaccard and regret are not defined for
  helibases).

### Phase 6c — validation, existing layout, uniform-w control, scale case, timing — 2026-12-09/10
- **Pre-registration first** (commit 1bea068, before any Phase 6c computation): `configs/phase6.yaml` (arms
  `nsga2_uniform_w`, `scale`, `scale_existing`; section `phase6c`) and decisions.md 2026-12-09 (Phase 6c), which also
  records the Phase 6b results as descriptive, the scale finding, the existing-layout reporting rules and that
  parallel wall times are not reported. Results and notes: decisions.md 2026-12-10 (Phase 6c).
- **Commands**: `python -m wfo.experiments.phase6c {uniform-instances [--check] [--write-config], run --jobs N, report,
  timing}`. Outputs `results/summary/phase6c_{validation,validation_runs,existing,uniform_w,scale_mugla_ref,timing}.csv`,
  `phase6c_summary.json`; figures `results/figures/phase6c_validation_t.png`, `phase6c_uniform_w.png`,
  `phase6c_map_R{1..4}_base.png`. `make_all` now supports per-arm instances and seeds and runs greedy on every
  instance of the design; the Phase 6b commands stay on the Phase 6b arms (their tables regenerate unchanged).
- **Uniform-w instances**: `data/processed/phase6/R{1..4}_uw.npz` (w = 1/N everywhere w enters, so c = existing
  towers' coverage under uniform w: R1 0.506, R2 0.766, R3 0.742, R4 0.530); all gates pass, bounds in scenarios.yaml.
- **Runs**: 334 new runs (240 uniform-w NSGA-II, 80 scale stochastic, 13 greedy, 1 existing) in 9 min with 10 workers.
- **Validation events** (65 in the province, each in one sub-region): used R1 24, R2 10, R3 12, R4 10 (province 56);
  excluded 9 (2 outside the grid, 7 in non-demand cells; none in another sub-region's demand cell).
- **Validation mean t [min]** of the min-f1 solutions (median over 20 seeds; greedy and existing one solution;
  unweighted over events; `phase6c_validation.csv` also has the median t, share within 15 min, mean A(t), IQRs and the
  min-f2 solutions):

| instance | events | GA | PSO | NSGA-II | random | NSGA-II seeded | NSGA-II uniform w | greedy | existing |
|---|---|---|---|---|---|---|---|---|---|
| R1_low | 24 | 20.74 | 21.49 | 20.49 | 22.74 | 20.49 | 23.36 | 21.74 | – |
| R1_base | 24 | 19.97 | 20.62 | 19.83 | 21.74 | 19.83 | 21.50 | 20.01 | 22.80 |
| R1_high | 24 | 18.56 | 18.68 | 18.81 | 19.02 | 18.81 | 19.16 | 19.09 | 18.99 |
| R2_low | 10 | 21.16 | 20.67 | 19.60 | 21.96 | 19.60 | 22.12 | 23.28 | – |
| R2_base | 10 | 17.91 | 18.45 | 17.96 | 18.42 | 17.96 | 20.60 | 19.81 | 21.06 |
| R2_high | 10 | 15.97 | 16.77 | 15.97 | 16.77 | 15.97 | 16.93 | 16.25 | 17.23 |
| R3_low | 12 | 19.36 | 19.54 | 19.36 | 20.96 | 19.36 | 19.72 | 19.86 | – |
| R3_base | 12 | 16.86 | 17.97 | 16.86 | 18.79 | 16.86 | 18.13 | 17.00 | 18.02 |
| R3_high | 12 | 15.98 | 16.25 | 16.27 | 16.34 | 15.58 | 16.27 | 15.58 | 16.01 |
| R4_low | 10 | 19.53 | 19.73 | 19.81 | 21.15 | 19.81 | 21.23 | 20.30 | – |
| R4_base | 10 | 18.34 | 18.98 | 18.25 | 19.50 | 18.46 | 19.02 | 18.46 | 21.86 |
| R4_high | 10 | 17.15 | 17.27 | 16.93 | 17.58 | 17.53 | 18.84 | 17.66 | 17.85 |

- **Paired test, base level** (per event: NSGA-II median run − existing layout; Wilcoxon, two-sided, zeros dropped):
  pooled n = 56 (45 non-zero), NSGA-II faster at 32 events, existing at 13, median −0.81 min, mean −2.73 min,
  p = 0.00042. Per instance (n small): R1_base n 24, p = 0.012; R2_base n 10 (5 non-zero), p = 0.19; R3_base n 12
  (8 non-zero), p = 0.44; R4_base n 10, p = 0.049. Maps: `phase6c_map_R*_base.png`.
- **Uniform-w control** (validation mean t of the min-f1 solutions, median [IQR] over 20 seeds; Mann–Whitney U, Holm
  across the 12 instances; A12 = P(t_risk > t_uniform)): risk-weighted lower on all 12.

| instance | risk w | uniform w | A12 | p (Holm) |
|---|---|---|---|---|
| R1_low | 20.49 [20.49, 20.49] | 23.36 [23.36, 23.36] | 0.000 | 8.9e-09 |
| R1_base | 19.83 [19.83, 19.83] | 21.50 [21.50, 21.50] | 0.000 | 7.4e-08 |
| R1_high | 18.81 [18.81, 18.81] | 19.16 [19.00, 19.33] | 0.135 | 0.00014 |
| R2_low | 19.60 [19.60, 19.60] | 22.12 [21.32, 22.12] | 0.000 | 1.9e-07 |
| R2_base | 17.96 [17.65, 17.96] | 20.60 [20.40, 20.60] | 0.005 | 2.6e-07 |
| R2_high | 15.97 [15.97, 15.97] | 16.93 [16.93, 16.93] | 0.050 | 1.1e-06 |
| R3_low | 19.36 [19.36, 19.36] | 19.72 [19.72, 19.72] | 0.136 | 6.1e-05 |
| R3_base | 16.86 [16.86, 16.86] | 18.13 [18.13, 18.13] | 0.050 | 1.1e-06 |
| R3_high | 16.27 [16.23, 16.27] | 16.27 [16.27, 16.27] | 0.321 | 0.0084 |
| R4_low | 19.81 [19.81, 19.82] | 21.23 [21.01, 21.23] | 0.145 | 0.00017 |
| R4_base | 18.25 [18.07, 18.34] | 19.02 [19.02, 19.02] | 0.080 | 1.3e-05 |
| R4_high | 16.93 [16.93, 16.93] | 18.84 [18.65, 18.84] | 0.000 | 7.4e-08 |

  Caution: the seeds vary only the optimiser, the events are fixed and few (10–24), and most runs reach the same
  min-f1 solution (IQR 0), so the p-values show consistency across runs, not robustness to another sample of fires.
- **Existing layout** (`phase6c_existing.csv`, base/high): in-sample, NSGA-II median best f1 −0.8 … −14.9 % and best
  f2 −4.7 … −25.7 % vs the existing layout on all 8 instances; greedy f1 lower on 8, f2 on 7 (R1_base +3.7 %).
  Validation mean t: GA lower on 8, NSGA-II and PSO on 7 (R3_high +1.6 / +1.5 %), greedy on 7 (R1_high +0.6 %).
  In-sample and model-conditional (reporting rules in decisions.md).
- **Scale case mugla_ref (descriptive only; it set B)**: median HV NSGA-II 1.219, greedy 1.210, GA 1.149, PSO 1.036,
  random 0.794, existing 0.767; NSGA-II archives dominate greedy in 3 of 20 runs and hold mutually non-dominated points
  in 19; GA 0 / 1, PSO 0 / 0. Validation (56 events): greedy has the lowest mean t (17.43 min; NSGA-II 18.09, GA 18.37,
  PSO 18.74, random 19.92, existing 20.81).
- **Sequential timing** (one worker, nothing else running; i7-13620H 10 cores / 16 threads, 31.8 GB RAM, Python
  3.11.18, numpy 2.4.6, MKL at its default 10 threads; median of seeds 500–502, B = 50,000):

| instance | GA | PSO | NSGA-II | random | greedy |
|---|---|---|---|---|---|
| R1_low (1,953 cells) | 4.0 s | 1.5 s | 5.3 s | 1.1 s | < 0.01 s |
| R4_high (2,744 cells) | 5.2 s | 2.4 s | 6.8 s | 2.4 s | 0.02 s |
| mugla_ref (9,822 cells) | 18.0 s | 12.8 s | 23.8 s | 15.3 s | 0.31 s |

- **Tests** (416 in total; `tests/test_phase6c.py`, 19): selection ties, Holm, A12, lower-median run, `cell_response` against the
  objectives, uniform-w instance and its c, event exclusion reasons, scenarios.yaml write-back, Phase 6c design and
  invalid configs; the design-count test covers per-arm instances and seeds.

### Phase 6b — count rule fixed, gates, Phase 6 main runs — 2026-12-09
- **Commands**: `python -m wfo.experiments.phase6b {instances [--check],gates,run --jobs N,report}`; results in
  `results/summary/phase6b_summary.json`, `phase6b_instances.csv`, `phase6b_sanity.csv`; run files in
  `results/runs/phase6/<arm>/<instance>/` (not committed). The Phase 6a instance table stays as a record of the
  rejected rule.
- **Count rule** (decisions.md 2026-12-09, Phase 6b): base K_h = existing helibases, K_t = existing towers,
  K_a = round_half_up(30 × share of w); low 0.5 × K_h and K_a, K_t = existing; high 1.5 × all three. K_h/K_a/K_t, low /
  base / high: R1 1/4/3, 2/9/3, 3/13/5; R2 2/3/8, 3/7/8, 5/10/12; R3 2/3/10, 3/6/10, 5/9/15; R4 2/4/7, 4/8/7, 6/12/11 —
  as expected by Mahmud (K_a scaled from the unrounded 30 × share, Mahmud's choice). Base levels add up to 12/30/28.
- **Normalisation reference set**: 1,000 uniform (seed 0) + 1,000 tower-anchored random solutions (seed 1) + greedy +
  existing layout; 1,001–1,998 feasible per instance (uniform alone: 0 on R3_low/base, 23 on R1_low/base).
- **Tower-constraint tolerance**: the existing tower set was "infeasible" by ~1e-16 (summation order); a shortfall of
  ≤ 1e-12 now counts as feasible. Phase 5 bounds recompute unchanged.
- **Gates** (all passed before any run): greedy feasible on all 12; existing layout feasible on the 8 base/high
  instances where it is defined; ≥ 500 feasible reference solutions; finite, non-degenerate bounds; 389 tests.
- **Runs**: `make_all` (10 workers) completed all 1,220 runs in ~29 min (stochastic stage 1,707 s), far below the
  Phase 6a pilot estimate (~2 h). Per-run wall times vary 10× with the concurrent load (the first, largest runs
  50–87 s, later ones 3–12 s), so wall times from parallel runs are not a comparison metric.
- **Sanity summary** (median archive HV over 20 seeds; deterministic methods one run; descriptive only; a run can
  count in both greedy columns):

| instance | GA | PSO | NSGA-II | random | NSGA-II seeded | greedy | existing | runs dominating greedy GA / PSO / NSGA-II / seeded | runs mutually non-dominated GA / PSO / NSGA-II |
|---|---|---|---|---|---|---|---|---|---|
| R1_low | 1.294 | 1.263 | 1.300 | 1.147 | 1.300 | 1.210 | – | 20 / 6 / 20 / 19 | 8 / 18 / 0 |
| R1_base | 1.383 | 1.332 | 1.407 | 1.210 | 1.406 | 1.142 | 1.098 | 20 / 20 / 20 / 20 | 0 / 5 / 0 |
| R1_high | 1.247 | 1.203 | 1.272 | 1.082 | 1.262 | 1.210 | 1.083 | 14 / 0 / 20 / 19 | 17 / 12 / 14 |
| R2_low | 1.332 | 1.309 | 1.354 | 1.241 | 1.358 | 1.155 | – | 20 / 20 / 20 / 20 | 0 / 0 / 0 |
| R2_base | 1.287 | 1.250 | 1.308 | 1.174 | 1.308 | 1.210 | 0.977 | 20 / 12 / 20 / 20 | 9 / 15 / 2 |
| R2_high | 1.284 | 1.227 | 1.298 | 1.138 | 1.298 | 1.210 | 1.173 | 20 / 8 / 20 / 20 | 0 / 14 / 0 |
| R3_low | 1.225 | 1.213 | 1.232 | 1.167 | 1.230 | 1.210 | – | 19 / 7 / 20 / 19 | 12 / 18 / 7 |
| R3_base | 1.206 | 1.187 | 1.216 | 1.144 | 1.214 | 1.210 | 1.139 | 2 / 0 / 15 / 14 | 17 / 3 / 20 |
| R3_high | 1.218 | 1.194 | 1.227 | 1.141 | 1.221 | 1.210 | 1.191 | 4 / 0 / 20 / 18 | 20 / 7 / 20 |
| R4_low | 1.341 | 1.294 | 1.357 | 1.185 | 1.355 | 1.210 | – | 20 / 20 / 20 / 20 | 0 / 1 / 0 |
| R4_base | 1.240 | 1.196 | 1.254 | 1.092 | 1.246 | 1.210 | 0.760 | 17 / 1 / 20 / 18 | 11 / 16 / 8 |
| R4_high | 1.243 | 1.190 | 1.263 | 1.067 | 1.253 | 1.210 | 1.033 | 19 / 0 / 20 / 19 | 7 / 8 / 0 |

  Median HV orders NSGA-II > GA > PSO > random on all 12 instances (no tests yet). Unlike mugla_ref, the algorithms
  routinely dominate greedy on the sub-regions (NSGA-II in 20/20 runs on 11 instances, 15/20 on R3_base); PSO does so
  in at most 1 of 20 runs on R1_high, R3_base, R3_high, R4_base and R4_high. The greedy-seeded NSGA-II's median HV is
  between 0.010 below and 0.004 above the unseeded one. The existing layout's HV is below greedy's on all 8 instances
  where it is defined and below random search's median on 5 of them. Median archive sizes: NSGA-II 2–43.5, GA 3–10,
  PSO 3–8 (phase6b_sanity.csv).

### Phase 6a — Phase 6 design, instances, timing pilot — 2026-12-09 (count rule and blocked instances superseded by Phase 6b)
- **Commands**: `python -m wfo.experiments.phase6a {subregions,instances [--check],timing [--jobs N],plan}` and
  `python -m wfo.experiments.make_all [--dry-run] [--jobs N] [--instances ..] [--arms ..] [--seeds ..]`; results in
  `results/summary/phase6a_summary.json`, `phase6a_instances.csv`, `results/figures/phase6a_subregions.png`;
  instance files in `data/processed/phase6/R{1..4}.npz` (one per sub-region).
- **Settings**: B = 50,000 for every Phase 6 instance (Phase 5 rule on mugla_ref gives 48,000); tuned settings kept
  (GA pop 100, 1/n; PSO swarm 100, clamp 0.3; NSGA-II pop 400, 1/n); no further grid extension. Every stochastic run
  saves its archive at 10,000 / 25,000 / 50,000 evaluations (runner `snapshot_at`; greedy-seeded arm at the same
  total cost, greedy's evaluations included).
- **Pre-registered arms** (`configs/phase6.yaml`, seeds 100–119, disjoint from all tuning/check seeds — checked by the
  loader): main GA/PSO/NSGA-II at B; random search at B; greedy; existing layout where K ≥ existing; secondary
  NSGA-II with a greedy-encoded initial individual at B − greedy's evaluations. Metrics: HV (primary), best f1, best
  f2, archive size, best f2_alt, and per run the archive points dominating greedy and those mutually non-dominated
  with greedy. Statistics: per instance Mann–Whitney U + Holm (3 pairs) + A12; Friedman + Nemenyi on median HV over
  the instances. α not set yet (null + TODO).
- **Sub-regions** (centroid in the OSM district polygon; the 39 cells outside every polygon go to the nearest
  district: Marmaris 11, Datça 6, Milas 6, Fethiye 4, Köyceğiz 4, Bodrum 3, Dalaman 3, Ortaca 1, Seydikemer 1). All four
  groups are contiguous, have ≥ 2 candidates per type and ≥ 10 validation events; no fix needed.

  | group | districts | demand cells | share of w | candidates heli / engine / tower | existing heli / tower | events train / val |
  |---|---|---|---|---|---|---|
  | R1 West | Bodrum, Milas | 1,953 | 0.293 | 39 / 70 / 25 | 2 / 3 | 100 / 29 |
  | R2 North | Menteşe, Yatağan, Kavaklıdere | 2,434 | 0.226 | 19 / 65 / 27 | 3 / 8 | 35 / 11 |
  | R3 South | Marmaris, Datça, Ula, Köyceğiz | 2,691 | 0.211 | 20 / 71 / 39 | 3 / 10 | 29 / 12 |
  | R4 East | Fethiye, Seydikemer, Dalaman, Ortaca | 2,744 | 0.271 | 27 / 90 / 37 | 4 / 7 | 55 / 13 |

- **Instances** (K = round_half_up(f × mugla_ref K × share of w), f = 0.5 / 1 / 1.5, ≥ 1, ≤ candidates; c = coverage of
  the sub-region's existing towers; no level separation was needed):

  | instance | K h / a / t | c | best coverage with K_t towers (exact) | greedy f1 / f2 / evaluations | greedy feasible | existing layout | feasible reference solutions |
  |---|---|---|---|---|---|---|---|
  | R1_low | 2 / 4 / 4 | 0.517 | – | 20.49 / 553 / 953 | yes | yes | 164 |
  | R1_base | 4 / 9 / 8 | 0.517 | – | 16.67 / 341 / 1,997 | yes | yes | 942 |
  | R1_high | 5 / 13 / 12 | 0.517 | – | 15.84 / 305 / 2,771 | yes | yes | 1,002 |
  | R2_low | 1 / 3 / 3 | 0.785 | 0.639 | 23.57 / 745 / 577 | **no** | no | – (blocked) |
  | R2_base | 3 / 7 / 6 | 0.785 | – | 18.86 / 461 / 1,318 | yes | no | 4 |
  | R2_high | 4 / 10 / 9 | 0.785 | – | 17.66 / 408 / 1,881 | yes | yes | 377 |
  | R3_low | 1 / 3 / 3 | 0.748 | 0.512 | 26.89 / 903 / 704 | **no** | no | – (blocked) |
  | R3_base | 3 / 6 / 6 | 0.748 | 0.686 | 20.17 / 521 / 1,494 | **no** | no | – (blocked) |
  | R3_high | 4 / 9 / 9 | 0.748 | – | 18.50 / 435 / 2,088 | yes | no | 1 (blocked) |
  | R4_low | 2 / 4 / 4 | 0.511 | – | 22.63 / 638 / 1,164 | yes | no | 11 |
  | R4_base | 3 / 8 / 8 | 0.511 | – | 19.47 / 469 / 2,140 | yes | no | 830 |
  | R4_high | 5 / 12 / 11 | 0.511 | – | 17.39 / 372 / 3,249 | yes | yes | 998 |

  c was not changed. The blocked instances have normalisation null + TODO in scenarios.yaml; make_all skips them.
- **make_all --dry-run**: 813 runnable runs (main 3 × 160, random 160, seeded NSGA-II 160, greedy 8, existing 5) on
  8 instances, 40 M evaluations; 404 more on the 4 blocked instances; existing layout not defined on 7 instances.
- **Timing pilot** (seed 100, full budget, R4_high largest and R1_low smallest by cells × ΣK, the 10 stochastic runs
  in parallel on 10 workers; i7-13620H, 10 cores / 16 threads): per run GA 70–81 s, NSGA-II 78–83 s, seeded NSGA-II
  78–82 s, PSO 30–47 s, random 22–45 s, greedy/existing < 1 s. Estimate (linear in cells × ΣK): 813 runs ≈ 13.6
  worker-hours ≈ **1.4 h wall with 10 workers**; all 1,217 ≈ 20.2 worker-hours ≈ 2.0 h.
- **Phase 5b finding re-checked** (decisions.md): unseeded NSGA-II seed 14 on mugla_ref does reach 17 points that
  dominate greedy by 100,000 evaluations (not before ~52,000); GA and PSO never do.

### Phase 5b — checks before fixing B — 2026-12-09
- **Command**: `python -m wfo.experiments.phase5b {edges,budget,seeded,districts} [--jobs N]` (settings in
  algorithms.yaml `phase5b`); results in `results/summary/phase5b_summary.json`, run logs in `results/runs/phase5b/`.
- **Decisions** (decisions.md 2026-12-09): mugla_ref is not a Phase 6 test instance (sub-regions will be), so the
  budget check on it does not leak; the ★ deviations were not reported to the instructor and are treated as accepted,
  to be stated with reasons in the methods sections.
- **Grid edges** (medium, seeds 0–9, 20,000): NSGA-II pop 400 wins (median HV 1.3768 vs 1.3718 at 200; < 1 IQR);
  PSO clamp 0.3 (swarm 100) wins (1.2813 vs 1.2698 for swarm 200 / clamp 0.2 and 1.2576 before). **algorithms.yaml
  updated: NSGA-II pop_size 400, PSO velocity_clamp 0.3.** Both are again at the edge of the values tried.
- **Phase 5 reruns with the new settings** (phase5_summary.json, figures): budget study → first checkpoint within
  1 %: GA 16,000, NSGA-II 21,000, PSO 18,000 → **proposed B 25,000** (was 20,000). Final runs at 25,000, medium:
  NSGA-II HV 1.378 (archive 51.5, spreads 0.147 / 0.189), GA 1.360, PSO 1.275, random 1.114; f2 check not triggered.
  mugla_ref at 25,000: greedy 1.210, NSGA-II 1.171, GA 1.126, PSO 1.019.
- **Budget check on mugla_ref** (seeds 10–14, 100,000; `results/figures/phase5b_budget_real.png`; greedy f1 18.286,
  f2 410.4, 26,966 evaluations):

  | algorithm | evaluations | median HV | median best f1 | median best f2 | runs with a point not dominated by greedy |
  |---|---|---|---|---|---|
  | GA | 10k / 20k / 50k / 100k | 1.003 / 1.104 / 1.141 / 1.152 | 19.28 / 18.85 / 18.64 / 18.62 | 442.9 / 423.4 / 418.5 / 418.1 | 0 / 0 / 0 / 0 of 5 |
  | PSO | 10k / 20k / 50k / 100k | 1.006 / 1.042 / 1.052 / 1.054 | 19.24 / 19.06 / 19.06 / 19.05 | 443.1 / 439.0 / 435.6 / 435.5 | 0 / 0 / 0 / 0 of 5 |
  | NSGA-II | 10k / 20k / 50k / 100k | 1.025 / 1.143 / 1.229 / 1.235 | 19.24 / 18.66 / 18.31 / 18.30 | 439.3 / 415.5 / 400.5 / 399.0 | 0 / 1 / 4 / 4 of 5 |

  The Phase 5 rule on mugla_ref would give B = 50,000 (GA 48,000, NSGA-II 45,000, PSO 20,500). NSGA-II needs ~25k to
  beat greedy's f2 and gets within 0.1 % of greedy's f1 only at ~50k; GA and PSO never reach greedy.
- **Greedy-seeded pilot** (diagnostic, mugla_ref, seeds 20–24, 20,000; greedy keys as first individual of every
  initial population): archives with points dominating greedy GA 1 of 5, NSGA-II 1 of 5; largest gains f1 −0.084 min
  (−0.46 %), f2 −8.45 min² (−2.06 %); in the other runs greedy's selection survives unimproved. A float-noise artefact
  (same selection, batch vs single evaluation, ~3e-13) first showed up as "dominating"; dominance now uses a relative
  tolerance of 1e-9.
- **District table** (`results/summary/district_stats.csv`; centroid in the OSM district polygon):

  | district | demand cells | share of w | existing heli / tower | candidates heli / engine / tower | events train / val |
  |---|---|---|---|---|---|
  | Bodrum | 503 | 0.119 | 1 / 1 | 12 / 21 / 8 | 55 / 10 |
  | Dalaman | 517 | 0.058 | 0 / 4 | 3 / 18 / 10 | 12 / 1 |
  | Datça | 333 | 0.023 | 0 / 1 | 3 / 14 / 8 | 5 / 2 |
  | Fethiye | 824 | 0.067 | 3 / 3 | 11 / 24 / 12 | 7 / 5 |
  | Kavaklıdere | 321 | 0.027 | 0 / 2 | 1 / 9 / 4 | 2 / 1 |
  | Köyceğiz | 1,026 | 0.102 | 1 / 5 | 3 / 20 / 15 | 16 / 5 |
  | Marmaris | 862 | 0.058 | 2 / 2 | 11 / 27 / 10 | 6 / 3 |
  | Menteşe | 1,474 | 0.115 | 2 / 4 | 9 / 36 / 17 | 12 / 5 |
  | Milas | 1,441 | 0.173 | 1 / 2 | 27 / 49 / 17 | 45 / 19 |
  | Ortaca | 170 | 0.021 | 0 / 0 | 6 / 6 / 3 | 9 / 0 |
  | Seydikemer | 1,224 | 0.124 | 1 / 0 | 7 / 42 / 12 | 27 / 7 |
  | Ula | 449 | 0.027 | 0 / 2 | 3 / 10 / 6 | 2 / 2 |
  | Yatağan | 639 | 0.084 | 1 / 2 | 9 / 20 / 6 | 21 / 5 |
  | (outside districts) | 39 | 0.003 | 0 / 0 | 0 / 0 / 0 | 100 / 30 |
  | total | 9,822 | 1 | 12 / 28 | 105 / 296 / 128 | 319 / 95 |

  129 of the 130 events outside the districts lie outside the province (FIRMS buffer of 15 km).
- **Tests**: dominance helpers incl. the float-noise case; greedy keys decode to the greedy selection and evaluate to
  its (f1, f2); seeded GA / NSGA-II runs evaluate the seed and log reference-point counts; district table totals equal
  the instance; Phase 5b config validation.

### Phase 5 — algorithms, tuning, budget proposal — 2026-12-07
*(Tuned NSGA-II / PSO values, proposed B and final-run numbers below are superseded by Phase 5b above.)*
- **Decisions** (decisions.md 2026-12-07, commit 497ef6a): f2 kept; f2_alt secondary metric only; pre-registered f2
  check; Deb's rules in all algorithms (penalty weight removed); tuning instance = synthetic_medium; greedy is a
  reference method reported with its evaluation count; HV reference (1.1, 1.1); PSO choices.
- **Code** (`src/wfo/algorithms/`): `runner.run(algorithm, instance, scenario, seed, budget, cfg)` for ga, nsga2, pso,
  random_search, greedy, existing_anchored. One `EvaluationCounter(B, 'raise')`, batches cut to the remaining
  budget (exactly B used, tested). External archive of feasible non-dominated points (`archive.py`); log every 500
  evaluations: archive HV, size, spreads, best weighted sum per weight vector (`metrics.py`). GA (pymoo, weighted sums)
  and PSO (own, `pso.py`, constriction, v0 = 0) run 5 interleaved sub-runs with B/5 each; NSGA-II (pymoo) one run
  with B. Deb's rules: pymoo CV-based tournament/survival, `deb.py` for PSO. Uniform random initialisation.
- **Normalisation** (fixed before any run; scenarios.yaml): 1,000 random + greedy + existing-anchored, min/max over
  the feasible ones. medium ideal (20.51, 543.5), nadir (35.70, 1181.4); mugla_ref ideal (18.29, 410.4) = greedy,
  nadir (25.78, 919.3). Fronts reach below the ideal, so HV can exceed 1.21.
- **Tuning** (medium, 10 seeds × 20,000, `results/summary/phase5_tuning.csv`, 47 s with 12 processes): GA pop 100,
  mutation 1/n; NSGA-II pop 200, 1/n; PSO swarm 100, clamp 0.2 (written to algorithms.yaml). NSGA-II pop and both
  PSO values are at the grid edge.
- **Budget study** (medium, seeds 10–19, 100,000 evaluations, `results/figures/phase5_convergence.png`): median HV
  reaches 99 % of its 100k value at GA 16,000, PSO 13,000, NSGA-II 12,000 → **proposed B = 20,000** (rounded up to a
  multiple of 5,000). Median HV at 100k: NSGA-II 1.379, GA 1.360, PSO 1.264, random search 1.133.
- **Final runs at B = 20,000** (seeds 20–29; `results/summary/phase5_summary.json`,
  `results/figures/phase5_fronts.png`, logs in `results/runs/phase5/`):

  | scenario / method | median HV (IQR) | median archive | spreads f1 / f2 | evaluations |
  |---|---|---|---|---|
  | medium NSGA-II | 1.376 (0.008) | 66.5 | 0.145 / 0.194 | 20,000 |
  | medium GA | 1.358 (0.010) | 42 | 0.285 / 0.249 | 20,000 |
  | medium PSO | 1.276 (0.017) | 28 | 0.142 / 0.205 | 20,000 |
  | medium random search | 1.104 (0.020) | 7 | 0.212 / 0.195 | 20,000 |
  | medium greedy / existing-anchored | 1.070 / 0.940 | 1 | – | 2,411 / 613 |
  | mugla_ref NSGA-II | 1.183 (0.029) | 14 | 0.007 / 0.006 | 20,000 |
  | mugla_ref GA | 1.119 (0.021) | 5 | 0.011 / 0.013 | 20,000 |
  | mugla_ref PSO | 1.026 (0.024) | 6 | 0.007 / 0.003 | 20,000 |
  | mugla_ref random search | 0.761 (0.017) | 3 | 0.036 / 0.026 | 20,000 |
  | mugla_ref greedy / existing-anchored | 1.210 / 0.767 | 1 | – | 26,966 / 8,446 |

- **Pre-registered f2 check** (medium NSGA-II, median over 10 seeds): 66.5 distinct solutions, spreads 14.5 % / 19.4 %
  → not triggered, f2 stays. mugla_ref (information only): 14 solutions, spreads 0.7 % / 0.6 %.
- **On mugla_ref greedy is the best single method**: it dominates every GA, PSO and random-search archive point;
  NSGA-II finds points greedy does not dominate in 8 of 10 runs (95 of 147 archive points; lower f2 at slightly
  higher f1), but its fronts span < 1 % of the normalised range. Greedy uses 26,966 evaluations (> B).
  On medium the algorithms beat greedy clearly (all but 1–4 archive points per method are not dominated by greedy).
- **Tests** (`tests/test_algorithms.py`): budget exact for budgets not divisible by 5 or the population; split sums to
  B; same seed → identical record; Deb pairs and pymoo GA tournament/survival + NSGA-II survival agree; archive vs
  brute force (infeasible never enters, duplicates once); HV hand-computed and = pymoo; checkpoints at multiples of
  500; interleaved = sequential; state at b = run with budget b; PSO clamp/clipping/partial steps; observer hook;
  normalisation recomputes; `--jobs` does not change results.

### Phase 4 — problem model, evaluation, conflict test, baselines — 2026-12-05
- **Phase 3 fixes** (commit e289e12): generated towers by greedy marginal coverage (empty start): w visible from the
  generated towers 54.6 % → 98.9 %, from all candidates 79.6 % → 99.2 %, 11 peaks in both sets
  (`results/figures/phase3_towers_greedy.png`); committed manifests use repo-relative paths (test scans
  `results/summary/`). Instance rebuilt; all other Phase 3 numbers unchanged.
- **Problem** (`src/wfo/model/problem.py`): random-key decoder (K largest keys per type, ties → lower index);
  t_i = δ_i + min(T_h, T_a) over the selection, δ = 2 / 10 min; f1 = Σ w t [min]; f2 = Σ w (g t)² [min²] with
  g = v·s / mean(v·s), s = exp(0.069·min(slope, 20°)), v = veg_score / mean; f2_alt = Σ w [t > 15 min]; tower
  constraint g = c − coverage, c = existing-tower coverage (mugla_ref 0.6645). `EvaluationCounter` (budgets
  `raise` / `stop`), penalty helper (weight TODO Phase 5), pymoo adapter. Instance format v3 stores slope_mean and
  veg_score per cell.
- **Speed** (real reference scenario, 9,822 cells, K = 12 / 30 / 28): 2.1 ms per single evaluation, 1.3 ms per
  solution in batches of 100 (~790 evaluations/s); medium 0.3–1.2 ms per solution in batches (single 0.5–5.7 ms).
  Timings vary with machine load (two runs).
- **Medium synthetic instance**: 50 × 50 cells of 2 km, 30 / 80 / 40 candidates (4 heli and 8 towers flagged
  existing), real travel parameters (engine 56.3 km/h × detour 1.454 and occlusion 0.537 calibrated on the real
  instance; decisions.md). Scenario `synthetic_medium`: K = 4 / 8 / 8, c = 0.348.
- **Conflict test** (`results/summary/phase4_conflict.json`, `results/figures/phase4_conflict_{mugla_ref,
  synthetic_medium}.png`); report only, no decision:

  | | mugla_ref | synthetic_medium |
  |---|---|---|
  | random solutions feasible | 9.9 % | 57.7 % |
  | ρ(f1, f2), all 1,000 / best 100 by f1 | 0.895 / 0.472 | 0.446 / 0.130 |
  | ρ(f1, f2_alt), all / best 100 | 0.377 / 0.307 | 0.429 / 0.296 |
  | pilot NSGA-II (f1, f2): distinct ND (3 seeds) | 3, 3, 4 | 9, 13, 13 |
  | (f1, f2) normalised spread f1 / f2 | 0.008–0.033 / 0.006–0.016 | 0.16–0.27 / 0.13–0.29 |
  | pilot NSGA-II (f1, f2_alt): distinct ND | 10, 9, 8 | 1, 3, 2 |
  | (f1, f2_alt) spread f1 / f2_alt | 0.09–0.27 / 0.17–0.44 | 0.00–0.01 / 0.00–0.13 |

  - On the real instance ρ(f1, f2) = 0.895 is below the 0.95 threshold of roadmap §2 item 1, but the pilot
    (f1, f2) fronts are nearly single points (spreads ≤ 3 %), while (f1, f2_alt) gives 8–10 solutions spread over
    9–44 % of the random range. On the medium instance the pattern is reversed.
  - Caveat: the pilot (pymoo defaults, 2,000 evaluations, 529 variables) is far from converged: on mugla_ref the
    greedy solution dominates every pilot (f1, f2) front. Front sizes and spreads describe the pilot, not the
    true front.
  - Structure of f2_alt: without a tower t ≥ 10 + 5 (engine setup) > 15 min, so a cell counts as reached only if a
    selected tower sees it and a vehicle arrives within 13 min. f2_alt therefore mixes tower placement with
    vehicle reach (greedy: 79.6 % of w not reached in 15 min on mugla_ref).
- **Baselines** (`results/summary/phase4_baselines.json`; run logs in `results/runs/phase4/`):

  | scenario / method | f1 [min] | f2 [min²] | f2_alt | coverage | violation | evaluations |
  |---|---|---|---|---|---|---|
  | mugla_ref random search (best feasible by f1) | 20.506 | 502.2 | 0.832 | 0.704 | 0 | 10,000 (934 feasible) |
  | mugla_ref greedy | 18.286 | 410.4 | 0.796 | 0.857 | 0 | 26,966 |
  | mugla_ref existing-anchored | 20.401 | 492.7 | 0.850 | 0.6645 | 0 | 8,446 |
  | medium random search | 22.262 | 628.4 | 0.916 | 0.519 | 0 | 10,000 (5,810 feasible) |
  | medium greedy | 20.509 | 624.9 | 0.795 | 0.579 | 0 | 2,411 |
  | medium existing-anchored | 23.627 | 574.6 | 0.937 | 0.348 | 0 | 613 |

  Greedy is feasible in both scenarios without repair. Greedy's evaluation count (one per scored addition) exceeds
  10,000 on the real instance; Phase 5/6 budgets should take that into account if greedy is compared at equal
  budget.
- **Tests**: brute force on `tiny` (all selections for four K settings) equals decode + evaluate and finds the same
  optimum; δ logic; f2 on hand-made cells (cap, no cap, McArthur doubling); f2_alt at t = T; constraint and c;
  counter (single, batch, selection, greedy scoring; raise and stop); tie-break; batch = singles; same seed → same
  random search, greedy and pilot NSGA-II; greedy replayed step by step; format v3; medium instance.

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
  - towers 128 = 28 existing OSM fire-lookout towers + 100 of 1,876 DEM peaks near roads (first build: top 100
    by visible weight; since Phase 4: greedy marginal coverage).
  - Both reported OBM bases (Milas Denizcik, Marmaris Değirmenyanı) are among the existing helibase sites.
- **Matrices** (no NaN/inf): T_h 9,822 × 105, min/median/p90/max 10.0 / 38.0 / 68.1 / 100.4 min; T_a 9,822 × 296,
  5.2 / 161.5 / 271.4 / 461.4 min; V 128 × 9,822.
- **Nearest candidate** (all candidates open): helicopter median 12.5 min (p90 16.3, max 28.9); engine median
  19.9 min (p90 43.2, max 173.8). Engine time ≤ 15 min: 28.1 % of demand cells (30.8 % of w); ≤ 30 min: 76.5 %
  (80.1 % of w). Helicopter ≤ 15 min: 83.5 % of cells (88.6 % of w).
- **Towers** (first build): 79.6 % of demand weight (77.9 % of cells) is visible from at least one tower candidate;
  existing towers alone 66.5 %, generated alone 54.6 %; a tower sees 403 cells on average. After the Phase 4 fix:
  99.2 % from any candidate, 98.9 % from the generated towers.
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
# Phase 4 (synthetic instances incl. medium, then conflict test + baselines; ~2 min)
python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all
python -m wfo.experiments.phase4 --config-dir configs
# Phase 5 (each stage ~1 min with --jobs 12; run/report need the confirmed B)
python -m wfo.experiments.phase5 normalise --check
python -m wfo.experiments.phase5 tune --jobs 12
python -m wfo.experiments.phase5 budget --jobs 12
python -m wfo.experiments.phase5 run --budget 25000 --jobs 12
python -m wfo.experiments.phase5 report --budget 25000
# Phase 5b (edges ~1 min, budget ~2 min, seeded ~1 min with --jobs 15)
python -m wfo.experiments.phase5b edges --jobs 12
python -m wfo.experiments.phase5b budget --jobs 15
python -m wfo.experiments.phase5b seeded --jobs 10
python -m wfo.experiments.phase5b districts
# Phase 6a (instances ~2 min, timing ~3 min with --jobs 10)
python -m wfo.experiments.phase6a subregions
python -m wfo.experiments.phase6a timing --jobs 10
python -m wfo.experiments.phase6a plan
python -m wfo.experiments.make_all --dry-run
# Phase 6b (instances ~2 min, gates ~1 min, run ~30 min with --jobs 10)
python -m wfo.experiments.phase6b instances
python -m wfo.experiments.phase6b instances --check
python -m wfo.experiments.phase6b gates
python -m wfo.experiments.phase6b run --jobs 10      # = make_all over the full design
python -m wfo.experiments.phase6b report
# Phase 6c (uniform-instances ~3 min, run ~9 min with --jobs 10, report ~20 s, timing ~5 min alone)
python -m wfo.experiments.phase6c uniform-instances --write-config   # --check: recompute and compare only
python -m wfo.experiments.phase6c run --jobs 10      # make_all: uniform-w control + scale case (+ greedy)
python -m wfo.experiments.make_all --dry-run         # full design: 1,554 runs complete
python -m wfo.experiments.phase6c timing             # run with nothing else running
python -m wfo.experiments.phase6c report
# Phase 6d (prepare ~2 min, run ~20 min with --jobs 10, report ~1 min)
python -m wfo.experiments.phase6d prepare            # reproduction check, changed instances, bounds, gates
python -m wfo.experiments.phase6d run --jobs 10
python -m wfo.experiments.phase6d report
# Phase 7 (no runs; ~2 min): every table and figure from the run files
python -m wfo.experiments.make_all --report
```

## Left to do
- Refresh `wildfire-opt_results_runs.zip` in the data-v1 release with the 21 recomputed R2_high_uw run files.
- Replace/extend the existing facilities with the official OGM locations when they arrive, and rebuild Phase 3.
- Write the course report and the paper from `results/summary.md` (methods must state the ★ deviations).
- Optional: recreate the env from environment-min.yml so scipy/pyarrow come from conda-forge, and check that `make_all --report` reproduces the tables.
- Check the exact Van Wagner (1969) citation before the paper.
- K_a: every Phase 6 K_a derives from the mugla_ref placeholder 30.
- When available: compare CORINE V20 (Earth Engine) with the official 20u1 GeoTIFF; compare the FIRMS country files with the FIRMS archive; add the Kaggle files for the cross-check.

## Open questions
- **Uniform-w test reading**: decided (decisions.md 2026-12-10, Phase 6d): Phase 7 adds event-level Wilcoxon tests
  and a bootstrap over events as post hoc analyses; the seed-level Mann–Whitney results are described as
  consistency across optimiser runs.
- **Grid 2 km**: left out (decisions.md 2026-12-12); a limitation.
- **Reference sets at low/base levels**: the tower-anchored reference solutions use exactly the existing towers
  (K_t = existing), so the nadir there reflects helibase/engine variation only; HV is still comparable within an
  instance.
- **Engine reach**: long off-road legs where OSM maps no road (111 demand cells > 4 km from a road vertex, 65 in
  Köyceğiz) make the nearest-engine time up to 174 min; check OSM track coverage against official forest-road data
  if it can be obtained.
- **Real-instance fronts are narrow**: on mugla_ref the NSGA-II fronts span ~1 % of the normalised range, GA and
  PSO never reach greedy within 100,000 evaluations, and NSGA-II beats greedy only after ~25–50k (Phase 5b). Seeding
  with greedy helps in 1 of 5 runs per algorithm. Phase 6c scale case (20 seeds, B = 50,000): NSGA-II dominates
  greedy in 3 of 20 runs; greedy (26,966 evaluations) still has the lowest validation mean t. Reported as a
  descriptive scale finding (decisions.md 2026-12-09, Phase 6c).
- **Grid edges**: after the Phase 5b check, NSGA-II pop (400) and PSO clamp (0.3) are again at the edge of the values
  tried; swarm 200 with clamp 0.3 was not tried.
- **Feasibility**: only 9.9 % of random solutions meet the tower constraint on mugla_ref (c = existing coverage with
  K_t = existing count); algorithms need constraint handling that works with few feasible random starts.
- **Helibase block 10 km** (105 candidates incl. 12 existing) and engine spacing 7 km (296) were chosen to hit the
  target ranges (decisions.md); confirm.
- **★ deviations** (baseline w; statistical tests): not reported to the instructor; treated as accepted and to be
  stated with reasons in the methods sections (decisions.md 2026-12-09).
- **Slope and vegetation** are out of w; Phase 4 may use them in A(t) as a cell-specific growth rate (option in
  decisions.md). Phase 6 sensitivity: h ∈ {3, 8} km, ε = 0.25, and the old weighted form.
- **Synthetic helicopter times barely vary** on the 14 km `small` grid (T_h 10.1–14.8 min); the medium instance
  (T_h 10.1–66.0 min) is the one to use for Phase 5 development.
- Sub-regions (Milas/Yatağan suggested) are decided in Phase 6; district polygons are in `data/processed/admin.gpkg`.
