# Greedy tie check

Before: code at 94fefde (origin/main); after: code at 9029ef6 (fix/greedy-ties); numpy 2.4.6. Command: `python src/wfo/experiments/greedy_tie_check.py run --label before|after`, then `compare`. Data: `greedy_tie_check_before.csv`, `greedy_tie_check_after.csv`.

Instances: the Phase 6 design (12 sub-region instances, 12 uniform-w twins, mugla_ref) and every Phase 6d scenario with `run: true` on the 4 base instances (built as `phase6d prepare` builds them; scenarios that change only model parameters use the main instance files). No 93-engine variants exist: `review.py` does not build them.

Near-ties met = steps of the old greedy, plus the old existing-layout construction, where best and second-best f1 differ by at most 1e-09 x |best|. Run files = the selections equal the greedy and existing-layout records in results/runs (n/a: no record).

| Set | Scenario | Instance | Greedy selections identical | f1 before | f1 after | Existing-layout selections identical | Greedy feasible | Coverage vs c (after) | Near-ties met | Run files |
|---|---|---|---|---|---|---|---|---|---|---|
| main | main | R1_low | yes | 22.606128 | 22.606128 | n/a | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| main | main | R1_base | yes | 21.062632 | 21.062632 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| main | main | R1_high | yes | 18.037020 | 18.037020 | yes | yes | 0.796097 vs 0.517409 (+2.79e-01) | 0 | yes |
| main | main | R2_low | yes | 20.038576 | 20.038576 | n/a | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| main | main | R2_base | yes | 18.452991 | 18.452991 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| main | main | R2_high | yes | 16.887516 | 16.887516 | yes | yes | 0.937345 vs 0.785475 (+1.52e-01) | 0 | yes |
| main | main | R3_low | yes | 20.936784 | 20.936784 | n/a | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| main | main | R3_base | yes | 19.191839 | 19.191839 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| main | main | R3_high | yes | 17.195474 | 17.195474 | yes | yes | 0.875339 vs 0.747923 (+1.27e-01) | 0 | yes |
| main | main | R4_low | yes | 21.226012 | 21.226012 | n/a | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| main | main | R4_base | yes | 18.749532 | 18.749532 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| main | main | R4_high | yes | 17.181882 | 17.181882 | yes | yes | 0.881258 vs 0.510627 (+3.71e-01) | 0 | yes |
| uniform_w | main | R1_low_uw | yes | 23.471751 | 23.471751 | n/a | yes | 0.580133 vs 0.505888 (+7.42e-02) | 0 | yes |
| uniform_w | main | R1_base_uw | yes | 21.727769 | 21.727769 | yes | yes | 0.580133 vs 0.505888 (+7.42e-02) | 0 | yes |
| uniform_w | main | R1_high_uw | yes | 18.941531 | 18.941531 | yes | yes | 0.773169 vs 0.505888 (+2.67e-01) | 0 | yes |
| uniform_w | main | R2_low_uw | yes | 19.909694 | 19.909694 | n/a | yes | 0.868529 vs 0.765818 (+1.03e-01) | 1 | yes |
| uniform_w | main | R2_base_uw | yes | 18.580591 | 18.580591 | yes | yes | 0.868529 vs 0.765818 (+1.03e-01) | 1 | yes |
| uniform_w | main | R2_high_uw | NO | 16.996284 | 16.937123 | yes | yes | 0.937141 vs 0.765818 (+1.71e-01) | 1 | yes |
| uniform_w | main | R3_low_uw | yes | 21.857615 | 21.857615 | n/a | yes | 0.806763 vs 0.741732 (+6.50e-02) | 1 | yes |
| uniform_w | main | R3_base_uw | yes | 20.011361 | 20.011361 | yes | yes | 0.806763 vs 0.741732 (+6.50e-02) | 1 | yes |
| uniform_w | main | R3_high_uw | yes | 17.585437 | 17.585437 | yes | yes | 0.874025 vs 0.741732 (+1.32e-01) | 4 | yes |
| uniform_w | main | R4_low_uw | yes | 21.871033 | 21.871033 | n/a | yes | 0.763120 vs 0.529519 (+2.34e-01) | 0 | yes |
| uniform_w | main | R4_base_uw | yes | 19.366000 | 19.366000 | yes | yes | 0.763120 vs 0.529519 (+2.34e-01) | 0 | yes |
| uniform_w | main | R4_high_uw | yes | 17.722040 | 17.722040 | yes | yes | 0.877187 vs 0.529519 (+3.48e-01) | 0 | yes |
| scale | main | mugla_ref | yes | 18.285600 | 18.285600 | yes | yes | 0.856579 vs 0.664541 (+1.92e-01) | 0 | yes |
| phase6d | heli_225 | R1_base | yes | 19.113465 | 19.113465 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| phase6d | heli_225 | R2_base | yes | 16.691712 | 16.691712 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| phase6d | heli_225 | R3_base | yes | 17.416190 | 17.416190 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| phase6d | heli_225 | R4_base | yes | 17.127972 | 17.127972 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| phase6d | engine_good | R1_base | yes | 20.900683 | 20.900683 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| phase6d | engine_good | R2_base | yes | 18.346742 | 18.346742 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| phase6d | engine_good | R3_base | yes | 19.055050 | 19.055050 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| phase6d | engine_good | R4_base | yes | 18.629397 | 18.629397 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| phase6d | engine_poor | R1_base | yes | 21.223242 | 21.223242 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| phase6d | engine_poor | R2_base | yes | 18.568546 | 18.568546 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| phase6d | engine_poor | R3_base | yes | 19.357304 | 19.357304 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| phase6d | engine_poor | R4_base | yes | 18.869217 | 18.869217 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| phase6d | slope_no_cap | R1_base | yes | 21.062632 | 21.062632 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| phase6d | slope_no_cap | R2_base | yes | 18.452991 | 18.452991 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| phase6d | slope_no_cap | R3_base | yes | 19.191839 | 19.191839 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| phase6d | slope_no_cap | R4_base | yes | 18.749532 | 18.749532 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| phase6d | kde_h3 | R1_base | yes | 20.715346 | 20.715346 | yes | yes | 0.643731 vs 0.493139 (+1.51e-01) | 0 | yes |
| phase6d | kde_h3 | R2_base | yes | 18.465500 | 18.465500 | yes | yes | 0.865380 vs 0.786821 (+7.86e-02) | 0 | yes |
| phase6d | kde_h3 | R3_base | yes | 19.156302 | 19.156302 | yes | yes | 0.800253 vs 0.741194 (+5.91e-02) | 0 | yes |
| phase6d | kde_h3 | R4_base | yes | 18.377624 | 18.377624 | yes | yes | 0.797113 vs 0.501312 (+2.96e-01) | 0 | yes |
| phase6d | kde_h8 | R1_base | yes | 21.218512 | 21.218512 | yes | yes | 0.618783 vs 0.532937 (+8.58e-02) | 0 | yes |
| phase6d | kde_h8 | R2_base | yes | 18.443799 | 18.443799 | yes | yes | 0.875057 vs 0.787732 (+8.73e-02) | 0 | yes |
| phase6d | kde_h8 | R3_base | yes | 19.316754 | 19.316754 | yes | yes | 0.800213 vs 0.751407 (+4.88e-02) | 0 | yes |
| phase6d | kde_h8 | R4_base | yes | 18.899154 | 18.899154 | yes | yes | 0.776283 vs 0.518423 (+2.58e-01) | 0 | yes |
| phase6d | background_025 | R1_base | yes | 20.309769 | 20.309769 | yes | yes | 0.667252 vs 0.520779 (+1.46e-01) | 0 | yes |
| phase6d | background_025 | R2_base | yes | 18.247815 | 18.247815 | yes | yes | 0.870135 vs 0.796822 (+7.33e-02) | 0 | yes |
| phase6d | background_025 | R3_base | yes | 18.775237 | 18.775237 | yes | yes | 0.804276 vs 0.752664 (+5.16e-02) | 0 | yes |
| phase6d | background_025 | R4_base | yes | 18.254438 | 18.254438 | yes | yes | 0.787536 vs 0.500730 (+2.87e-01) | 0 | yes |
| phase6d | w_weighted | R1_base | yes | 21.898719 | 21.898719 | yes | yes | 0.594115 vs 0.512819 (+8.13e-02) | 0 | yes |
| phase6d | w_weighted | R2_base | yes | 18.914340 | 18.914340 | yes | yes | 0.862587 vs 0.776447 (+8.61e-02) | 0 | yes |
| phase6d | w_weighted | R3_base | yes | 19.885445 | 19.885445 | yes | yes | 0.792896 vs 0.743190 (+4.97e-02) | 0 | yes |
| phase6d | w_weighted | R4_base | yes | 19.199513 | 19.199513 | yes | yes | 0.774371 vs 0.540489 (+2.34e-01) | 0 | yes |
| phase6d | density_detections | R1_base | yes | 19.880643 | 19.880643 | yes | yes | 0.647429 vs 0.582671 (+6.48e-02) | 0 | yes |
| phase6d | density_detections | R2_base | yes | 17.187047 | 17.187047 | yes | yes | 0.921984 vs 0.758245 (+1.64e-01) | 0 | yes |
| phase6d | density_detections | R3_base | yes | 18.136300 | 18.136300 | yes | yes | 0.830227 vs 0.761585 (+6.86e-02) | 0 | yes |
| phase6d | density_detections | R4_base | yes | 19.089348 | 19.089348 | yes | yes | 0.774309 vs 0.548785 (+2.26e-01) | 0 | yes |
| phase6d | delta_none_5 | R1_base | yes | 19.237138 | 19.237138 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| phase6d | delta_none_5 | R2_base | yes | 17.803136 | 17.803136 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| phase6d | delta_none_5 | R3_base | yes | 18.213013 | 18.213013 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| phase6d | delta_none_5 | R4_base | yes | 17.613232 | 17.613232 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| phase6d | delta_none_15 | R1_base | yes | 22.888127 | 22.888127 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | yes |
| phase6d | delta_none_15 | R2_base | yes | 19.102846 | 19.102846 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | yes |
| phase6d | delta_none_15 | R3_base | yes | 20.170666 | 20.170666 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | yes |
| phase6d | delta_none_15 | R4_base | yes | 19.885832 | 19.885832 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | yes |
| phase6d | threshold_20 | R1_base | yes | 21.062632 | 21.062632 | yes | yes | 0.634901 vs 0.517409 (+1.17e-01) | 0 | n/a |
| phase6d | threshold_20 | R2_base | yes | 18.452991 | 18.452991 | yes | yes | 0.870029 vs 0.785475 (+8.46e-02) | 0 | n/a |
| phase6d | threshold_20 | R3_base | yes | 19.191839 | 19.191839 | yes | yes | 0.804235 vs 0.747923 (+5.63e-02) | 0 | n/a |
| phase6d | threshold_20 | R4_base | yes | 18.749532 | 18.749532 | yes | yes | 0.772740 vs 0.510627 (+2.62e-01) | 0 | n/a |

## Conclusion

Over 73 instances (138 greedy and existing-layout constructions), 1 selection(s) differ (greedy and existing layout). The old code met 9 near-tie(s) (best and second-best f1 within 1e-09 relative). Greedy is feasible on every instance. Changed: greedy on R2_high_uw (uniform_w, main): tower [12] -> [5]; f1 16.996284 -> 16.937123, f2 394.6785 -> 388.4248. The old code met a near-tie there and took the candidate whose f1 was lower by float noise only; the patched code takes the lowest index, and the later steps then differ. Results that use this solution are not recomputed (see the task report).
