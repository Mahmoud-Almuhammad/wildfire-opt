# T4_friedman_nemenyi: Friedman test and Nemenyi post hoc on median HV across the 12 instances (main arm)

- pre-registered
- source: results/runs/phase6 (final archive HV per run); statistic = median over 20 seeds per instance and algorithm
- rank 1 = highest median HV; CD = q_0.05 sqrt(k(k+1)/(6N)), q from the studentized range (Demsar 2006)
- for mean-rank rows, rank_difference holds the mean rank

| test | label | n_blocks | k | chi2 | p | significant | a | b | rank_difference | cd |
|---|---|---|---|---|---|---|---|---|---|---|
| Friedman | pre-registered | 12 | 3 | 24 | 6.14e-06 | yes | – | – | – | – |
| Nemenyi | pre-registered | 12 | 3 | – | – | yes | ga | pso | 1 | 0.9568 |
| Nemenyi | pre-registered | 12 | 3 | – | – | yes | ga | nsga2 | 1 | 0.9568 |
| Nemenyi | pre-registered | 12 | 3 | – | – | yes | pso | nsga2 | 2 | 0.9568 |
| mean rank ga | pre-registered | 12 | 3 | – | – | – | ga | – | 2 | – |
| mean rank pso | pre-registered | 12 | 3 | – | – | – | pso | – | 3 | – |
| mean rank nsga2 | pre-registered | 12 | 3 | – | – | – | nsga2 | – | 1 | – |
