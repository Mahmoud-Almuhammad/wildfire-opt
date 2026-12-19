# Results synthesis for the paper (Phase 7, 2026-12-12)

Wildfire response-resource siting in Muğla (helibases, fire-engine standby points, lookout towers): GA, PSO and
NSGA-II under equal evaluation budgets. This file collects every result needed to write the paper. Labels:
**[pre-registered]** fixed before the runs it uses (decisions.md, phase6.yaml); **[post hoc]** decided after earlier
results were seen (decisions.md 2026-12-10, Phase 6d item 1); **[exploratory]** no test; **[descriptive]** no test,
reported for context. Every number names its source file. Tables are in `results/tables/` (CSV + Markdown),
figures in `results/figures/paper/` (PDF + PNG); all of them are rebuilt from the run files by
`python -m wfo.experiments.make_all --report`.

## 1. Data and instances

- **Region and grid** [descriptive]: Muğla province (13 districts, OSM), projected CRS EPSG:32635; 1 km grid with
  12,424 land cells, of which 9,822 are demand cells (forest share ≥ 0.30). Source:
  `results/summary/phase2_manifest.json` (summary.n_grid_cells, n_demand_cells).
- **Fires** [descriptive]: NASA FIRMS VIIRS S-NPP, 2012–2025, filtered and grouped into events. Training 2012–2021:
  3,711 detections, 319 events (KDE of event points for w); validation 2022–2025: 830 detections, 95 events in the
  15 km buffer, never used to build w. Source: `phase2_manifest.json` (points_train/val, events_train/val).
- **Risk weight w** [descriptive; ★ deviation, §5]: w = 0.5 · (event KDE share, h = 5 km) + 0.5 · uniform over
  demand cells. Source: decisions.md 2026-12-05 (Phase 2 baseline risk weight); `configs/risk.yaml`.
- **Candidates and existing sites** [descriptive]: 105 helibase, 296 engine and 128 tower candidates; 12 existing
  helibases and 28 existing towers in the province. Source: `results/tables/T1_instances.csv` (mugla_ref row).
- **Instances** [descriptive]: 4 sub-regions (district groups R1 West, R2 North, R3 South, R4 East) × 3 resource
  levels (low = cut in helibases and engines, base = existing network size, high = expansion) = 12 test instances;
  the full province (mugla_ref) is a separate scale case. Per instance: 1,953–2,744 demand cells, 111–154 decision
  variables, K_h 1–6, K_a 3–13, K_t 3–15, tower constraint c = coverage of the existing towers (0.51–0.79). Source:
  `results/tables/T1_instances.csv`; figure `F1_study_area`.
- **Validation events per sub-region** [descriptive]: 2022–2025 events in the districts / mapped to a demand cell:
  R1 29/24, R2 11/10, R3 12/12, R4 13/10 (56 used of 65 in the province). Source: `T1_instances.csv`
  (events_val, events_val_used).
- **Algorithms and budget** [pre-registered]: tuned on a synthetic instance (Phase 5/5b); B = 50,000 objective
  evaluations per run; 20 seeds (100–119) per algorithm and instance; settings in `results/tables/T2_settings.csv`.

## 2. Pre-registered results

### 2.1 Main comparison (final archive HV; phase6.yaml statistics)
- **Per instance** [pre-registered]: Mann–Whitney U with Holm over the 3 pairs: all 36 pairwise differences are
  significant (largest Holm p = 1.6e-05, GA vs PSO). A12 (first vs second of the pair): GA vs PSO 0.90–1.00, GA vs
  NSGA-II 0.0025–0.11, PSO vs NSGA-II 0–0.026, i.e. NSGA-II > GA > PSO on every instance. Source:
  `results/tables/T3_tests.csv` (family main); figure `F2_hv_boxes`.
- **Across instances** [pre-registered]: Friedman on the 12 × 3 median HVs: χ² = 24.0, p = 6.1e-06; mean ranks
  NSGA-II 1.00, GA 2.00, PSO 3.00; Nemenyi CD = 0.957 (α = 0.05), so every pair differs (rank differences 1, 1, 2).
  Source: `results/tables/T4_friedman_nemenyi.csv`; figure `F3_cd_diagram`.
- **Reading**: the ranking is complete (identical on all 12 instances), so the Friedman statistic is at its maximum
  for k = 3, N = 12; the CD margin for the adjacent pairs is small (1.00 vs 0.957).

