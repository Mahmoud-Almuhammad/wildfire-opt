# T6_sensitivity: one-at-a-time sensitivity summary (4 base instances)

- descriptive (no tests); source: results/summary/phase6d_sensitivity.csv
- val gain = (existing - method) / existing in validation mean t, %; regret = main solution under the scenario vs the scenario's own median-run solution, %
- main row: Phase 6 runs (20 seeds); scenarios: 10 seeds (600-609)
- slope_no_cap has no value (no cap); threshold_20 re-evaluates the main runs

| label | scenario | kind | parameter | value | instances | nsga2_first | kendall_tau_min | nsga2_val_gain_pct_min | nsga2_val_gain_pct_median | nsga2_val_gain_pct_max | greedy_val_gain_pct_min | greedy_val_gain_pct_median | greedy_val_gain_pct_max | nsga2_f1_gain_pct_median | jaccard_heli_mean | jaccard_engine_mean | jaccard_tower_mean | regret_f1_pct_max | regret_val_pct_min | regret_val_pct_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| descriptive | main | main |  |  | 4 | 4 | 1 | 6.453 | 13.86 | 16.85 | 5.658 | 9.08 | 15.57 | 6.719 | 1 | 1 | 1 | 0 | 0 | 0 |
| descriptive | heli_225 | matrices | helicopter_speed_kmh | 225.0 | 4 | 4 | 1 | 7.332 | 13.19 | 18.97 | 3.971 | 10.3 | 17.76 | 6.221 | 0.9 | 0.5775 | 0.9167 | 0.1045 | 0 | 1.138 |
| descriptive | engine_good | rebuild | engine_speed_condition | good | 4 | 4 | 1 | 2.366 | 14.01 | 14.73 | 5.728 | 9.327 | 13.88 | 6.833 | 0.9 | 0.6345 | 1 | 0.1693 | -4.267 | 0 |
| descriptive | engine_poor | rebuild | engine_speed_condition | poor | 4 | 4 | 1 | 6.336 | 13.48 | 19.48 | 4.475 | 9.381 | 18.37 | 6.585 | 0.9 | 0.6139 | 0.9545 | 0.09108 | -0.3841 | 0 |
| descriptive | slope_no_cap | rerun | slope_cap_deg |  | 4 | 4 | 1 | 6.453 | 14.57 | 16.19 | 5.658 | 9.08 | 15.57 | 6.696 | 0.7083 | 0.4949 | 0.9545 | 0 | -0.8386 | 1.747 |
| descriptive | kde_h3 | weights | kde_bandwidth_m | 3000.0 | 4 | 4 | 1 | 6.453 | 14.2 | 17.32 | 5.658 | 12.74 | 18.31 | 7.242 | 0.775 | 0.6797 | 0.7056 | 0.09563 | 0 | 1.747 |
| descriptive | kde_h8 | weights | kde_bandwidth_m | 8000.0 | 4 | 4 | 1 | 6.453 | 12.59 | 16.19 | 5.658 | 8.945 | 15.57 | 6.044 | 0.7083 | 0.6275 | 0.8295 | 0.2391 | -4.8 | 1.747 |
| descriptive | background_025 | weights | background_share | 0.25 | 4 | 4 | 1 | 10.8 | 14.41 | 17.32 | 10.05 | 15.38 | 18.13 | 7.072 | 0.7333 | 0.7208 | 0.6875 | 0.4147 | -0.6111 | 4.662 |
| descriptive | w_weighted | weights | weights_form | weighted | 4 | 4 | 1 | -0.592 | 10.84 | 13.15 | 2.926 | 7.536 | 15.23 | 5.957 | 0.4583 | 0.3357 | 0.572 | 1.189 | -7.003 | -2.664 |
| descriptive | density_detections | weights | density_unit | detections | 4 | 4 | 1 | 0.6413 | 3.316 | 14.31 | 0.6413 | 3.647 | 14.13 | 9.338 | 0.4667 | 0.5056 | 0.6321 | 5.706 | -14.18 | -4.424 |
| descriptive | delta_none_5 | rerun | delta_none_min | 5.0 | 4 | 4 | 1 | 1.918 | 8.675 | 11.02 | 1.084 | 4.814 | 10.1 | 4.574 | 0.8333 | 0.6275 | 0.9444 | 0.05331 | -0.9133 | 0 |
| descriptive | delta_none_15 | rerun | delta_none_min | 15.0 | 4 | 4 | 1 | 10.59 | 17.82 | 20.23 | 7.598 | 13.5 | 19.73 | 8.549 | 0.8333 | 0.5299 | 0.892 | 0.03048 | -0.7752 | 0 |
| descriptive | threshold_20 | reevaluate | threshold_min | 20.0 | 4 | 4 | 1 | 6.453 | 13.86 | 16.85 | 5.658 | 9.08 | 15.57 | 6.719 | 1 | 1 | 1 | 0 | 0 | 0 |
