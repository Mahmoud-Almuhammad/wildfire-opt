"""Phase 7: statistical tests, paper tables and figures (no new optimisation runs).

    python -m wfo.experiments.phase7 report        every T*/S* table (results/tables, CSV + Markdown), every paper
                                                   figure F1-F8 (results/figures/paper, PDF + PNG 300 dpi) and
                                                   results/summary/phase7_summary.json, from the run files and the
                                                   Phase 6b-6d summaries

Labels (decisions.md 2026-12-12, Phase 7):
* pre-registered - main comparison (Mann-Whitney U + Holm per instance + A12; Friedman + Nemenyi across the 12
  instances, main arm only); greedy-seeded vs unseeded NSGA-II (Holm across the 12 instances); the Phase 6c
  event-level Wilcoxon of NSGA-II vs the existing layout at the base level;
* post hoc - the event-level Wilcoxon tests and bootstrap CIs of the four validation pairs (Phase 6d item 1);
* exploratory - anytime HV at 10k / 25k / 50k evaluations (no tests);
* descriptive - random search, greedy, the existing layout, the scale case mugla_ref, sensitivity, timing.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import logging
import math
import sys
from pathlib import Path

import numpy as np

from wfo.config import default_config_dir, load_all
from wfo.experiments.phase6a import _to_builtin
from wfo.experiments.phase6c import a12, holm

log = logging.getLogger(__name__)

MAIN_ARM = "main"
SEEDED_ARM = "nsga2_greedy_seeded"
LEVELS = ("low", "base", "high")
POOLED = "pooled_base"
SHARE_THRESHOLDS_MIN = (15.0, 20.0)   # secondary bootstrap metrics (Phase 7 brief item 4)
LABEL = {"pre": "pre-registered", "post": "post hoc", "expl": "exploratory", "desc": "descriptive"}


# ---------------------------------------------------------------- statistics


def mann_whitney(x, y, alternative: str = "two-sided") -> dict:
    """Mann-Whitney U (scipy, method auto) with A12(x, y); no test when every value is equal."""
    from scipy.stats import mannwhitneyu

    x, y = np.asarray(x, float), np.asarray(y, float)
    out = {"n_x": int(x.size), "n_y": int(y.size), "median_x": float(np.median(x)), "median_y": float(np.median(y)),
           "A12": a12(x, y), "U": None, "p": None}
    if np.unique(np.concatenate([x, y])).size > 1:
        r = mannwhitneyu(x, y, alternative=alternative)
        out |= {"U": float(r.statistic), "p": float(r.pvalue)}
    return out


def nemenyi_cd(k: int, n: int, alpha: float) -> float:
    """Nemenyi critical difference of mean ranks (Demsar 2006): q_alpha sqrt(k (k + 1) / (6 n)), with q_alpha the
    studentized range quantile (1 - alpha; k, inf) / sqrt(2)."""
    from scipy.stats import studentized_range

    q = float(studentized_range.ppf(1 - alpha, k, np.inf)) / math.sqrt(2)
    return q * math.sqrt(k * (k + 1) / (6.0 * n))


def friedman_nemenyi(table: np.ndarray, names: list[str], alpha: float) -> dict:
    """Friedman test on an (n blocks x k methods) table of a 'higher is better' statistic, mean ranks (1 = best,
    ties averaged) and Nemenyi pairwise comparisons by the critical difference."""
    from scipy.stats import friedmanchisquare, rankdata

    table = np.asarray(table, float)
    n, k = table.shape
    ranks = np.vstack([rankdata(-row) for row in table])
    mean_rank = ranks.mean(axis=0)
    res = friedmanchisquare(*table.T)
    cd = nemenyi_cd(k, n, alpha)
    pairs = []
    for i, j in itertools.combinations(range(k), 2):
        diff = abs(mean_rank[i] - mean_rank[j])
        pairs.append({"a": names[i], "b": names[j], "mean_rank_a": float(mean_rank[i]),
                      "mean_rank_b": float(mean_rank[j]), "rank_difference": float(diff), "cd": cd,
                      "significant": bool(diff > cd)})
    return {"n_blocks": n, "k": k, "chi2": float(res.statistic), "p": float(res.pvalue),
            "significant": bool(res.pvalue < alpha), "mean_rank": dict(zip(names, map(float, mean_rank))),
            "cd": cd, "alpha": alpha, "pairs": pairs, "ranks": ranks.tolist()}


def wilcoxon_paired(d: np.ndarray, alternative: str = "two-sided", zero_method: str = "wilcox") -> dict:
    """Wilcoxon signed-rank on the per-event differences d = t(a) - t(b); no test when every difference is 0."""
    from scipy.stats import wilcoxon

    d = np.asarray(d, float)
    nz = d[d != 0]
    out = {"n_events": int(d.size), "n_nonzero": int(nz.size), "n_a_faster": int((d < 0).sum()),
           "n_b_faster": int((d > 0).sum()), "median_diff": float(np.median(d)) if d.size else None,
           "W": None, "p": None}
    if nz.size:
        r = wilcoxon(d, zero_method=zero_method, alternative=alternative)
        out |= {"W": float(r.statistic), "p": float(r.pvalue)}
    return out


def bootstrap_indices(sizes: list[int], resamples: int, rng: np.random.Generator) -> list[np.ndarray]:
    """Per stratum, a (resamples x n) matrix of event indices drawn with replacement within the stratum."""
    return [rng.integers(0, n, size=(resamples, n)) for n in sizes]


def bootstrap_mean(strata: list[np.ndarray], idx: list[np.ndarray]) -> np.ndarray:
    """Resampled mean over all events of all strata (each event once), using the given indices."""
    total = sum(v[i].sum(axis=1) for v, i in zip(strata, idx))
    return total / sum(v.size for v in strata)


def percentile_ci(values: np.ndarray, level: float) -> tuple[float, float]:
    a = (1.0 - level) / 2.0
    return float(np.quantile(values, a)), float(np.quantile(values, 1.0 - a))


def bootstrap_pair(t_a: list[np.ndarray], t_b: list[np.ndarray], resamples: int, level: float,
                   seed_seq: np.random.SeedSequence, thresholds=SHARE_THRESHOLDS_MIN) -> dict:
    """Stratified percentile bootstrap (strata = sub-regions; one stratum for a single instance) of the difference
    a - b in mean t and in the share of events with t <= each threshold; all metrics use the same resampled
    events. Also each solution's own mean t with its CI."""
    rng = np.random.default_rng(seed_seq)
    idx = bootstrap_indices([v.size for v in t_a], resamples, rng)
    out = {}
    metrics = {"mean_t": (t_a, t_b)}
    for T in thresholds:
        metrics[f"share_within_{T:g}"] = ([(v <= T).astype(float) for v in t_a], [(v <= T).astype(float) for v in t_b])
    for name, (a, b) in metrics.items():
        diff = [x - y for x, y in zip(a, b)]
        point = float(np.concatenate(diff).mean())
        lo, hi = percentile_ci(bootstrap_mean(diff, idx), level)
        out[f"diff_{name}"] = point
        out[f"diff_{name}_ci_low"], out[f"diff_{name}_ci_high"] = lo, hi
        if name == "mean_t":
            for side, v in (("a", a), ("b", b)):
                out[f"{side}_mean_t"] = float(np.concatenate(v).mean())
                out[f"{side}_mean_t_ci_low"], out[f"{side}_mean_t_ci_high"] = percentile_ci(
                    bootstrap_mean(v, idx), level)
        else:
            out[f"a_{name}"] = float(np.concatenate(a).mean())
            out[f"b_{name}"] = float(np.concatenate(b).mean())
    return out


