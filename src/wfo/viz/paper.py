"""Paper figures F1-F8 (results/figures/paper, PDF + PNG at 300 dpi).

One palette and one method order everywhere: GA (blue), PSO (orange), NSGA-II (aqua), random search (grey) - the
categorical slots of the reference palette in fixed order, as in every earlier figure - then greedy (dark grey
star), the existing layout (black plus), uniform-w NSGA-II (violet diamond) and greedy-seeded NSGA-II (magenta).
Sub-regions in F1 use neutral greys, so no colour means both a sub-region and an algorithm. Identity never rests on
colour alone: every series also has a marker shape, a legend entry or an axis label.
"""

from __future__ import annotations

import numpy as np

from wfo.viz.maps import DPI, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY
from wfo.viz.phase6c import GRID_COLOUR, _plt

ORDER = ["ga", "pso", "nsga2", "random_search"]
STYLE = {  # key -> (label, colour, marker)
    "ga": ("GA", "#257de0", "o"),
    "pso": ("PSO", "#f47230", "s"),
    "nsga2": ("NSGA-II", "#00b894", "^"),
    "random_search": ("Random search", "#9c9c9c", "v"),
    "greedy": ("Greedy", "#666666", "*"),
    "existing": ("Existing layout", "#191919", "P"),
    "nsga2_uniform_w": ("NSGA-II, uniform w", "#6a4ce2", "D"),
    "nsga2_greedy_seeded": ("NSGA-II, greedy-seeded", "#ee7fac", "^"),
}
REGION_GREYS = ["#c2c2c2", "#e8e8e8", "#9c9c9c", "#d4d4d4"]   # R1-R4 fills in F1 (neighbours differ)
LEVEL_LABEL = {"low": "low", "base": "base", "high": "high"}
FORMATS = ("pdf", "png")


def _paths(cfg, stem: str) -> list:
    d = cfg.path(cfg.paths.outputs.paper_figures_dir)
    return [d / f"{stem}.{ext}" for ext in FORMATS]


def _save(cfg, fig, stem: str) -> list[str]:
    paths = _paths(cfg, stem)
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(p, dpi=DPI, facecolor=SURFACE, bbox_inches="tight")
    _plt().close(fig)
    return [cfg.rel(p) for p in paths]


def _style(ax, grid_axis: str = "y") -> None:
    ax.set_facecolor(SURFACE)
    ax.tick_params(labelsize=7, colors=TEXT_SECONDARY, length=2)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID_COLOUR, linewidth=0.6, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID_COLOUR)


def _grid_of_instances(cfg):
    subs = list(dict.fromkeys(i.sub_region for i in cfg.phase6.instances))
    levels = list(dict.fromkeys(i.level for i in cfg.phase6.instances))
    name = {(i.sub_region, i.level): i.name for i in cfg.phase6.instances}
    return subs, levels, name


def _legend(fig, keys, ncol=None, y=1.0, kind="marker"):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    handles = []
    for k in keys:
        label, colour, marker = STYLE[k]
        if kind == "patch":
            handles.append(Patch(facecolor=colour, edgecolor=colour, alpha=0.55, label=label))
        else:
            handles.append(Line2D([], [], color=colour, marker=marker, linestyle="-" if kind == "line" else "",
                                  markersize=6, linewidth=1.6, label=label))
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, y), ncol=ncol or len(keys), frameon=False,
               fontsize=8, labelcolor=TEXT_PRIMARY)


# ---------------------------------------------------------------- F1 study area