### 2.2 Secondary: greedy-seeded vs unseeded NSGA-II
- [pre-registered] Mann–Whitney U per instance, Holm over the 12 instances: significant on 5 of 12 (R1_high, R3_low,
  R3_high, R4_base, R4_high), in every case with **lower** HV for the seeded arm (A12 0.05–0.24); on the other 7 no
  difference (A12 0.31–0.59). The seeded arm's budget is B minus greedy's evaluations. Source: `T3_tests.csv`
  (family secondary). Seeding with greedy does not help NSGA-II at this budget.

### 2.3 Validation, NSGA-II vs the existing layout at the base level (Phase 6c)
- [pre-registered: event-level Wilcoxon signed-rank, base level] NSGA-II median-run min-f1 solution vs the existing
  layout, per event t(NSGA-II) − t(existing): pooled over the 4 base instances n = 56, mean difference −2.73 min,
  p = 0.00042; per instance (unadjusted, as pre-registered): R1 p = 0.012 (n 24), R2 0.19 (n 10), R3 0.44 (n 12),
  R4 0.049 (n 10). Per-instance n is small. Source: `results/tables/T5_validation.csv` (pair nsga2_vs_existing,
  base rows); `results/summary/phase6c_summary.json` (report.paired).
- [pre-registered, Phase 6c, read as consistency across optimiser runs] Seed-level Mann–Whitney of validation mean t,
  risk-w vs uniform-w NSGA-II (20 runs each): risk-w lower on all 12 instances (Holm p ≤ 0.0084). The 20 seeds
  collapse to few distinct solutions, so this measures consistency across optimiser runs, not evidence about other
  samples of fires (decisions.md 2026-12-10, Phase 6d item 1). Source: `results/summary/phase6c_uniform_w.csv`;
  columns seed_level_* in `T5_validation.csv`.

## 3. Post hoc results (decisions.md 2026-12-10 Phase 6d item 1; details 2026-12-12)

Median-run min-f1 solutions (Phase 6c rule); per-event differences a − b (negative = a faster); bootstrap 10,000
resamples of events within each sub-region, percentile 95 % CI; Holm across instances within each pair; pooled =
the 4 base instances (n = 56, unadjusted). Source for every number: `results/tables/T5_validation.csv`; figure
`F6_validation` (per-solution means with CIs).

| pair (a vs b) | pooled mean t a / b [min] | pooled diff [95 % CI] | pooled Wilcoxon p | per-instance Holm-significant |
|---|---|---|---|---|
| risk-w vs uniform-w NSGA-II | 18.57 / 20.17 | −1.61 [−2.71, −0.53] | 0.025 | 0 of 12 (smallest Holm p 0.073) |
| risk-w vs uniform-w greedy | 19.05 / 20.60 | −1.54 [−2.75, −0.40] | 0.042 | 0 of 12 |
| NSGA-II vs existing layout | 18.57 / 21.30 | −2.73 [−4.05, −1.46] | 0.00042 | 0 of 8 (smallest Holm p 0.094) |
| greedy vs existing layout | 19.05 / 21.30 | −2.24 [−3.58, −0.89] | 0.0021 | 0 of 8 |

- **Risk weights generalise, modestly**: pooled over the base instances, the risk-weighted solutions reach the
  2022–2025 events about 1.5–1.6 min faster than the uniform-w solutions (both CIs exclude 0), for NSGA-II and for
  greedy. Per instance the evidence is weak (n = 10–24): the bootstrap CI excludes 0 on R1_low, R2_low and R4_high
  for NSGA-II, and on R4_low for greedy; on R2_low uniform-w greedy is faster (CI above 0); on R3_high the two NSGA-II
  solutions give identical times at every event. This qualifies the seed-level result of §2.3 (all 12 significant).
- **Optimised layouts vs the existing layout**: NSGA-II and greedy are faster than the existing layout on the pooled
  base events (CIs exclude 0); per instance the CI excludes 0 for NSGA-II on R1_base, R2_high and R4_base and for
  greedy on R1_base and R4_base; no per-instance test survives Holm.
- **Secondary (shares within 15 and 20 min)**: pooled differences in the share within 15 min have CIs that include
  0 for all four pairs (e.g. NSGA-II vs existing +0.071 [−0.036, +0.179]); within 20 min the CIs exclude 0 for
  greedy risk vs uniform (+0.161 [+0.054, +0.286]), NSGA-II vs existing (+0.232 [+0.107, +0.357]) and greedy vs
  existing (+0.250 [+0.125, +0.375]), not for NSGA-II risk vs uniform (+0.089 [−0.018, +0.196]).