def solution_ci(t: np.ndarray, resamples: int, level: float, seed_seq: np.random.SeedSequence) -> tuple:
    rng = np.random.default_rng(seed_seq)
    idx = bootstrap_indices([t.size], resamples, rng)
    return (float(t.mean()), *percentile_ci(bootstrap_mean([t], idx), level))


# ---------------------------------------------------------------- run files


def load_runs(cfg, keep_archives: tuple[str, ...] = ()) -> dict:
    """{(arm, instance, algorithm): [{seed, hv, at: {snapshot: hv}, archive?}]} of every complete Phase 6 run."""
    from wfo.experiments import make_all

    runs_dir = cfg.path(cfg.paths.outputs.phase6_runs)
    out, missing = {}, []
    for s in make_all.build_specs(cfg, runs_dir):
        if s["blocked"] or s["not_defined"]:
            continue
        if make_all.status(s, None) != make_all.COMPLETE:
            missing.append(s["out"])
            continue
        rec = json.loads(Path(s["out"]).read_text(encoding="utf-8"))
        m = rec["metrics"]
        r = {"seed": s["seed"], "hv": m["final"]["hv"], "at": {int(k): v["hv"] for k, v in m.get("at", {}).items()},
             "f1_min": m["final"]["f1_min"], "f2_min": m["final"]["f2_min"]}
        if s["instance"] in keep_archives:
            r["archive"] = [(p["f1"], p["f2"]) for p in rec["archive"]]
        out.setdefault((s["arm"], s["instance"], s["algorithm"]), []).append(r)
    if missing:
        raise RuntimeError(f"{len(missing)} Phase 6 runs are not complete, e.g. {missing[:3]}")
    for v in out.values():
        v.sort(key=lambda r: (r["seed"] is None, r["seed"]))
    return out


def _hv(runs, arm, inst, alg) -> np.ndarray:
    return np.array([r["hv"] for r in runs[(arm, inst, alg)]], float)


# ---------------------------------------------------------------- pre-registered tests


def main_tests(cfg, runs) -> list[dict]:
    st = cfg.phase6.statistics
    algs = list(cfg.phase6.arms[MAIN_ARM].algorithms)
    rows = []
    for ic in cfg.phase6.instances:
        fam = []
        for a, b in itertools.combinations(algs, 2):
            r = mann_whitney(_hv(runs, MAIN_ARM, ic.name, a), _hv(runs, MAIN_ARM, ic.name, b),
                             st.per_instance_alternative)
            fam.append({"family": "main", "label": LABEL["pre"], "instance": ic.name, "sub_region": ic.sub_region,
                        "level": ic.level, "a": a, "b": b, **r})
        for r, p in zip(fam, holm([r["p"] for r in fam])):
            r["p_holm"] = p
            r["significant"] = None if p is None else bool(p < st.alpha)
        rows += fam
    return rows


