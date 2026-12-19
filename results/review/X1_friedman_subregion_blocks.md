# X1_friedman_subregion_blocks: Friedman and Nemenyi with the 4 sub-regions as blocks (review)

- post hoc (review 2026-12-14); decided after all Phase 6-7 results were known; does not replace T4 (pre-registered)
- blocks = the 4 sub-regions (R1-R4); the 3 resource levels of a sub-region share demand cells, candidates, travel times and validation events, so they are not independent blocks
- statistic = median final-archive HV over 20 seeds (main arm), source results/tables/S3_hv_descriptive.csv
- level_*: one Friedman per resource level (N = 4); subregion_mean_rank: ranks averaged over the 3 levels of each sub-region (N = 4)
- p_exact: exact Friedman p by enumeration of the (k!)^N rank configurations (only for untied ranks)
- Nemenyi CD at N = 4: 1.657; with N = 4 a Wilcoxon or sign test cannot reach p < 0.125 (two-sided)

| label | analysis | test | n_blocks | k | chi2 | p_asymptotic | p_exact | a | b | rank_difference | cd | significant |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| post hoc (review 2026-12-14) | level_low | Friedman | 4 | 3 | 8 | 0.01832 | 0.00463 | – | – | – | – | yes |
| post hoc (review 2026-12-14) | level_low | Nemenyi | 4 | 3 | – | – | – | nsga2 | ga | 1 | 1.657 | no |
| post hoc (review 2026-12-14) | level_low | Nemenyi | 4 | 3 | – | – | – | nsga2 | pso | 2 | 1.657 | yes |
| post hoc (review 2026-12-14) | level_low | Nemenyi | 4 | 3 | – | – | – | ga | pso | 1 | 1.657 | no |
| post hoc (review 2026-12-14) | level_base | Friedman | 4 | 3 | 8 | 0.01832 | 0.00463 | – | – | – | – | yes |
| post hoc (review 2026-12-14) | level_base | Nemenyi | 4 | 3 | – | – | – | nsga2 | ga | 1 | 1.657 | no |
| post hoc (review 2026-12-14) | level_base | Nemenyi | 4 | 3 | – | – | – | nsga2 | pso | 2 | 1.657 | yes |
| post hoc (review 2026-12-14) | level_base | Nemenyi | 4 | 3 | – | – | – | ga | pso | 1 | 1.657 | no |
| post hoc (review 2026-12-14) | level_high | Friedman | 4 | 3 | 8 | 0.01832 | 0.00463 | – | – | – | – | yes |
| post hoc (review 2026-12-14) | level_high | Nemenyi | 4 | 3 | – | – | – | nsga2 | ga | 1 | 1.657 | no |
| post hoc (review 2026-12-14) | level_high | Nemenyi | 4 | 3 | – | – | – | nsga2 | pso | 2 | 1.657 | yes |
| post hoc (review 2026-12-14) | level_high | Nemenyi | 4 | 3 | – | – | – | ga | pso | 1 | 1.657 | no |
| post hoc (review 2026-12-14) | subregion_mean_rank | Friedman | 4 | 3 | 8 | 0.01832 | 0.00463 | – | – | – | – | yes |
| post hoc (review 2026-12-14) | subregion_mean_rank | Nemenyi | 4 | 3 | – | – | – | nsga2 | ga | 1 | 1.657 | no |
| post hoc (review 2026-12-14) | subregion_mean_rank | Nemenyi | 4 | 3 | – | – | – | nsga2 | pso | 2 | 1.657 | yes |
| post hoc (review 2026-12-14) | subregion_mean_rank | Nemenyi | 4 | 3 | – | – | – | ga | pso | 1 | 1.657 | no |
