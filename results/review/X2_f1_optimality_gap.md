# X2_f1_optimality_gap: Gap to the exact f1 optimum (review)

- post hoc (review 2026-12-14); f1 only (the risk-weighted mean response time, min); the comparison of GA/PSO/NSGA-II in the paper is on archive HV and stays as pre-registered
- f1_opt_or_best: f1 of the MILP solution (HiGHS via scipy.optimize.milp, mip_rel_gap 1e-6); optimal if milp_optimal, otherwise the best found within the time limit, with f1_lower_bound
- milp_time_s: solver wall time on the machine that ran the command (see review_summary.json)
- gap_pct = 100 (f1 - lower bound) / lower bound; the lower bound is the optimum when milp_optimal
- ga/pso/nsga2/greedy_median: median over 20 seeds of each run's best f1, from results/summary/phase6b_sanity.csv (main arm for GA/PSO/NSGA-II, B = 50,000; 6 decimals)
- greedy_swap: greedy + best-improvement same-type swaps to a local optimum (Teitz and Bart 1968)
- multistart_swap_median: greedy + swaps, then random starts + swaps until B = 50000 evaluations; median over seeds [100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119]
- runs_at_optimum_*: runs whose best f1 equals the proven optimum (relative tolerance 1e-9); GA/PSO/NSGA-II from the run files results/runs/phase6/main (empty if the run files are absent)

| label | instance | milp_status | milp_optimal | f1_opt_or_best | f1_lower_bound | milp_time_s | f1_nsga2_median | gap_pct_nsga2_median | f1_ga_median | gap_pct_ga_median | f1_pso_median | gap_pct_pso_median | f1_greedy_median | gap_pct_greedy_median | f1_greedy_swap | gap_pct_greedy_swap | f1_multistart_swap_median | gap_pct_multistart_swap_median | runs_at_optimum_nsga2 | runs_at_optimum_ga | runs_at_optimum_pso | runs_at_optimum_multistart_swap |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| post hoc (review 2026-12-14) | R1_low | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 22.47 | 22.47 | 91.68 | 22.47 | 8.31e-07 | 22.52 | 0.2412 | 22.66 | 0.8503 | 22.61 | 0.616 | 22.47 | 0 | 22.47 | 0 | 19 | 4 | 1 | 20 |
| post hoc (review 2026-12-14) | R1_base | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 20.21 | 20.21 | 79.79 | 20.21 | -9.481e-07 | 20.32 | 0.586 | 20.6 | 1.958 | 21.06 | 4.24 | 20.82 | 3.054 | 20.21 | 0 | 14 | 0 | 0 | 18 |
| post hoc (review 2026-12-14) | R1_high | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 17.91 | 17.91 | 177.7 | 17.91 | 0.03933 | 18.01 | 0.601 | 18.18 | 1.547 | 18.04 | 0.7301 | 17.91 | 0.02929 | 17.91 | 0.02929 | 0 | 0 | 0 | 3 |
| post hoc (review 2026-12-14) | R2_low | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 19.44 | 19.44 | 104.3 | 19.45 | 0.08135 | 19.55 | 0.5623 | 19.62 | 0.9368 | 20.04 | 3.084 | 19.54 | 0.511 | 19.44 | 3.655e-14 | 8 | 0 | 0 | 19 |
| post hoc (review 2026-12-14) | R2_base | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 18.23 | 18.23 | 90.01 | 18.24 | 0.0881 | 18.31 | 0.4497 | 18.42 | 1.083 | 18.45 | 1.242 | 18.23 | 0 | 18.23 | 0 | 3 | 0 | 0 | 20 |
| post hoc (review 2026-12-14) | R2_high | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 16.66 | 16.66 | 92.69 | 16.67 | 0.07044 | 16.73 | 0.3865 | 16.88 | 1.335 | 16.89 | 1.353 | 16.72 | 0.3247 | 16.68 | 0.08171 | 0 | 0 | 0 | 1 |
| post hoc (review 2026-12-14) | R3_low | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 20.73 | 20.73 | 133.7 | 20.74 | 0.04669 | 20.85 | 0.5458 | 20.98 | 1.193 | 20.94 | 0.9757 | 20.74 | 0.01987 | 20.73 | 0 | 1 | 0 | 0 | 19 |
| post hoc (review 2026-12-14) | R3_base | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 19.15 | 19.15 | 124.9 | 19.17 | 0.1193 | 19.3 | 0.7741 | 19.61 | 2.39 | 19.19 | 0.2304 | 19.15 | 0.02152 | 19.15 | 0.02152 | 0 | 0 | 0 | 6 |
| post hoc (review 2026-12-14) | R3_high | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 17.13 | 17.13 | 147 | 17.16 | 0.1284 | 17.22 | 0.483 | 17.36 | 1.329 | 17.2 | 0.356 | 17.15 | 0.06915 | 17.14 | 0.01016 | 0 | 0 | 0 | 0 |
| post hoc (review 2026-12-14) | R4_low | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 20.31 | 20.31 | 155.5 | 20.31 | 1.601e-06 | 20.42 | 0.5197 | 20.76 | 2.213 | 21.23 | 4.508 | 20.31 | -1.749e-14 | 20.31 | -1.749e-14 | 14 | 0 | 0 | 20 |
| post hoc (review 2026-12-14) | R4_base | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 18.62 | 18.62 | 179.5 | 18.63 | 0.06884 | 18.7 | 0.4596 | 18.99 | 2.015 | 18.75 | 0.7095 | 18.63 | 0.07652 | 18.63 | 0.06075 | 1 | 0 | 0 | 8 |
| post hoc (review 2026-12-14) | R4_high | Optimization terminated successfully. (HiGHS Status 7: Optim | yes | 16.96 | 16.96 | 126.9 | 16.98 | 0.06367 | 17.08 | 0.6584 | 17.36 | 2.332 | 17.18 | 1.28 | 16.96 | 2.094e-14 | 16.96 | 2.094e-14 | 0 | 0 | 0 | 20 |