def seeded_tests(cfg, runs) -> list[dict]:
    st = cfg.phase6.statistics
    fam = []
    for ic in cfg.phase6.instances:
        r = mann_whitney(_hv(runs, SEEDED_ARM, ic.name, "nsga2"), _hv(runs, MAIN_ARM, ic.name, "nsga2"),
                         st.per_instance_alternative)
        fam.append({"family": "secondary (seeded vs unseeded NSGA-II)", "label": LABEL["pre"], "instance": ic.name,
                    "sub_region": ic.sub_region, "level": ic.level, "a": "nsga2_greedy_seeded", "b": "nsga2", **r})
    for r, p in zip(fam, holm([r["p"] for r in fam])):
        r["p_holm"] = p
        r["significant"] = None if p is None else bool(p < st.alpha)
    return fam


def friedman_table(cfg, runs) -> dict:
    algs = list(cfg.phase6.arms[MAIN_ARM].algorithms)
    insts = [ic.name for ic in cfg.phase6.instances]
    table = np.array([[float(np.median(_hv(runs, MAIN_ARM, i, a))) for a in algs] for i in insts])
    out = friedman_nemenyi(table, algs, cfg.phase6.statistics.alpha)
    out |= {"label": LABEL["pre"], "instances": insts, "median_hv": table.tolist(), "algorithms": algs}
    return out


# ---------------------------------------------------------------- exploratory and descriptive HV


def anytime_table(cfg, runs) -> list[dict]:
    algs = list(cfg.phase6.arms[MAIN_ARM].algorithms) + ["random_search"]
    rows = []
    for ic in cfg.phase6.instances:
        for snap in cfg.phase6.snapshot_at:
            med = {}
            for a in algs:
                arm = MAIN_ARM if a != "random_search" else "random"
                med[a] = float(np.median([r["at"][snap] for r in runs[(arm, ic.name, a)]]))
            main_order = sorted(cfg.phase6.arms[MAIN_ARM].algorithms, key=lambda a: -med[a])
            rows.append({"label": LABEL["expl"], "instance": ic.name, "sub_region": ic.sub_region, "level": ic.level,
                         "evaluations": snap, **{f"hv_{a}": med[a] for a in algs},
                         "ranking_main": " > ".join(main_order),
                         "ranking_with_random": " > ".join(sorted(algs, key=lambda a: -med[a]))})
    return rows


def hv_descriptive(cfg, runs) -> list[dict]:
    """Median and IQR of the final HV per instance and stochastic method (random search and the seeded arm
    descriptive)."""
    rows = []
    for ic in cfg.phase6.instances:
        for arm, alg in [(MAIN_ARM, a) for a in cfg.phase6.arms[MAIN_ARM].algorithms] + [
                ("random", "random_search"), (SEEDED_ARM, "nsga2")]:
            v = _hv(runs, arm, ic.name, alg)
            rows.append({"instance": ic.name, "arm": arm, "algorithm": alg, "n": int(v.size),
                         "hv_median": float(np.median(v)), "hv_q25": float(np.quantile(v, 0.25)),
                         "hv_q75": float(np.quantile(v, 0.75))})
    return rows


# ---------------------------------------------------------------- post hoc validation analyses


def validation_solutions(cfg) -> dict:
    """Per-event validation t of every solution the pairs use, from the Phase 6c validation of every run."""
    from wfo.experiments import phase6c as C

    ev = C.validation_events(cfg)
    rows, per_event, mapping = C.validate_runs(cfg, ev)
    return {"rows": rows, "per_event": per_event, "mapping": mapping, "events": ev}


def solution_t(cfg, val: dict, instance: str, w: str, arm: str, alg: str) -> tuple[np.ndarray, int | None] | None:
    """t at the instance's validation events of (arm, algorithm) under risk or uniform w: deterministic methods as
    they are, stochastic ones the median-run min-f1 solution (Phase 6c rule). None if not defined."""
    from wfo.config import DETERMINISTIC_METHODS
    from wfo.experiments import phase6c as C

    sc = instance + (C.UW if w == "uniform" else "")
    if alg in DETERMINISTIC_METHODS:
        t = val["per_event"].get((sc, arm, alg, None, "min_f1"))
        return None if t is None else (t, None)
    cand = [r for r in val["rows"] if r["scenario"] == sc and r["arm"] == arm and r["algorithm"] == alg
            and r["selection"] == "min_f1"]
    if not cand:
        return None
    mr = C.median_run(cand)
    return val["per_event"][(sc, arm, alg, mr["seed"], "min_f1")], mr["seed"]