## 4. Descriptive and exploratory results

- **Random search** [descriptive]: lowest median HV on every instance (`results/tables/S3_hv_descriptive.csv`).
- **Anytime** [exploratory]: at 10k, 25k and 50k evaluations the ranking by median HV is NSGA-II > GA > PSO > random
  search on all 12 instances; most of the gain happens by 25k (`results/tables/S1_anytime.csv`; figure
  `F4_anytime_hv`).
- **Fronts** [descriptive]: on R4_base the pooled NSGA-II front of 20 runs has 23 points and dominates the GA and
  PSO fronts (every GA, PSO and random-search front point is dominated by an NSGA-II front point); greedy and the
  existing layout lie above the fronts (figure `F5_fronts_R4_base`; run files in results/runs/phase6).
- **Existing layout, in-sample** [descriptive]: on the 8 base and high instances NSGA-II's best f1 is 0.8–14.9 % and
  its best f2 4.7–25.7 % lower than the existing layout's (decisions.md 2026-12-10, Phase 6c results;
  `results/summary/phase6c_existing.csv`). Maps: figures `F7_map_R1_base` … `F7_map_R4_base`.
- **Scale case mugla_ref** [descriptive only: it set B and enters no test]: median HV NSGA-II 1.219, GA 1.149, PSO
  1.036, random search 0.794; NSGA-II dominates greedy in 3 of 20 runs, GA and PSO in none; on the 56 province
  validation events greedy has the lowest mean t (17.43 min; NSGA-II 18.09, existing layout 20.81). At province
  scale greedy is hard to beat. Source: `results/tables/S2_scale_case.csv`.
- **Sensitivity** [descriptive; 11 one-at-a-time scenarios + threshold re-evaluation, 4 base instances, 10 seeds]:
  the ranking NSGA-II > GA > PSO > random is kept in all 48 scenario-instance pairs (Kendall τ-b = 1); greedy beats
  the existing layout on validation in 48/48, NSGA-II in 47/48 (exception: the earlier weighted w form on R3_base,
  −0.6 %). Validation gains of NSGA-II over the existing layout per scenario (median over instances) range from
  3.3 % (detection-based density) to 17.8 % (δ_none = 15 min). The earlier w form and the detection-based density
  move the solution most (Jaccard means 0.34–0.63 per type) and give the largest regret (in-sample f1 up to 5.7 %);
  under both the main solution is faster on the validation events than the scenario's own (−2.7 to −14.2 %). Source:
  `results/tables/T6_sensitivity.csv`, `results/summary/phase6d_sensitivity.csv`, `phase6d_regret.csv`; figure
  `F8_sensitivity`.
- **Timing** [descriptive; one worker, nothing else running, i7-13620H, 10 cores, 31.8 GB, Python 3.11.18, numpy
  2.4.6]: median seconds per run of 50,000 evaluations, R1_low / R4_high / mugla_ref: GA 4.0 / 5.2 / 18.0, PSO 1.5 /
  2.4 / 12.8, NSGA-II 5.3 / 6.8 / 23.8, random search 1.1 / 2.4 / 15.3; greedy 0.005 / 0.023 / 0.31 s (691 / 3,455 /
  26,966 evaluations). Source: `results/tables/T7_timing.csv`.

## 5. Deviations from the original plan, with reasons

- **★ Statistical tests** (decisions.md 2026-11-11): the proposal named Wilcoxon (pairwise) and Friedman (multiple).
  Replaced by Mann–Whitney U + Holm + A12 per instance and Friedman + Nemenyi across 12 instances. Reason
  (roadmap §2 item 4): the signed-rank test needs paired data and independent runs are not paired; Friedman works
  over blocks (problem instances), and 2–3 scenarios give too few blocks. Not reported to the instructor; treated as accepted and stated in the
  methods (decisions.md 2026-12-09, Phase 5b).
- **★ Risk weight w** (decisions.md 2026-12-05): the proposal's w combined FIRMS density, slope and vegetation.
  Replaced by event-KDE density (h = 5 km) + 50 % uniform background after an out-of-sample calibration (Phase 2b):
  the original form was no better than uniform on held-out events. Slope still enters the burned-area proxy f2. The
  original form is a sensitivity scenario (§4).
