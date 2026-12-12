# T3_tests: per-instance Mann-Whitney U on final archive HV, Holm p and A12

- pre-registered (phase6.yaml statistics; decisions.md 2026-12-09, 2026-12-12)
- source: results/runs/phase6 (final archive HV per run)
- main family: Holm over the 3 pairs within each instance; secondary family (greedy-seeded vs unseeded NSGA-II): Holm over the 12 instances
- A12 = P(HV_a > HV_b) + 0.5 P(HV_a = HV_b); alpha = 0.05 two-sided
- median_x / median_y = median HV of a / b over 20 seeds

| family | label | instance | sub_region | level | a | b | n_x | n_y | median_x | median_y | A12 | U | p | p_holm | significant |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| main | pre-registered | R1_low | R1 | low | ga | pso | 20 | 20 | 1.294 | 1.263 | 0.9 | 360 | 1.56e-05 | 1.56e-05 | yes |
| main | pre-registered | R1_low | R1 | low | ga | nsga2 | 20 | 20 | 1.294 | 1.3 | 0.11 | 44 | 2.95e-06 | 5.90e-06 | yes |
| main | pre-registered | R1_low | R1 | low | pso | nsga2 | 20 | 20 | 1.263 | 1.3 | 0.02625 | 10.5 | 4.64e-08 | 1.39e-07 | yes |
| main | pre-registered | R1_base | R1 | base | ga | pso | 20 | 20 | 1.383 | 1.332 | 0.945 | 378 | 1.58e-06 | 1.58e-06 | yes |
| main | pre-registered | R1_base | R1 | base | ga | nsga2 | 20 | 20 | 1.383 | 1.407 | 0.04 | 16 | 6.88e-07 | 1.38e-06 | yes |
| main | pre-registered | R1_base | R1 | base | pso | nsga2 | 20 | 20 | 1.332 | 1.407 | 0 | 0 | 6.76e-08 | 2.03e-07 | yes |
| main | pre-registered | R1_high | R1 | high | ga | pso | 20 | 20 | 1.247 | 1.203 | 0.9975 | 399 | 7.90e-08 | 2.04e-07 | yes |
| main | pre-registered | R1_high | R1 | high | ga | nsga2 | 20 | 20 | 1.247 | 1.272 | 0.01 | 4 | 1.23e-07 | 2.04e-07 | yes |
| main | pre-registered | R1_high | R1 | high | pso | nsga2 | 20 | 20 | 1.203 | 1.272 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R2_low | R2 | low | ga | pso | 20 | 20 | 1.332 | 1.309 | 0.9625 | 385 | 6.01e-07 | 6.01e-07 | yes |
| main | pre-registered | R2_low | R2 | low | ga | nsga2 | 20 | 20 | 1.332 | 1.354 | 0.0125 | 5 | 1.43e-07 | 2.86e-07 | yes |
| main | pre-registered | R2_low | R2 | low | pso | nsga2 | 20 | 20 | 1.309 | 1.354 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R2_base | R2 | base | ga | pso | 20 | 20 | 1.287 | 1.25 | 0.9625 | 385 | 6.01e-07 | 6.01e-07 | yes |
| main | pre-registered | R2_base | R2 | base | ga | nsga2 | 20 | 20 | 1.287 | 1.308 | 0.02 | 8 | 2.22e-07 | 4.44e-07 | yes |
| main | pre-registered | R2_base | R2 | base | pso | nsga2 | 20 | 20 | 1.25 | 1.308 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R2_high | R2 | high | ga | pso | 20 | 20 | 1.284 | 1.227 | 1 | 400 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R2_high | R2 | high | ga | nsga2 | 20 | 20 | 1.284 | 1.298 | 0.03 | 12 | 3.94e-07 | 3.94e-07 | yes |
| main | pre-registered | R2_high | R2 | high | pso | nsga2 | 20 | 20 | 1.227 | 1.298 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R3_low | R3 | low | ga | pso | 20 | 20 | 1.225 | 1.213 | 0.98 | 392 | 2.22e-07 | 3.31e-07 | yes |
| main | pre-registered | R3_low | R3 | low | ga | nsga2 | 20 | 20 | 1.225 | 1.232 | 0.015 | 6 | 1.66e-07 | 3.31e-07 | yes |
| main | pre-registered | R3_low | R3 | low | pso | nsga2 | 20 | 20 | 1.213 | 1.232 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R3_base | R3 | base | ga | pso | 20 | 20 | 1.206 | 1.187 | 0.96 | 384 | 6.92e-07 | 1.38e-06 | yes |
| main | pre-registered | R3_base | R3 | base | ga | nsga2 | 20 | 20 | 1.206 | 1.216 | 0.0425 | 17 | 7.95e-07 | 1.38e-06 | yes |
| main | pre-registered | R3_base | R3 | base | pso | nsga2 | 20 | 20 | 1.187 | 1.216 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R3_high | R3 | high | ga | pso | 20 | 20 | 1.218 | 1.194 | 1 | 400 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R3_high | R3 | high | ga | nsga2 | 20 | 20 | 1.218 | 1.227 | 0.0025 | 1 | 7.90e-08 | 2.04e-07 | yes |
| main | pre-registered | R3_high | R3 | high | pso | nsga2 | 20 | 20 | 1.194 | 1.227 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R4_low | R4 | low | ga | pso | 20 | 20 | 1.341 | 1.294 | 0.9775 | 391 | 2.56e-07 | 4.22e-07 | yes |
| main | pre-registered | R4_low | R4 | low | ga | nsga2 | 20 | 20 | 1.341 | 1.357 | 0.0275 | 11 | 2.11e-07 | 4.22e-07 | yes |
| main | pre-registered | R4_low | R4 | low | pso | nsga2 | 20 | 20 | 1.294 | 1.357 | 0 | 0 | 3.97e-08 | 1.19e-07 | yes |
| main | pre-registered | R4_base | R4 | base | ga | pso | 20 | 20 | 1.24 | 1.196 | 0.97 | 388 | 3.94e-07 | 7.88e-07 | yes |
| main | pre-registered | R4_base | R4 | base | ga | nsga2 | 20 | 20 | 1.24 | 1.254 | 0.05 | 20 | 1.20e-06 | 1.20e-06 | yes |
| main | pre-registered | R4_base | R4 | base | pso | nsga2 | 20 | 20 | 1.196 | 1.254 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| main | pre-registered | R4_high | R4 | high | ga | pso | 20 | 20 | 1.243 | 1.19 | 0.995 | 398 | 9.17e-08 | 2.04e-07 | yes |
| main | pre-registered | R4_high | R4 | high | ga | nsga2 | 20 | 20 | 1.243 | 1.263 | 0.0075 | 3 | 1.06e-07 | 2.04e-07 | yes |
| main | pre-registered | R4_high | R4 | high | pso | nsga2 | 20 | 20 | 1.19 | 1.263 | 0 | 0 | 6.80e-08 | 2.04e-07 | yes |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R1_low | R1 | low | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.3 | 1.3 | 0.4225 | 169 | 0.1508 | 0.7196 | no |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R1_base | R1 | base | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.406 | 1.407 | 0.3538 | 141.5 | 0.1166 | 0.6994 | no |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R1_high | R1 | high | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.262 | 1.272 | 0.2375 | 95 | 0.0047 | 0.0376 | yes |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R2_low | R2 | low | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.358 | 1.354 | 0.59 | 236 | 0.3369 | 0.7196 | no |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R2_base | R2 | base | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.308 | 1.308 | 0.5325 | 213 | 0.7353 | 0.7353 | no |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R2_high | R2 | high | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.298 | 1.298 | 0.3875 | 155 | 0.2287 | 0.7196 | no |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R3_low | R3 | low | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.23 | 1.232 | 0.2087 | 83.5 | 0.0017 | 0.0153 | yes |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R3_base | R3 | base | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.214 | 1.216 | 0.305 | 122 | 0.0360 | 0.2523 | no |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R3_high | R3 | high | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.221 | 1.227 | 0.1325 | 53 | 7.41e-05 | 7.41e-04 | yes |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R4_low | R4 | low | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.355 | 1.357 | 0.3725 | 149 | 0.1439 | 0.7196 | no |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R4_base | R4 | base | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.246 | 1.254 | 0.13 | 52 | 6.61e-05 | 7.27e-04 | yes |
| secondary (seeded vs unseeded NSGA-II) | pre-registered | R4_high | R4 | high | nsga2_greedy_seeded | nsga2 | 20 | 20 | 1.253 | 1.263 | 0.0525 | 21 | 1.38e-06 | 1.65e-05 | yes |
