# S2_scale_case: scale case mugla_ref

- descriptive only: mugla_ref set B in Phase 5b and enters no test
- source: results/summary/phase6c_scale_mugla_ref.csv
- greedy and the existing layout are single solutions: their HV is not comparable with archive HV (decisions.md 2026-12-09, Phase 6c)

| label | instance | arm | algorithm | runs_complete | hv_median | f1_min_median | f2_min_median | archive_size_median | runs_dominating_greedy | runs_mutually_nondominated_greedy | evaluations_median | val_mean_t_min_f1_median | val_share_within_threshold_min_f1_median | n_events |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| descriptive only (mugla_ref set B; no test) | mugla_ref | greedy | greedy | 1 | 1.21 | 18.29 | 410.4 | 1 | – | – | 26966 | 17.43 | 0.3036 | 56 |
| descriptive only (mugla_ref set B; no test) | mugla_ref | scale | ga | 20 | 1.149 | 18.64 | 416.2 | 5.5 | 0 | 1 | 50000 | 18.37 | 0.2321 | 56 |
| descriptive only (mugla_ref set B; no test) | mugla_ref | scale | pso | 20 | 1.036 | 19.11 | 438.3 | 8 | 0 | 0 | 50000 | 18.74 | 0.2143 | 56 |
| descriptive only (mugla_ref set B; no test) | mugla_ref | scale | nsga2 | 20 | 1.219 | 18.36 | 402.2 | 22 | 3 | 19 | 50000 | 18.09 | 0.2321 | 56 |
| descriptive only (mugla_ref set B; no test) | mugla_ref | scale | random_search | 20 | 0.7937 | 20.22 | 490.4 | 2 | 0 | 0 | 50000 | 19.92 | 0.1786 | 56 |
| descriptive only (mugla_ref set B; no test) | mugla_ref | scale_existing | existing_anchored | 1 | 0.7672 | 20.4 | 492.7 | 1 | – | – | 8446 | 20.81 | 0.1964 | 56 |