- **Experimental design**: the proposal planned one pilot region with 2–3 resource scenarios; the study uses 4
  sub-regions × 3 resource levels (12 instances) so that the across-instance Friedman test has enough blocks
  (decisions.md 2026-12-09, Phase 6a). Sub-regions are treated as independent planning units.
- **Corrected count rule** (decisions.md 2026-12-09, Phase 6b): the first scaling rule made K_t smaller than the
  existing tower count while c was the coverage of all existing towers, so 4 instances were infeasible by
  construction; replaced by a rule anchored on the existing network (towers never below the existing count).
- **Budget**: B = 50,000 from the Phase 5b budget check on mugla_ref (NSGA-II reached 92.5 % of its 100k HV at 20k,
  99.5 % at 50k), replacing the 25,000 proposed from the synthetic tuning instance; mugla_ref therefore enters no
  test (decisions.md 2026-12-09, Phase 6a).
- **Post hoc event-level analyses** (decisions.md 2026-12-10, Phase 6d item 1): the 20 seeds reach few distinct
  outcomes (NSGA-II's min-f1 solutions give 2–8 distinct validation mean t values per instance, the uniform-w control
  1–10), so seed-level tests treat optimiser repetitions as independent samples; the event-level Wilcoxon tests and
  bootstrap CIs of §3 were added and are labelled post hoc. Exception: the pooled event-level Wilcoxon of NSGA-II vs
  the existing layout at the base level (p = 0.00042) was pre-registered in Phase 6c (§2.3); its bootstrap CI and
  every other pair in §3 are post hoc. (Clarified in the review of 2026-12-14; in the paper, label the test and its
  CI separately.)
- **Grid 2 km sensitivity left out** (decisions.md 2026-12-12): code cost, and at 2 km the helibase candidate cells
  and the event-to-cell mapping change, so the pre-registered comparisons would not hold.
- **Metrics not reported**: the roadmap's worst-case response time is not among the Phase 6–7 outputs; coverage
  within T is reported as f2_alt (in-sample) and as the share of validation events within 15 / 20 min.

## 6. Limitations

- **Small validation samples**: 10–24 validation events per sub-region (56 pooled at the base level); per-instance
  tests have little power and none survives Holm (§3). Levels of the same sub-region share their events.
- **Independent sub-regions**: facilities outside a sub-region are ignored; existing sites may serve beyond their
  sub-region, and the existing layout may reflect constraints the model does not include (airports, water access,
  land ownership).
- **Placeholder engine count**: every K_a derives from K_a = 30 for the province (no OGM data on standby points);
  the existing layout fixes the existing helibases and towers but chooses its engines greedily, so it is not the
  real engine deployment.
- **FIRMS detection limits**: VIIRS 375 m detections miss small and short fires and some detections are not
  wildfires despite the filters; events are grouped detections, and 2021 dominates the training detections (82 %)
  though not the events (15 %) (`phase2_manifest.json`, peak_train_year_share).
- **Model scope**: response time is a travel-time proxy (fixed speeds, setup times, a detection delay set by tower
  coverage); f2 is a burned-area proxy, not a fire-spread model. One-at-a-time sensitivity does not cover parameter
  interactions.
- **Single province** and one 1 km grid; the scale case shows that the algorithms' advantage over greedy at
  sub-region scale does not carry over to the province at B = 50,000.
- **In-sample gains** over the existing layout are conditional on the model; HV of single solutions (greedy, the
  existing layout) is never compared with archive HV.

## 7. Review additions (post hoc, 2026-12-14; docs/review.md)

Decided after every result above was known; none of this replaces a pre-registered result. Source for every number:
`results/review/` (`review_summary.json` and the tables named below). Corrected on 2026-12-19
(`results/review/review_check.md`): the NSGA-II f1 gap now uses the main arm, the MILP times name the machine and
the thread setting, X3 was rerun in the `wildfire` environment, and the 93-engine analysis was added.

- **Friedman with sub-region blocks** [post hoc (review)]: the 3 levels of a sub-region share demand cells,
  candidates, travel times and validation events, so the 12 instances are not 12 independent blocks. With the 4
  sub-regions as blocks (per level, or on ranks averaged over the levels) the ranking is still complete: χ² = 8.0,
  asymptotic p = 0.018, exact p = 6/1296 = 0.0046; Nemenyi CD = 1.657 at N = 4, so only NSGA-II vs PSO (rank
  difference 2) exceeds it, not the adjacent pairs (1). Source: `results/review/X1_friedman_subregion_blocks.csv`.
