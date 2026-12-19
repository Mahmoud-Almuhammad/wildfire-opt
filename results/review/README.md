# results/review

Post hoc analyses added after every Phase 6–7 result was known (external review of 2026-12-14, `docs/review.md`,
and its check of 2026-12-19). None of them replaces a pre-registered result.

| File | Contents | Made by |
|---|---|---|
| `X1_friedman_subregion_blocks.{csv,md}` | Friedman and Nemenyi with the 4 sub-regions as blocks | `python -m wfo.experiments.review friedman` |
| `X2_f1_optimality_gap.{csv,md}` | gap of each method's best f1 to the exact f1 optimum (MILP) on the 12 test instances | `python -m wfo.experiments.review baselines` |
| `X3_synthetic_medium_f1_gap.{csv,md}` | the same gap on the synthetic tuning instance (illustration only) | `python -m wfo.experiments.review synthetic` |
| `review_baselines.json` | details behind X2: MILP solutions and times, greedy + swap, multi-start swap per seed | `review baselines` |
| `review_summary.json` | record of the three review commands (settings, machine, stored X3 rows) | `review` |
| `X_exact_gaps.csv` | X2 with full-precision main-arm medians, MILP CPU and wall times (pinned to one core), consistency checks | `python -m wfo.experiments.review_check report` |
| `X_engines93.csv` | existing layout vs exact optima with 30 and 93 engines on the 56 pooled validation events | `review_check report` |
| `review_check.md`, `review_check.json` | the paper draft's numbers of 2026-12-19 checked against these outputs (match / mismatch) | `review_check report` |

`python -m wfo.experiments.review report` rebuilds X1–X3 from the stored records; `review_check report` rebuilds the
`X_*` and `review_check.*` files from the raw records in `results/runs/review/` (in the data release).
