# T7_timing: sequential wall time per run (median of 3 seeds)

- descriptive; source: results/summary/phase6c_timing.csv
- one worker, nothing else running; seeds 500 501 502
- machine: os Windows-10-10.0.26300-SP0, python 3.11.18, numpy 2.4.6, scipy 1.17.1, pymoo 0.6.2, logical_cpus 16, physical_cores 10, cpu 13th Gen Intel(R) Core(TM) i7-13620H, ram_gb 31.8
- demand cells: R1_low 1953, R4_high 2744, mugla_ref 9822

| label | method | R1_low_s | R1_low_evaluations | R4_high_s | R4_high_evaluations | mugla_ref_s | mugla_ref_evaluations |
|---|---|---|---|---|---|---|---|
| descriptive | ga | 4.032 | 50000 | 5.21 | 50000 | 17.96 | 50000 |
| descriptive | pso | 1.489 | 50000 | 2.389 | 50000 | 12.84 | 50000 |
| descriptive | nsga2 | 5.33 | 50000 | 6.804 | 50000 | 23.8 | 50000 |
| descriptive | random_search | 1.079 | 50000 | 2.357 | 50000 | 15.25 | 50000 |
| descriptive | greedy | 0.004819 | 691 | 0.02318 | 3455 | 0.3111 | 26966 |