def post_hoc(cfg, val: dict) -> dict:
    ph = cfg.phase6.phase7_post_hoc
    bs, et = ph.bootstrap, ph.event_test
    pre = cfg.phase6.phase6c.validation.paired
    from wfo.config import require

    seed = require(bs.seed, "phase6.yaml", "phase7_post_hoc.bootstrap.seed")
    insts = list(cfg.phase6.instances)
    seed_level = {r["instance"]: r for r in _read_csv(cfg.path(cfg.paths.outputs.phase6c_uniform_w))}
    rows = []
    for pi, pair in enumerate(ph.pairs):
        fam, pooled_a, pooled_b, pooled_insts = [], [], [], []
        for ii, ic in enumerate(insts):
            a = solution_t(cfg, val, ic.name, pair.a_w, pair.a_arm, pair.a_algorithm)
            b = solution_t(cfg, val, ic.name, pair.b_w, pair.b_arm, pair.b_algorithm)
            if a is None or b is None:
                continue
            (ta, sa), (tb, sb) = a, b
            pre_reg = (pair.a_arm == pre.arm and pair.a_algorithm == pre.algorithm and pair.b_arm == pre.against
                       and ic.level == pre.level)
            r = {"pair": pair.name, "instance": ic.name, "sub_region": ic.sub_region, "level": ic.level,
                 "label_wilcoxon": LABEL["pre"] if pre_reg else LABEL["post"], "label_bootstrap": LABEL["post"],
                 "a": f"{pair.a_algorithm} ({pair.a_w} w)", "b": f"{pair.b_algorithm} ({pair.b_w} w)",
                 "a_median_run_seed": sa, "b_median_run_seed": sb,
                 **wilcoxon_paired(ta - tb, et.alternative, et.zero_method),
                 **bootstrap_pair([ta], [tb], bs.resamples, bs.level, np.random.SeedSequence([seed, pi, ii]))}
            if pair.name == "nsga2_risk_vs_uniform" and ic.name in seed_level:
                s = seed_level[ic.name]
                r |= {"seed_level_mwu_p": _f(s["p"]), "seed_level_mwu_p_holm": _f(s["p_holm"]),
                      "seed_level_A12_risk_vs_uniform": _f(s["A12_risk_vs_uniform"]),
                      "seed_level_note": "consistency across optimiser runs (Phase 6c; seeds as samples)"}
            fam.append(r)
            if ic.level == et.pooled_level:
                pooled_a.append(ta)
                pooled_b.append(tb)
                pooled_insts.append(ic.name)
        for r, p in zip(fam, holm([r["p"] for r in fam])):
            r["p_holm"] = p
            r["significant_holm"] = None if p is None else bool(p < pre.alpha)
        rows += fam
        if pooled_a:
            d = np.concatenate([x - y for x, y in zip(pooled_a, pooled_b)])
            pre_reg = (pair.a_arm == pre.arm and pair.a_algorithm == pre.algorithm and pair.b_arm == pre.against)
            r = {"pair": pair.name, "instance": POOLED, "sub_region": "+".join(i.split("_")[0] for i in pooled_insts),
                 "level": et.pooled_level, "label_wilcoxon": LABEL["pre"] if pre_reg else LABEL["post"],
                 "label_bootstrap": LABEL["post"], "a": fam[0]["a"], "b": fam[0]["b"],
                 **wilcoxon_paired(d, et.alternative, et.zero_method),
                 **bootstrap_pair(pooled_a, pooled_b, bs.resamples, bs.level,
                                  np.random.SeedSequence([seed, pi, len(insts)])),
                 "p_holm": None}
            r["significant_holm"] = None
            r["significant_unadjusted"] = None if r["p"] is None else bool(r["p"] < pre.alpha)
            rows.append(r)
    return {"rows": rows, "design": {"pairs": [p.name for p in ph.pairs], "resamples": bs.resamples,
                                     "level": bs.level, "seed": seed, "interval": bs.interval,
                                     "stratify": bs.stratify, "alpha": pre.alpha,
                                     "share_thresholds_min": list(SHARE_THRESHOLDS_MIN)}}


def figure_cis(cfg, val: dict) -> list[dict]:
    """Mean validation t with a bootstrap 95 % CI per base instance for the four solutions of figure F6."""
    ph = cfg.phase6.phase7_post_hoc
    bs = ph.bootstrap
    sols = [("existing", "risk", "existing", "existing_anchored"), ("nsga2_uniform_w", "uniform", "nsga2_uniform_w", "nsga2"),
            ("greedy", "risk", "greedy", "greedy"), ("nsga2", "risk", MAIN_ARM, "nsga2")]
    out = []
    for ii, ic in enumerate(cfg.phase6.instances):
        if ic.level != ph.event_test.pooled_level:
            continue
        for si, (name, w, arm, alg) in enumerate(sols):
            t, seed = solution_t(cfg, val, ic.name, w, arm, alg)
            m, lo, hi = solution_ci(t, bs.resamples, bs.level,
                                    np.random.SeedSequence([bs.seed, len(ph.pairs) + si, ii]))
            out.append({"instance": ic.name, "solution": name, "median_run_seed": seed, "n_events": int(t.size),
                        "mean_t": m, "ci_low": lo, "ci_high": hi})
    return out


# ---------------------------------------------------------------- descriptive tables


