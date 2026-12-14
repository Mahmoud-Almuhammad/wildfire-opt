# X3_synthetic_medium_f1_gap: f1 gap to the exact optimum on synthetic_medium (review)

- post hoc (review 2026-12-14); synthetic instance only (illustration of the method, not a result about Muğla)
- synthetic_medium: 2500 cells, 30 + 80 + 40 candidates, K = (4, 8, 8); the tuning instance of Phase 5 (decisions.md 2026-12-07)
- GA/PSO/NSGA-II: tuned settings (algorithms.yaml), B = 50000, seeds [100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119]; value = the lowest f1 in each run's final archive
- multistart_swap: greedy + swaps, then random starts + swaps until B evaluations; greedy and greedy_swap are deterministic (budget column = their evaluation count)
- milp_f1: HiGHS via scipy.optimize.milp, status 'Optimization terminated successfully. (HiGHS Status 7: Optim', solve time 162 s; gap_pct = 100 (f1 - optimum) / optimum

| label | instance | method | runs | budget | f1_best_median | f1_best_min | f1_best_max | gap_pct_median | runs_at_optimum |
|---|---|---|---|---|---|---|---|---|---|
| post hoc (review 2026-12-14) | synthetic_medium | nsga2 | 20 | 50000 | 20.49 | 20.46 | 20.66 | 0.185 | 4 |
| post hoc (review 2026-12-14) | synthetic_medium | ga | 20 | 50000 | 20.65 | 20.56 | 20.87 | 0.9521 | 0 |
| post hoc (review 2026-12-14) | synthetic_medium | pso | 20 | 50000 | 21.25 | 20.87 | 21.59 | 3.885 | 0 |
| post hoc (review 2026-12-14) | synthetic_medium | multistart_swap | 20 | 50000 | 20.46 | 20.46 | 20.46 | 1.737e-14 | 20 |
| post hoc (review 2026-12-14) | synthetic_medium | greedy | 1 | 2411 | 20.51 | 20.51 | 20.51 | 0.2623 | 0 |
| post hoc (review 2026-12-14) | synthetic_medium | greedy_swap | 1 | 7092 | 20.46 | 20.46 | 20.46 | 1.737e-14 | 1 |
| post hoc (review 2026-12-14) | synthetic_medium | milp_f1 | 1 | – | 20.46 | 20.46 | 20.46 | 0 | 1 |
