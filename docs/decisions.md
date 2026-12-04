# Decisions log

Format: date — decision — reason — status. Changes that deviate from the approved proposal are marked ★ and must be reported to the course instructor.

## 2026-11-11 — Working mode
- **Decision:** For now the project is run by one person (Mahmud) together with Claude (chat: research, modelling decisions, writing) and Claude Code (all code). The Person 1/2/3 responsibilities in the roadmap are held by one person until tasks are delegated to the team (planned for later stages, e.g., paper writing and review).
- **Reason:** Faster start; team members will be brought in later.
- **Status:** Active.

## 2026-11-11 — Phase 0 (literature)
- **Decision:** The paper will not claim to be "the first metaheuristic study for Türkiye". Novelty rests on: joint siting of helibases, engine standby points and lookout towers; an open FIRMS-based risk grid; an equal-budget, statistically tested comparison of GA, PSO and NSGA-II; out-of-sample validation.
- **Reason:** Karakoç et al. (2026) already used NSGA-II for resource allocation in Manavgat; the other Turkish studies use exact models or GIS analyses (docs/literature.md §4).
- **Status:** Accepted by Mahmud; instructor not yet informed.

- **Decision:** Contribution list = the three items in docs/literature.md §5.
- **Status:** Draft, accepted by Mahmud.

- **Suggestion:** If the pilot region is Muğla, define Milas and Yatağan as sub-regions so results can be compared with Maraş et al. (2023) and Avcı et al. (2024).
- **Status:** To be decided in Phase 2.

- **Pending:** Target journal (shortlist: Fire / TJFS / PAJES).
- **Pending ★:** Statistical tests changed from Wilcoxon signed-rank + Friedman to Mann–Whitney U + Holm + Vargha–Delaney A12 per instance, and Friedman + Nemenyi across ≥8–12 instances (roadmap §2, item 4). Report to instructor.
- **To do:** Complete references [1], [2], [4] of the proposal (docs/literature.md §7).

## 2026-11-11 — Phase 1 (environment and repo)
- **Decision:** Shared instance format for synthetic and real data: one `.npz` file with `w` (cells), `T_h` (cells × helibase candidates, minutes), `T_a` (cells × engine candidates, minutes), `V` (tower candidates × cells, boolean visibility), plus cell and candidate coordinates. Loaded through one `load_instance()` function.
- **Reason:** Lets Phases 4–5 start on synthetic data before the real matrices of Phase 3 exist (roadmap §5, Phase 3 acceptance criterion).
- **Status:** Active.