def f1_study_area(cfg) -> list[str]:
    import geopandas as gpd

    from wfo.experiments.phase6a import _group_stats, assignment
    from wfo.model.problem import HELI, TOWER
    from wfo.viz.phase6a import subregions_map

    a = assignment(cfg)
    groups = {s.name: list(s.districts) for s in cfg.region.sub_regions}
    labels = {s.name: s.label for s in cfg.region.sub_regions}
    stats = a["district_stats"]
    total_w = sum(s["w"] for s in stats.values())
    gs = _group_stats(groups, stats)
    info = {g: {"w_share": gs[g]["w"] / total_w, "outside_cells_assigned": gs[g]["outside_cells_assigned"],
                "existing": {t: gs[g][f"existing_{t}"] for t in (HELI, TOWER)}} for g in groups}
    grid = gpd.read_file(cfg.path(cfg.paths.outputs.grid), layer="grid")
    province = gpd.read_file(cfg.path(cfg.paths.outputs.admin), layer="province").to_crs(a["districts"].crs)
    ref = a["ref"]
    owner = {d: g for g, ds in groups.items() for d in ds}
    cell_group = dict(zip(ref.cell_id.tolist(), (owner[d] for d in a["cell"])))
    paths = _paths(cfg, "F1_study_area")
    subregions_map(grid, cell_group, a["districts"], province, groups, labels,
                   {t: getattr(ref, f"{t}_xy")[getattr(ref, f"{t}_existing")] for t in (HELI, TOWER)}, info, paths,
                   colours=REGION_GREYS, title="", legend_loc="center left", legend_anchor=(1.0, 0.5))
    return [cfg.rel(p) for p in paths]


# ---------------------------------------------------------------- F2 HV box plots


def f2_hv_boxes(cfg, runs) -> list[str]:
    plt = _plt()
    subs, levels, name = _grid_of_instances(cfg)
    fig, axes = plt.subplots(len(subs), len(levels), figsize=(7.2, 1.85 * len(subs) + 0.6), facecolor=SURFACE,
                             squeeze=False)
    rng = np.random.default_rng(0)  # jitter of the seed dots only (display)
    for r, sub in enumerate(subs):
        for c, lev in enumerate(levels):
            ax = axes[r][c]
            _style(ax)
            inst = name[(sub, lev)]
            for k, alg in enumerate(ORDER):
                arm = "main" if alg != "random_search" else "random"
                v = np.array([x["hv"] for x in runs[(arm, inst, alg)]])
                label, colour, marker = STYLE[alg]
                ax.boxplot(v, positions=[k], widths=0.55, patch_artist=True, showfliers=False,
                           medianprops={"color": TEXT_PRIMARY, "linewidth": 1.1},
                           boxprops={"facecolor": colour, "alpha": 0.35, "edgecolor": colour},
                           whiskerprops={"color": colour}, capprops={"color": colour})
                ax.scatter(k + rng.uniform(-0.16, 0.16, v.size), v, s=5, color=colour, marker=marker, zorder=3,
                           linewidths=0)
            ax.set_xticks(range(len(ORDER)), ["GA", "PSO", "NSGA-II", "RS"] if r == len(subs) - 1 else [])
            ax.set_title(inst, fontsize=8, color=TEXT_PRIMARY, loc="left", pad=2)
            if c == 0:
                ax.set_ylabel("final archive HV", fontsize=7, color=TEXT_SECONDARY)
    _legend(fig, ORDER, y=1.0, kind="patch")
    fig.tight_layout(rect=(0, 0, 1, 0.965), h_pad=0.6, w_pad=0.6)
    return _save(cfg, fig, "F2_hv_boxes")


# ---------------------------------------------------------------- F3 critical-difference diagram


