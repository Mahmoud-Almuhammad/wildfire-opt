"""Phase 4 conflict figure: random solutions with pilot NSGA-II fronts and the baselines.

Two panels per scenario: f1 vs f2 and f1 vs f2_alt. Random solutions are neutral
grey (filled = feasible, hollow = violates the tower constraint); categorical
slots in fixed order: pilot NSGA-II fronts (blue, one marker per seed), greedy
(orange), existing-anchored (aqua). Same reference palette as wfo.viz.maps.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from wfo.viz.maps import DPI, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, TYPE_STYLE

NSGA_COLOUR = TYPE_STYLE["heli"][1]      # slot 1 (blue)
GREEDY_COLOUR = TYPE_STYLE["engine"][1]  # slot 2 (orange)
ANCHOR_COLOUR = TYPE_STYLE["tower"][1]   # slot 3 (aqua)
RANDOM_COLOUR = "#9c9c9c"
GRID_COLOUR = "#e7e7e7"
SEED_MARKERS = ("o", "s", "^", "D", "v")
LABELS = {"f1": "f1 = Σ w·t  [min]", "f2": "f2 = Σ w·(g·t)²  [min²]", "f2_alt": "f2_alt = Σ w·[t > T]  (share of w)"}


def conflict_figure(conflict: dict, base: dict, scenario: str, out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    pts = {k: np.asarray(v) for k, v in conflict["random_points"].items()}
    feas = pts["g"] <= 0
    r = conflict["random"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), facecolor=SURFACE, layout="constrained")
    for ax, obj in zip(axes, ("f2", "f2_alt")):
        ax.set_facecolor(SURFACE)
        ax.scatter(pts["f1"][feas], pts[obj][feas], s=8, color=RANDOM_COLOUR, linewidths=0, alpha=0.6, zorder=2)
        ax.scatter(pts["f1"][~feas], pts[obj][~feas], s=8, facecolors="none", edgecolors=RANDOM_COLOUR,
                   linewidths=0.6, alpha=0.6, zorder=2)
        for run, marker in zip(conflict["pilot_nsga2"][f"f1_{obj}"], SEED_MARKERS):
            front = sorted(run["front"], key=lambda f: f["f1"])
            if front:
                ax.plot([f["f1"] for f in front], [f[obj] for f in front], color=NSGA_COLOUR, linewidth=1.2,
                        marker=marker, markersize=5, markeredgecolor=SURFACE, markeredgewidth=0.8, zorder=4)
        for key, colour, marker in (("greedy", GREEDY_COLOUR, "*"), ("existing_anchored", ANCHOR_COLOUR, "P")):
            b = base[key]
            ax.scatter([b["f1"]], [b[obj]], s=110, marker=marker, color=colour, edgecolors=TEXT_PRIMARY,
                       linewidths=0.8, zorder=5)
        rho, rho_top = r[f"rho_f1_{obj}"], r[f"rho_f1_{obj}_top"]
        fmt = lambda v: "n/a" if v is None else f"{v:.3f}"  # noqa: E731
        ax.set_title(f"f1 vs {obj}: Spearman ρ = {fmt(rho)} (all {r['n']}), {fmt(rho_top)} (best {r['n_top']} by f1)",
                     fontsize=9, color=TEXT_PRIMARY, loc="left")
        ax.set_xlabel(LABELS["f1"], fontsize=8, color=TEXT_SECONDARY)
        ax.set_ylabel(LABELS[obj], fontsize=8, color=TEXT_SECONDARY)
        ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
        ax.grid(color=GRID_COLOUR, linewidth=0.6, zorder=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID_COLOUR)
    seeds = [run["seed"] for run in conflict["pilot_nsga2"]["f1_f2"]]
    n_eval = conflict["pilot_nsga2"]["f1_f2"][0]["budget"] if seeds else 0
    handles = [
        Line2D([], [], marker="o", linestyle="", markersize=5, color=RANDOM_COLOUR, label="random solution, feasible"),
        Line2D([], [], marker="o", linestyle="", markersize=5, markerfacecolor="none", markeredgecolor=RANDOM_COLOUR,
               label="random solution, violates tower constraint"),
        *[Line2D([], [], color=NSGA_COLOUR, marker=m, markersize=5, markeredgecolor=SURFACE, linewidth=1.2,
                 label=f"pilot NSGA-II front, seed {s} ({n_eval} evaluations)") for s, m in zip(seeds, SEED_MARKERS)],
        Line2D([], [], marker="*", linestyle="", markersize=10, color=GREEDY_COLOUR, markeredgecolor=TEXT_PRIMARY,
               label="greedy"),
        Line2D([], [], marker="P", linestyle="", markersize=9, color=ANCHOR_COLOUR, markeredgecolor=TEXT_PRIMARY,
               label="existing-anchored"),
    ]
    fig.legend(handles=handles, loc="outside right center", fontsize=7, frameon=False)
    info = conflict["info"]
    K = info["K"]
    fig.suptitle(f"{scenario}: {info['n_cells']:,} cells, K = {K['heli']} helibases / {K['engine']} engines / "
                 f"{K['tower']} towers; tower constraint c = {info['coverage_min']:.3f} "
                 f"({r['feasible_share']:.0%} of random solutions feasible)",
                 fontsize=10, color=TEXT_PRIMARY, x=0.01, ha="left")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI, facecolor=SURFACE)
    plt.close(fig)
