# T1_instances: instance characteristics

- descriptive; sources: data/processed/phase6/*.npz, configs/scenarios.yaml, results/summary/phase6b_instances.csv, validation event mapping (Phase 6c rule)
- c = coverage of the existing towers (share of w seen by at least one tower)
- events_val = 2022-2025 events in the sub-region's districts; used = mapped to a demand cell of the instance
- mugla_ref set the budget B (Phase 5b) and enters no test

| instance | role | sub_region | label | districts | level | demand_cells | w_share_of_province | heli_candidates | engine_candidates | tower_candidates | existing_heli | existing_tower | K_h | K_a | K_t | c | events_train | events_val | events_val_used | n_var |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1_low | test instance | R1 | West | Bodrum, Milas | low | 1953 | 0.2928 | 39 | 70 | 25 | 2 | 3 | 1 | 4 | 3 | 0.5174 | 100 | 29 | 24 | 134 |
| R1_base | test instance | R1 | West | Bodrum, Milas | base | 1953 | 0.2928 | 39 | 70 | 25 | 2 | 3 | 2 | 9 | 3 | 0.5174 | 100 | 29 | 24 | 134 |
| R1_high | test instance | R1 | West | Bodrum, Milas | high | 1953 | 0.2928 | 39 | 70 | 25 | 2 | 3 | 3 | 13 | 5 | 0.5174 | 100 | 29 | 24 | 134 |
| R2_low | test instance | R2 | North | Menteşe, Yatağan, Kavaklıdere | low | 2434 | 0.2257 | 19 | 65 | 27 | 3 | 8 | 2 | 3 | 8 | 0.7855 | 35 | 11 | 10 | 111 |
| R2_base | test instance | R2 | North | Menteşe, Yatağan, Kavaklıdere | base | 2434 | 0.2257 | 19 | 65 | 27 | 3 | 8 | 3 | 7 | 8 | 0.7855 | 35 | 11 | 10 | 111 |
| R2_high | test instance | R2 | North | Menteşe, Yatağan, Kavaklıdere | high | 2434 | 0.2257 | 19 | 65 | 27 | 3 | 8 | 5 | 10 | 12 | 0.7855 | 35 | 11 | 10 | 111 |
| R3_low | test instance | R3 | South | Marmaris, Datça, Ula, Köyceğiz | low | 2691 | 0.2106 | 20 | 71 | 39 | 3 | 10 | 2 | 3 | 10 | 0.7479 | 29 | 12 | 12 | 130 |
| R3_base | test instance | R3 | South | Marmaris, Datça, Ula, Köyceğiz | base | 2691 | 0.2106 | 20 | 71 | 39 | 3 | 10 | 3 | 6 | 10 | 0.7479 | 29 | 12 | 12 | 130 |
| R3_high | test instance | R3 | South | Marmaris, Datça, Ula, Köyceğiz | high | 2691 | 0.2106 | 20 | 71 | 39 | 3 | 10 | 5 | 9 | 15 | 0.7479 | 29 | 12 | 12 | 130 |
| R4_low | test instance | R4 | East | Fethiye, Seydikemer, Dalaman, Ortaca | low | 2744 | 0.2709 | 27 | 90 | 37 | 4 | 7 | 2 | 4 | 7 | 0.5106 | 55 | 13 | 10 | 154 |
| R4_base | test instance | R4 | East | Fethiye, Seydikemer, Dalaman, Ortaca | base | 2744 | 0.2709 | 27 | 90 | 37 | 4 | 7 | 4 | 8 | 7 | 0.5106 | 55 | 13 | 10 | 154 |
| R4_high | test instance | R4 | East | Fethiye, Seydikemer, Dalaman, Ortaca | high | 2744 | 0.2709 | 27 | 90 | 37 | 4 | 7 | 6 | 12 | 11 | 0.5106 | 55 | 13 | 10 | 154 |
| mugla_ref | scale case (descriptive; set B) | province | Mugla province | all 13 |  | 9822 | 1 | 105 | 296 | 128 | 12 | 28 | 12 | 30 | 28 | 0.6645 | 220 | 65 | 56 | 529 |