def f3_cd_diagram(cfg, fried: dict) -> list[str]:
    plt = _plt()
    algs, k = fried["algorithms"], fried["k"]
    ranks, cd = fried["mean_rank"], fried["cd"]
    fig, ax = plt.subplots(figsize=(6.0, 2.0), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    ax.set_xlim(k + 0.25, 0.75)                # rank 1 (best) on the right
    ax.set_ylim(-1.6, 1.0)
    ax.axis("off")
    ax.plot([1, k], [0, 0], color=TEXT_PRIMARY, linewidth=1)
    for t in range(1, k + 1):
        ax.plot([t, t], [0, 0.08], color=TEXT_PRIMARY, linewidth=1)
        ax.text(t, 0.16, str(t), ha="center", va="bottom", fontsize=8, color=TEXT_PRIMARY)
    ax.text((k + 1) / 2, 0.55, "mean rank of median HV over 12 instances (1 = best)", ha="center", fontsize=8,
            color=TEXT_SECONDARY)
    order = sorted(algs, key=lambda a: ranks[a])
    for j, a in enumerate(order):
        label, colour, marker = STYLE[a]
        y = -0.45 - 0.38 * j
        ax.plot([ranks[a], ranks[a]], [0, y], color=colour, linewidth=1.2)
        ax.scatter([ranks[a]], [0], s=36, color=colour, marker=marker, zorder=4)
        right = ranks[a] <= (k + 1) / 2
        x_end = 0.85 if right else k + 0.15
        ax.plot([ranks[a], x_end], [y, y], color=colour, linewidth=1.2)
        ax.text(x_end, y, f" {label} ({ranks[a]:.2f}) " if right else f" ({ranks[a]:.2f}) {label} ",
                ha="left" if right else "right", va="center", fontsize=8, color=TEXT_PRIMARY)
    # CD bar
    x0 = k
    ax.plot([x0, x0 - cd], [0.85, 0.85], color=TEXT_PRIMARY, linewidth=1.6)
    for x in (x0, x0 - cd):
        ax.plot([x, x], [0.8, 0.9], color=TEXT_PRIMARY, linewidth=1)
    ax.text(x0 - cd / 2, 0.92, f"CD = {cd:.2f} (Nemenyi, alpha = {fried['alpha']:g})", ha="center", va="bottom",
            fontsize=7, color=TEXT_SECONDARY)
    # cliques: groups whose mean ranks differ by less than CD
    cliques = []
    for i, a in enumerate(order):
        grp = [b for b in order[i:] if ranks[b] - ranks[a] < cd]
        if len(grp) > 1 and not any(set(grp) <= set(c) for c in cliques):
            cliques.append(grp)
    for j, grp in enumerate(cliques):
        y = -0.25 - 0.08 * j
        ax.plot([ranks[grp[0]] - 0.03, ranks[grp[-1]] + 0.03], [y, y], color=TEXT_PRIMARY, linewidth=3)
    ax.text(k + 0.2, -1.55, f"Friedman chi2 = {fried['chi2']:.1f}, p = {fried['p']:.1e}; "
            + ("no pair joined: every pair differs" if not cliques else "bars join pairs that do not differ"),
            ha="left", fontsize=7, color=TEXT_SECONDARY)
    return _save(cfg, fig, "F3_cd_diagram")


# ---------------------------------------------------------------- F4 anytime HV


def f4_anytime(cfg, anytime: list[dict]) -> list[str]:
    plt = _plt()
    subs, levels, name = _grid_of_instances(cfg)
    snaps = list(cfg.phase6.snapshot_at)
    fig, axes = plt.subplots(len(subs), len(levels), figsize=(7.2, 1.85 * len(subs) + 0.6), facecolor=SURFACE,
                             squeeze=False, sharex=True)
    by = {(r["instance"], r["evaluations"]): r for r in anytime}
    for r, sub in enumerate(subs):
        for c, lev in enumerate(levels):
            ax = axes[r][c]
            _style(ax)
            inst = name[(sub, lev)]
            for alg in ORDER:
                label, colour, marker = STYLE[alg]
                ax.plot([s / 1000 for s in snaps], [by[(inst, s)][f"hv_{alg}"] for s in snaps], color=colour,
                        marker=marker, markersize=4, linewidth=1.4)
            ax.set_title(inst, fontsize=8, color=TEXT_PRIMARY, loc="left", pad=2)
            ax.set_xticks([s / 1000 for s in snaps])
            if r == len(subs) - 1:
                ax.set_xlabel("evaluations (thousands)", fontsize=7, color=TEXT_SECONDARY)
            if c == 0:
                ax.set_ylabel("median archive HV", fontsize=7, color=TEXT_SECONDARY)
    _legend(fig, ORDER, y=1.0, kind="line")
    fig.tight_layout(rect=(0, 0, 1, 0.965), h_pad=0.6, w_pad=0.6)
    return _save(cfg, fig, "F4_anytime_hv")


# ---------------------------------------------------------------- F5 Pareto fronts


def pooled_front(points) -> np.ndarray:
    from wfo.algorithms.baselines import nondominated_2d

    F = np.asarray(points, float)
    F = F[nondominated_2d(F)]
    return F[np.argsort(F[:, 0])]


def f5_fronts(cfg, runs, instance: str) -> list[str]:
    """Left: every method with greedy and the existing layout; right: zoom on the algorithms' fronts and greedy."""
    plt = _plt()
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.0), facecolor=SURFACE, gridspec_kw={"wspace": 0.25})
    fronts = {}
    for alg in ORDER:
        arm = "main" if alg != "random_search" else "random"
        fronts[alg] = pooled_front([p for r in runs[(arm, instance, alg)] for p in r["archive"]])
    singles = {}
    for key, arm, alg in (("greedy", "greedy", "greedy"), ("existing", "existing", "existing_anchored")):
        r = runs[(arm, instance, alg)][0]
        singles[key] = (r["f1_min"], r["f2_min"])
    for j, ax in enumerate(axes):
        _style(ax, grid_axis="both")
        algs = ORDER if j == 0 else [a for a in ORDER if a != "random_search"]
        for alg in algs:
            F = fronts[alg]
            label, colour, marker = STYLE[alg]
            ax.step(F[:, 0], F[:, 1], where="post", color=colour, linewidth=1.2, alpha=0.8)
            ax.scatter(F[:, 0], F[:, 1], s=16 if j == 0 else 24, color=colour, marker=marker, edgecolor=SURFACE,
                       linewidth=0.5, zorder=3, label=f"{label} ({len(F)} points)")
        for key in (("greedy", "existing") if j == 0 else ("greedy",)):
            label, colour, marker = STYLE[key]
            ax.scatter(*singles[key], s=110 if key == "greedy" else 70, color=colour, marker=marker,
                       edgecolor=SURFACE, linewidth=0.8, zorder=5, label=f"{label} (single solution)")
        ax.set_xlabel("f1: risk-weighted mean response time [min]", fontsize=8, color=TEXT_SECONDARY)
        if j == 0:
            ax.set_ylabel("f2: risk-weighted burned-area proxy [min$^2$]", fontsize=8, color=TEXT_SECONDARY)
            ax.legend(fontsize=7, frameon=False, labelcolor=TEXT_PRIMARY, loc="upper left")
            ax.set_title(f"{instance}: pooled non-dominated fronts of 20 runs (training w)", fontsize=9,
                         color=TEXT_PRIMARY, loc="left")
        else:
            ax.set_title("zoom: GA, PSO, NSGA-II and greedy", fontsize=9, color=TEXT_PRIMARY, loc="left")
    return _save(cfg, fig, f"F5_fronts_{instance}")