- **Gap to the exact f1 optimum, synthetic illustration** [post hoc (review); synthetic_medium, not Muğla]: MILP
  optimum f1 = 20.455 (HiGHS, proven; 148 s on one core of an Intel i7-13620H). Median over 20 seeds of each run's
  best f1 at B = 50,000 (`wildfire` environment, numpy 2.4.6): NSGA-II +0.26 % above the optimum (2 of 20 runs at
  it), GA +1.13 % (0 of 20), PSO +3.6 % (0 of 20); the review machine (numpy 2.5.3) gave +0.19 % (4 of 20), +0.95 %
  and +3.9 %; greedy +0.26 %;
  greedy + swap reaches the optimum with 7,092 evaluations; the equal-budget multi-start swap search reaches it in
  20 of 20 runs. GA and PSO spend about one fifth of B on the f1-heavy weight vector, so their f1 gap partly
  reflects the weighted-sum design. Source: `results/review/X3_synthetic_medium_f1_gap.csv`.
- **Gap to the exact f1 optimum on the 12 test instances** [post hoc (review)]: the f1 MILP solved all 12 instances
  to proven optimality in 79–182 s each (HiGHS restricted to one core, Intel i7-13620H; `results/review/
  X_exact_gaps.csv`; 80–179 s in the X2 run). Median over 20 seeds of each run's best f1 (main arm), gap to the
  optimum across the 12 instances (min / median / max): NSGA-II 0.00 / 0.07 / 0.13 %, GA 0.24 / 0.53 / 0.77 %,
  PSO 0.85 / 1.44 / 2.39 %; greedy 0.23 / 1.11 / 4.51 %. Runs whose best f1 is the optimum: NSGA-II 60 of 240,
  GA 4, PSO 1. Greedy + swap (one deterministic run, 2,000–8,000 evaluations) 0.00 / 0.03 / 3.05 % (R1_base 3.05 %,
  R2_low 0.51 %, R2_high 0.32 %, the other 9 within 0.08 %). The equal-budget multi-start swap search
  (B = 50,000): 0.00 / 0.00 / 0.08 %, at the optimum in 154 of 240 runs, and no worse than NSGA-II's median on 11
  of 12 instances (R2_high 0.08 % vs 0.07 %). Reading: among the three metaheuristics NSGA-II is also the best on f1
  alone, but at sub-region size f1 can be solved exactly in minutes, so a metaheuristic is not needed for f1; the
  case for metaheuristics rests on the bi-objective front (f1, f2) and the province scale. Source:
  `results/review/X2_f1_optimality_gap.csv`, `results/review/review_baselines.json`.
- **93 fire engines** [post hoc (check of the review, 2026-12-19)]: the Governor's 93 engines distributed with the
  K_a rule give 27, 21, 20 and 25 engines on R1–R4 base. On the 56 pooled validation events of the base instances
  the existing layout (real helibases and towers, engines by greedy) has mean t 21.30 min with 30 engines and 20.37
  min with 93 (0.92 min less); keeping the real helibases and towers and optimising only the engines exactly gives
  the same means (the greedy engine sites in 6 of 8 cases); the exact f1 optimum with all three types free gives
  18.55 and 18.33 min. Difference to the existing layout: −2.75 min (95 % CI −4.02 to −1.50; Wilcoxon p = 0.0003)
  with 30 engines and −2.05 min (−3.38 to −0.77; p = 0.008) with 93; share within 20 min 46 → 71 % and 50 → 71 %.
  Bootstrap as in T5 (resampled within sub-regions, seed 0). Source: `results/review/X_engines93.csv`,
  `results/review/review_check.md`.
- **Additional limitations raised in the review**: (1) the existing layout uses 28 towers and K_a = 30 for the
  province, while the Governor of Muğla reported 36 towers (17 with cameras), 5 more camera points and 93 fire
  engines on 2026-07-20, so the gain over the existing layout is likely an upper bound; (2) VIIRS S-NPP detected
  1.3 % of OGM-recorded fires under 1 ha and 25.6 % of those over 10 ha in Türkiye (Coşkuner 2022, iForest,
  doi 10.3832/ifor3754-015), so validation events stand for larger, escaped fires rather than ignitions; (3) OGM's
  documented initial-attack target is 10 min, the 15 min threshold is the model's planning value
  (`configs/scenarios.yaml` notes); (4) no wind, no resource capacity and no simultaneous fires.