def _read_csv(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _f(v):
    if v in (None, "", "None"):
        return None
    try:
        return float(v)
    except ValueError:
        return v


def instances_table(cfg, val: dict) -> list[dict]:
    from wfo.experiments import phase6c as C
    from wfo.model.instance import load_instance
    from wfo.model.problem import EvaluationCounter, Problem, problem_params

    ev = val["events"]
    b6 = {r["instance"]: r for r in _read_csv(cfg.path(cfg.paths.outputs.phase6b_instances))}
    districts = {s.name: list(s.districts) for s in cfg.region.sub_regions}
    labels = {s.name: s.label for s in cfg.region.sub_regions}
    ref_name = cfg.phase6.construction.reference_scenario
    rows = []
    for name, sub, level in [(i.name, i.sub_region, i.level) for i in cfg.phase6.instances] + [(ref_name, C.PROVINCE, "")]:
        inst = load_instance(cfg.path(cfg.scenarios.scenarios[name].instance))
        sc = cfg.scenarios.scenarios[name]
        p = Problem(inst, problem_params(cfg, name), counter=EvaluationCounter())
        m = val["mapping"].get(name) or C.instance_events(ev, sub, inst)
        train = int((ev["groups"][sub] & ~ev["validation"]).sum())
        rows.append({"instance": name, "role": "test instance" if name != ref_name else "scale case (descriptive; set B)",
                     "sub_region": sub if name != ref_name else "province",
                     "label": labels.get(sub, "Mugla province"),
                     "districts": ", ".join(districts.get(sub, ["all 13"])), "level": level,
                     "demand_cells": inst.n_cells,
                     "w_share_of_province": _f(b6[name]["w_share"]) if name in b6 else 1.0,
                     "heli_candidates": len(inst.heli_id), "engine_candidates": len(inst.engine_id),
                     "tower_candidates": len(inst.tower_id), "existing_heli": int(inst.heli_existing.sum()),
                     "existing_tower": int(inst.tower_existing.sum()), "K_h": sc.K_h, "K_a": sc.K_a, "K_t": sc.K_t,
                     "c": p.coverage_min, "events_train": train, "events_val": m["n_in_group"],
                     "events_val_used": m["n_used"], "n_var": p.n_var})
    return rows


def settings_table(cfg) -> list[dict]:
    a, e, p6 = cfg.algorithms, cfg.scenarios.experiment, cfg.phase6
    B = e.budget_evaluations
    seeds = list(p6.seeds)
    return [
        {"method": "GA", "settings": f"population {a.ga.pop_size}; SBX p = {a.ga.crossover_prob}, eta = "
                                     f"{a.ga.crossover_eta}, per-variable {a.ga.crossover_prob_var}; PM eta = "
                                     f"{a.ga.mutation_eta}, per-variable {a.ga.mutation_prob_var_per_n:g}/n; binary "
                                     f"tournament, Deb's feasibility rules; {e.n_weight_vectors} weighted-sum "
                                     "sub-runs sharing B",
         "budget": B, "seeds": f"{seeds[0]}-{seeds[-1]}", "role": "main comparison"},
        {"method": "PSO", "settings": f"swarm {a.pso.swarm_size}; constriction chi = {a.pso.chi}, c1 = c2 = "
                                      f"{a.pso.c1}; gbest; velocity clamp {a.pso.velocity_clamp}; v0 = 0; Deb's "
                                      f"rules for pbest/gbest; {e.n_weight_vectors} weighted-sum sub-runs sharing B",
         "budget": B, "seeds": f"{seeds[0]}-{seeds[-1]}", "role": "main comparison"},
        {"method": "NSGA-II", "settings": f"population {a.nsga2.pop_size}; SBX p = {a.nsga2.crossover_prob}, eta = "
                                          f"{a.nsga2.crossover_eta}; PM eta = {a.nsga2.mutation_eta}, per-variable "
                                          f"{a.nsga2.mutation_prob_var_per_n:g}/n; constraint domination",
         "budget": B, "seeds": f"{seeds[0]}-{seeds[-1]}", "role": "main comparison"},
        {"method": "Random search", "settings": "uniform random keys", "budget": B,
         "seeds": f"{seeds[0]}-{seeds[-1]}", "role": "baseline (descriptive)"},
        {"method": "Greedy", "settings": "all three types considered together at each step: add the candidate with "
                                         "the largest f1 reduction among the types with remaining quota (ties within "
                                         "1e-12: lowest index, helibase-engine-tower order); the tower constraint is "
                                         "checked only at the end, with no repair: if coverage < c the solution is "
                                         "reported as infeasible", "budget": "own count (not limited)", "seeds": "-",
         "role": "baseline (descriptive)"},
        {"method": "Existing layout", "settings": "existing helibases and towers fixed, the rest greedy; only where K "
                                                  "is at least the existing count", "budget": "own count",
         "seeds": "-", "role": "baseline (descriptive)"},
        {"method": "NSGA-II greedy-seeded", "settings": "as NSGA-II; one initial individual encodes greedy",
         "budget": "B minus greedy's evaluations", "seeds": f"{seeds[0]}-{seeds[-1]}",
         "role": "secondary (pre-registered)"},
        {"method": "NSGA-II uniform w", "settings": "as NSGA-II; w = 1/N", "budget": B,
         "seeds": "-".join(str(s) for s in (p6.arms["nsga2_uniform_w"].seeds[0], p6.arms["nsga2_uniform_w"].seeds[-1])),
         "role": "validation control"},
        {"method": "All", "settings": f"encoding {a.encoding}; HV reference point {list(a.common.hv_reference)} after "
                                      "ideal-nadir normalisation fixed per instance; archive snapshots at "
                                      f"{', '.join(str(s) for s in p6.snapshot_at)} evaluations",
         "budget": B, "seeds": "", "role": ""},
    ]


def sensitivity_table(cfg) -> list[dict]:
    rows = _read_csv(cfg.path(cfg.paths.outputs.phase6d_sensitivity))
    out = []
    for name in dict.fromkeys(r["scenario"] for r in rows):
        rs = [r for r in rows if r["scenario"] == name]
        g = lambda k: [float(r[k]) for r in rs]  # noqa: E731
        out.append({"label": LABEL["desc"], "scenario": name, "kind": rs[0]["kind"], "parameter": rs[0]["parameter"],
                    "value": rs[0]["value"], "instances": len(rs),
                    "nsga2_first": sum(r["nsga2_first"] == "True" for r in rs),
                    "kendall_tau_min": min(g("kendall_tau_vs_main")),
                    "nsga2_val_gain_pct_min": min(g("nsga2_gain_mean_t_pct")),
                    "nsga2_val_gain_pct_median": float(np.median(g("nsga2_gain_mean_t_pct"))),
                    "nsga2_val_gain_pct_max": max(g("nsga2_gain_mean_t_pct")),
                    "greedy_val_gain_pct_min": min(g("greedy_gain_mean_t_pct")),
                    "greedy_val_gain_pct_median": float(np.median(g("greedy_gain_mean_t_pct"))),
                    "greedy_val_gain_pct_max": max(g("greedy_gain_mean_t_pct")),
                    "nsga2_f1_gain_pct_median": float(np.median(g("nsga2_gain_f1_pct"))),
                    "jaccard_heli_mean": float(np.mean(g("jaccard_heli"))),
                    "jaccard_engine_mean": float(np.mean(g("jaccard_engine"))),
                    "jaccard_tower_mean": float(np.mean(g("jaccard_tower"))),
                    "regret_f1_pct_max": max(g("regret_f1_pct")),
                    "regret_val_pct_min": min(g("regret_val_mean_t_pct")),
                    "regret_val_pct_max": max(g("regret_val_mean_t_pct"))})
    return out


def timing_table(cfg) -> tuple[list[dict], dict]:
    rows = _read_csv(cfg.path(cfg.paths.outputs.phase6c_timing))
    summ = json.loads(cfg.path(cfg.paths.outputs.phase6c_summary).read_text(encoding="utf-8"))["timing"]
    insts = list(dict.fromkeys(r["instance"] for r in rows))
    out = []
    for m in dict.fromkeys(r["method"] for r in rows):
        row = {"label": LABEL["desc"], "method": m}
        for i in insts:
            r = next(x for x in rows if x["instance"] == i and x["method"] == m)
            row[f"{i}_s"] = float(r["wall_time_s_median"])
            row[f"{i}_evaluations"] = int(float(r["evaluations"]))
        out.append(row)
    cells = {i: int(float(next(x for x in rows if x["instance"] == i)["demand_cells"])) for i in insts}
    return out, {"machine": summ["machine"], "workers": summ.get("workers"), "demand_cells": cells,
                 "seeds": rows[0]["seeds"]}


def scale_table(cfg) -> list[dict]:
    keep = ["instance", "arm", "algorithm", "runs_complete", "hv_median", "f1_min_median", "f2_min_median",
            "archive_size_median", "runs_dominating_greedy", "runs_mutually_nondominated_greedy",
            "evaluations_median", "val_mean_t_min_f1_median", "val_share_within_threshold_min_f1_median", "n_events"]
    out = []
    for r in _read_csv(cfg.path(cfg.paths.outputs.phase6c_scale)):
        out.append({"label": "descriptive only (mugla_ref set B; no test)", **{k: _f(r.get(k)) for k in keep}})
    return out


# ---------------------------------------------------------------- table writers


def _is_p(key: str) -> bool:
    k = key.lower().replace(" ", "_")
    return k in ("p", "p_holm") or k.endswith("_p") or k.endswith("_p_holm")


def _fmt(v, key: str = "") -> str:
    if v is None:
        return "–"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        if _is_p(key):
            return f"{v:.2e}" if v < 1e-3 else f"{v:.4f}"
        if v.is_integer() and abs(v) < 1e6:
            return f"{int(v)}"
        return f"{v:.4g}" if abs(v) < 1e4 else f"{v:,.0f}"
    return str(v).replace("|", "/")


def write_table(cfg, name: str, rows: list[dict], title: str, notes: list[str], columns: list[str] | None = None,
                md_rows: list[dict] | None = None, directory: str | None = None) -> dict:
    """results/tables/<name>.csv (full precision) and <name>.md (formatted, with title, label and source notes;
    ``md_rows`` = a compact version for the Markdown file only; ``directory`` = another repo-relative folder)."""
    from wfo.experiments.phase6c import _write_csv

    d = cfg.path(directory or cfg.paths.outputs.tables_dir)
    d.mkdir(parents=True, exist_ok=True)
    columns = columns or list(dict.fromkeys(k for r in rows for k in r))
    _write_csv(d / f"{name}.csv", rows, columns)
    md = md_rows if md_rows is not None else rows
    md_cols = list(dict.fromkeys(k for r in md for k in r)) if md_rows is not None else columns
    lines = [f"# {name}: {title}", ""] + [f"- {n}" for n in notes] + [""]
    if md_rows is not None:
        lines += [f"- compact view; every column in {name}.csv", ""]
    lines.append("| " + " | ".join(md_cols) + " |")
    lines.append("|" + "---|" * len(md_cols))
    for r in md:
        lines.append("| " + " | ".join(_fmt(r.get(c), c) for c in md_cols) + " |")
    (d / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"csv": cfg.rel(d / f"{name}.csv"), "md": cfg.rel(d / f"{name}.md"), "rows": len(rows)}


def _ci(r: dict, key: str, digits: int = 2) -> str:
    return (f"{r[key]:+.{digits}f} [{r[key + '_ci_low']:+.{digits}f}, {r[key + '_ci_high']:+.{digits}f}]"
            if r.get(key) is not None else None)


def validation_md(rows: list[dict]) -> list[dict]:
    return [{"pair": r["pair"], "instance": r["instance"], "Wilcoxon label": r["label_wilcoxon"],
             "n": r["n_events"], "n non-zero": r["n_nonzero"], "mean t a / b [min]": f"{r['a_mean_t']:.2f} / "
             f"{r['b_mean_t']:.2f}", "diff mean t [95% CI] (min)": _ci(r, "diff_mean_t"), "p": r["p"],
             "p Holm": r["p_holm"], "diff share <= 15 min [95% CI]": _ci(r, "diff_share_within_15", 3),
             "diff share <= 20 min [95% CI]": _ci(r, "diff_share_within_20", 3),
             "seed-level MWU p Holm": r.get("seed_level_mwu_p_holm")} for r in rows]


# ---------------------------------------------------------------- report


def cmd_report(cfg, args) -> int:
    from wfo.viz import paper

    out = cfg.paths.outputs
    focus = "R4_base"
    runs = load_runs(cfg, keep_archives=(focus,))
    tests = main_tests(cfg, runs)
    seeded = seeded_tests(cfg, runs)
    fried = friedman_table(cfg, runs)
    anytime = anytime_table(cfg, runs)
    hv_desc = hv_descriptive(cfg, runs)
    log.info("Friedman chi2 %.3f p %.2e; mean ranks %s; CD %.3f", fried["chi2"], fried["p"], fried["mean_rank"],
             fried["cd"])
    val = validation_solutions(cfg)
    ph = post_hoc(cfg, val)
    cis = figure_cis(cfg, val)
    inst_rows = instances_table(cfg, val)
    timing, machine = timing_table(cfg)
    sens = sensitivity_table(cfg)
    scale = scale_table(cfg)

    src = "source: results/runs/phase6 (final archive HV per run)"
    tabs = {
        "T1_instances": write_table(cfg, "T1_instances", inst_rows, "instance characteristics",
                                    ["descriptive; sources: data/processed/phase6/*.npz, configs/scenarios.yaml, "
                                     "results/summary/phase6b_instances.csv, validation event mapping (Phase 6c rule)",
                                     "c = coverage of the existing towers (share of w seen by at least one tower)",
                                     "events_val = 2022-2025 events in the sub-region's districts; used = mapped to a "
                                     "demand cell of the instance",
                                     "mugla_ref set the budget B (Phase 5b) and enters no test"]),
        "T2_settings": write_table(cfg, "T2_settings", settings_table(cfg), "algorithm settings and budget",
                                   ["sources: configs/algorithms.yaml, configs/scenarios.yaml, configs/phase6.yaml",
                                    "tuned on synthetic_medium (Phase 5, 5b); budgets in objective evaluations"]),
        "T3_tests": write_table(cfg, "T3_tests", tests + seeded,
                                "per-instance Mann-Whitney U on final archive HV, Holm p and A12",
                                ["pre-registered (phase6.yaml statistics; decisions.md 2026-12-09, 2026-12-12)", src,
                                 "main family: Holm over the 3 pairs within each instance; secondary family "
                                 "(greedy-seeded vs unseeded NSGA-II): Holm over the 12 instances",
                                 "A12 = P(HV_a > HV_b) + 0.5 P(HV_a = HV_b); alpha = 0.05 two-sided",
                                 "median_x / median_y = median HV of a / b over 20 seeds"]),
        "T4_friedman_nemenyi": write_table(
            cfg, "T4_friedman_nemenyi",
            [{"test": "Friedman", "label": LABEL["pre"], "n_blocks": fried["n_blocks"], "k": fried["k"],
              "chi2": fried["chi2"], "p": fried["p"], "significant": fried["significant"], "a": None, "b": None,
              "rank_difference": None, "cd": None}]
            + [{"test": "Nemenyi", "label": LABEL["pre"], "n_blocks": fried["n_blocks"], "k": fried["k"], "chi2": None,
                "p": None, "significant": p["significant"], "a": p["a"], "b": p["b"],
                "rank_difference": p["rank_difference"], "cd": p["cd"]} for p in fried["pairs"]]
            + [{"test": f"mean rank {a}", "label": LABEL["pre"], "n_blocks": fried["n_blocks"], "k": fried["k"],
                "chi2": None, "p": None, "significant": None, "a": a, "b": None,
                "rank_difference": fried["mean_rank"][a], "cd": None} for a in fried["algorithms"]],
            "Friedman test and Nemenyi post hoc on median HV across the 12 instances (main arm)",
            ["pre-registered", src + "; statistic = median over 20 seeds per instance and algorithm",
             "rank 1 = highest median HV; CD = q_0.05 sqrt(k(k+1)/(6N)), q from the studentized range (Demsar 2006)",
             "for mean-rank rows, rank_difference holds the mean rank"]),
        "T5_validation": write_table(
            cfg, "T5_validation", ph["rows"],
            "event-level validation comparisons: Wilcoxon signed-rank and bootstrap 95 % CIs",
            ["post hoc (decisions.md 2026-12-10 Phase 6d item 1, details 2026-12-12), except the Wilcoxon of NSGA-II "
             "vs existing at the base level (pre-registered, Phase 6c)",
             "sources: results/runs/phase6 (median-run min-f1 solutions, Phase 6c rule), validation events "
             "2022-2025 (FIRMS), results/summary/phase6c_uniform_w.csv for the seed-level columns",
             "diff = a - b per event (t in minutes; negative = a faster); shares in [0, 1]",
             f"bootstrap: {cfg.phase6.phase7_post_hoc.bootstrap.resamples} resamples of events within each "
             "sub-region, percentile CI; seed in phase6.yaml",
             "Holm across the instances within each pair; pooled rows (4 base instances, n = 56) are unadjusted",
             "per-instance n is small (10-24 events)",
             "seed-level Mann-Whitney columns = consistency across optimiser runs, not evidence about other fires"],
            md_rows=validation_md(ph["rows"])),
        "T6_sensitivity": write_table(cfg, "T6_sensitivity", sens, "one-at-a-time sensitivity summary (4 base instances)",
                                      ["descriptive (no tests); source: results/summary/phase6d_sensitivity.csv",
                                       "val gain = (existing - method) / existing in validation mean t, %; regret = "
                                       "main solution under the scenario vs the scenario's own median-run solution, %",
                                       "main row: Phase 6 runs (20 seeds); scenarios: 10 seeds (600-609)",
                                       "slope_no_cap has no value (no cap); threshold_20 re-evaluates the main runs"]),
        "T7_timing": write_table(cfg, "T7_timing", timing, "sequential wall time per run (median of 3 seeds)",
                                 ["descriptive; source: results/summary/phase6c_timing.csv",
                                  f"one worker, nothing else running; seeds {machine['seeds']}",
                                  "machine: " + ", ".join(f"{k} {v}" for k, v in machine["machine"].items()
                                                          if not isinstance(v, (dict, list))),
                                  "demand cells: " + ", ".join(f"{k} {v}" for k, v in machine["demand_cells"].items())]),
        "S1_anytime": write_table(cfg, "S1_anytime", anytime, "median HV and ranking at 10k / 25k / 50k evaluations",
                                  ["exploratory (no tests); source: archive snapshots in results/runs/phase6",
                                   "random search descriptive"]),
        "S2_scale_case": write_table(cfg, "S2_scale_case", scale, "scale case mugla_ref",
                                     ["descriptive only: mugla_ref set B in Phase 5b and enters no test",
                                      "source: results/summary/phase6c_scale_mugla_ref.csv",
                                      "greedy and the existing layout are single solutions: their HV is not "
                                      "comparable with archive HV (decisions.md 2026-12-09, Phase 6c)"]),
        "S3_hv_descriptive": write_table(cfg, "S3_hv_descriptive", hv_desc, "final HV per instance and method",
                                         ["main arm: input of the pre-registered tests; random search and the "
                                          "greedy-seeded arm descriptive", src]),
    }

    figs = paper.make_all_figures(cfg, runs=runs, fried=fried, anytime=anytime, cis=cis, val=val, focus=focus)
    sig_main = [r for r in tests if r["significant"]]
    summary = {
        "labels": LABEL,
        "main_tests": {"rows": tests, "significant_pairs": len(sig_main), "pairs": len(tests),
                       "nsga2_best_median_all": all(
                           max(cfg.phase6.arms[MAIN_ARM].algorithms,
                               key=lambda a: float(np.median(_hv(runs, MAIN_ARM, ic.name, a)))) == "nsga2"
                           for ic in cfg.phase6.instances)},
        "friedman_nemenyi": fried, "seeded": seeded, "anytime": anytime, "post_hoc": ph, "figure_cis": cis,
        "tables": tabs, "figures": figs,
        "note": "no optimisation runs in Phase 7; every number derives from the run files and the Phase 6b-6d "
                "summaries listed per table",
    }
    _summary(cfg, summary)
    print(f"main tests: {len(sig_main)}/{len(tests)} significant after Holm; Friedman p = {fried['p']:.2e}; "
          f"seeded: {sum(bool(r['significant']) for r in seeded)}/12 significant after Holm")
    return 0


def _summary(cfg, data: dict) -> None:
    from wfo.experiments.phase5 import _update_summary

    for k, v in data.items():
        _update_summary(cfg, k, _to_builtin(v), cfg.paths.outputs.phase7_summary)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m wfo.experiments.phase7", description=__doc__.splitlines()[0])
    parser.add_argument("--config-dir", type=Path, default=default_config_dir())
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("report")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_all(args.config_dir)
    return {"report": cmd_report}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