# ---------------------------------------------------------------- F6 validation with CIs


def f6_validation(cfg, cis: list[dict]) -> list[str]:
    plt = _plt()
    sols = ["existing", "nsga2_uniform_w", "greedy", "nsga2"]
    insts = list(dict.fromkeys(r["instance"] for r in cis))
    by = {(r["instance"], r["solution"]): r for r in cis}
    fig, ax = plt.subplots(figsize=(6.6, 3.4), facecolor=SURFACE)
    _style(ax)
    off = np.linspace(-0.27, 0.27, len(sols))
    for j, s in enumerate(sols):
        label, colour, marker = STYLE[s]
        x = np.arange(len(insts)) + off[j]
        m = np.array([by[(i, s)]["mean_t"] for i in insts])
        lo = np.array([by[(i, s)]["ci_low"] for i in insts])
        hi = np.array([by[(i, s)]["ci_high"] for i in insts])
        ax.errorbar(x, m, yerr=[m - lo, hi - m], fmt="none", ecolor=colour, elinewidth=1.4, capsize=2.5, zorder=2)
        ax.scatter(x, m, s=60 if marker == "*" else 34, color=colour, marker=marker, edgecolor=SURFACE,
                   linewidth=0.7, zorder=3, label=label + (" (median run)" if s.startswith("nsga2") else ""))
    ax.set_xticks(range(len(insts)), [f"{i}\n(n = {by[(i, sols[0])]['n_events']} events)" for i in insts])
    ax.set_ylabel("mean response time at 2022-2025 events [min]", fontsize=8, color=TEXT_SECONDARY)
    ax.legend(fontsize=7, frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.12),
              labelcolor=TEXT_PRIMARY)
    ax.text(0, -0.25, "bars: bootstrap 95 % CI over the sub-region's events (10,000 resamples)", transform=ax.transAxes,
            fontsize=7, color=TEXT_SECONDARY)
    return _save(cfg, fig, "F6_validation")


