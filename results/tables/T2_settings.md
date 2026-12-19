# T2_settings: algorithm settings and budget

- sources: configs/algorithms.yaml, configs/scenarios.yaml, configs/phase6.yaml
- tuned on synthetic_medium (Phase 5, 5b); budgets in objective evaluations

| method | settings | budget | seeds | role |
|---|---|---|---|---|
| GA | population 100; SBX p = 0.9, eta = 15.0, per-variable 0.5; PM eta = 20.0, per-variable 1/n; binary tournament, Deb's feasibility rules; 5 weighted-sum sub-runs sharing B | 50000 | 100-119 | main comparison |
| PSO | swarm 100; constriction chi = 0.7298, c1 = c2 = 1.49618; gbest; velocity clamp 0.3; v0 = 0; Deb's rules for pbest/gbest; 5 weighted-sum sub-runs sharing B | 50000 | 100-119 | main comparison |
| NSGA-II | population 400; SBX p = 0.9, eta = 15.0; PM eta = 20.0, per-variable 1/n; constraint domination | 50000 | 100-119 | main comparison |
| Random search | uniform random keys | 50000 | 100-119 | baseline (descriptive) |
| Greedy | all three types considered together at each step: add the candidate with the largest f1 reduction among the types with remaining quota (ties within 1e-12: lowest index, helibase-engine-tower order); the tower constraint is checked only at the end, with no repair: if coverage < c the solution is reported as infeasible | own count (not limited) | - | baseline (descriptive) |
| Existing layout | existing helibases and towers fixed, the rest greedy; only where K is at least the existing count | own count | - | baseline (descriptive) |
| NSGA-II greedy-seeded | as NSGA-II; one initial individual encodes greedy | B minus greedy's evaluations | 100-119 | secondary (pre-registered) |
| NSGA-II uniform w | as NSGA-II; w = 1/N | 50000 | 400-419 | validation control |
| All | encoding random_key; HV reference point [1.1, 1.1] after ideal-nadir normalisation fixed per instance; archive snapshots at 10000, 25000, 50000 evaluations | 50000 |  |  |