# ---------------------------------------------------------------- F7 maps, F8 sensitivity


def f7_maps(cfg, val: dict, cis: list[dict]) -> list[str]:
    from wfo.viz.phase6c import layout_map

    out = []
    for r in cis:
        if r["solution"] != "nsga2":
            continue
        inst = r["instance"]
        paths = _paths(cfg, f"F7_map_{inst}")
        layout_map(cfg, inst, r["median_run_seed"], val["events"], val["mapping"][inst], paths)
        out += [cfg.rel(p) for p in paths]
    return out


PARAM = {  # parameter -> (label, unit, scale of the stored value)
    "helicopter_speed_kmh": ("Helicopter speed", "km/h", 1.0),
    "engine_speed_condition": ("Engine road speeds", "", None),
    "slope_cap_deg": ("Slope cap in A(t)", "deg", 1.0),
    "kde_bandwidth_m": ("KDE bandwidth h", "km", 1e-3),
    "background_share": ("Background share in w", "", 1.0),
    "weights_form": ("Form of w", "", None),
    "density_unit": ("Density from", "", None),
    "delta_none_min": ("Detection delay without tower", "min", 1.0),
    "threshold_min": ("Threshold T", "min", 1.0),
}


def main_values(cfg) -> dict:
    m = cfg.scenarios.model
    return {"helicopter_speed_kmh": cfg.resources.helicopter.speed_kmh,
            "engine_speed_condition": cfg.resources.engine.speed_condition,
            "slope_cap_deg": m.burned_area.slope_cap_deg, "kde_bandwidth_m": cfg.risk.density.kde_bandwidth_m,
            "background_share": cfg.risk.weights.background_share, "weights_form": cfg.risk.weights.form,
            "density_unit": cfg.risk.density.unit, "delta_none_min": m.detection_delay_min.without_tower,
            "threshold_min": m.coverage_threshold_min}


def scenario_label(cfg):
    base = main_values(cfg)

    def fmt(param, v):
        label, unit, scale = PARAM[param]
        if v is None or v == "":
            return "none"
        if scale is None:
            return str(v).replace("_", " ")
        return f"{float(v) * scale:g}" + (f" {unit}" if unit else "")

    def label(r):
        if r["scenario"] == "main":
            return "Main setting"
        p = r["parameter"]
        return f"{PARAM[p][0]}: {fmt(p, base[p])} → {fmt(p, r['value'])}"

    return label


def f8_sensitivity(cfg) -> list[str]:
    import json

    from wfo.viz.phase6d import sensitivity_figure

    rows = json.loads(cfg.path(cfg.paths.outputs.phase6d_summary).read_text(encoding="utf-8"))["report"]["rows"]
    paths = _paths(cfg, "F8_sensitivity")
    sensitivity_figure(cfg, rows, paths, label_fn=scenario_label(cfg))
    return [cfg.rel(p) for p in paths]


def make_all_figures(cfg, runs, fried, anytime, cis, val, focus: str) -> dict:
    return {"F1": f1_study_area(cfg), "F2": f2_hv_boxes(cfg, runs), "F3": f3_cd_diagram(cfg, fried),
            "F4": f4_anytime(cfg, anytime), "F5": f5_fronts(cfg, runs, focus), "F6": f6_validation(cfg, cis),
            "F7": f7_maps(cfg, val, cis), "F8": f8_sensitivity(cfg)}
