"""Phase 5 figures: convergence (budget study) and archive fronts (final runs).

Categorical slots in fixed order (same reference palette as wfo.viz.maps): GA = slot 1 (blue),
PSO = slot 2 (orange), NSGA-II = slot 3 (aqua); random search is neutral grey; greedy and
existing-anchored are dark neutral markers with distinct shapes.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from wfo.viz.maps import DPI, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, TYPE_STYLE

STYLE = {  # algorithm -> (label, colour)
    "ga": ("GA (weighted sums)", TYPE_STYLE["heli"][1]),
    "pso": ("PSO (weighted sums)", TYPE_STYLE["engine"][1]),
    "nsga2": ("NSGA-II", TYPE_STYLE["tower"][1]),
    "random_search": ("random search", "#9c9c9c"),
}
GRID_COLOUR = "#e7e7e7"
BASELINE_MARKERS = {"greedy": ("greedy", "*", 140), "existing_anchored": ("existing-anchored", "P", 90)}


def _style_axes(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
    ax.grid(color=GRID_COLOUR, linewidth=0.6, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID_COLOUR)


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _save(fig, out_path: Path) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI, facecolor=SURFACE)
    _plt().close(fig)


def convergence_figure(curves: dict, checkpoints: np.ndarray, proposal: dict, scenario: str, out_path: Path) -> None:
    """Left: median archive HV with IQR band vs evaluations. Right: median HV relative to its value at the
    last checkpoint (the budget rule), with the tolerance line and the proposed B."""
    plt = _plt()
    x = np.asarray(checkpoints) / 1000.0
    B = proposal["proposed_B"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), facecolor=SURFACE, layout="constrained")
    for alg in ("random_search", "ga", "pso", "nsga2"):
        if alg not in curves:
            continue
        label, colour = STYLE[alg]
        H = curves[alg]
        q25, med, q75 = np.quantile(H, [0.25, 0.5, 0.75], axis=0)
        axes[0].fill_between(x, q25, q75, color=colour, alpha=0.18, linewidth=0, zorder=2)
        axes[0].plot(x, med, color=colour, linewidth=2, zorder=3, label=label)
        axes[0].annotate(label, (x[-1], med[-1]), xytext=(4, 0), textcoords="offset points", fontsize=7,
                         color=TEXT_PRIMARY, va="center")
        if alg != "random_search":
            axes[1].plot(x, med / med[-1], color=colour, linewidth=2, zorder=3, label=label)
    for ax in axes:
        _style_axes(ax)
        ax.axvline(B / 1000.0, color=TEXT_SECONDARY, linewidth=1, linestyle="--", zorder=1)
        ax.set_xlabel("objective evaluations [thousands]", fontsize=8, color=TEXT_SECONDARY)
    axes[0].set_ylabel("archive hypervolume (normalised, ref. (1.1, 1.1))", fontsize=8, color=TEXT_SECONDARY)
    axes[0].set_title(f"Median archive HV, IQR band (10 seeds)", fontsize=9, color=TEXT_PRIMARY, loc="left")
    axes[0].set_xlim(0, x[-1] * 1.18)
    rel_tol = proposal.get("tolerance")
    if rel_tol is not None:
        axes[1].axhline(1.0 - rel_tol, color=TEXT_SECONDARY, linewidth=0.8, zorder=1)
        axes[1].annotate(f"{1 - rel_tol:.0%} of the value at {int(checkpoints[-1]):,}", (x[-1], 1.0 - rel_tol),
                         xytext=(0, -10), textcoords="offset points", fontsize=7, color=TEXT_SECONDARY, ha="right")
    lo = min(np.median(curves[a], axis=0)[np.searchsorted(checkpoints, 5000)] / np.median(curves[a], axis=0)[-1]
             for a in curves if a != "random_search")
    axes[1].set_ylim(max(0.0, lo - 0.01), 1.005)
    axes[1].set_ylabel("median HV / median HV at the last checkpoint", fontsize=8, color=TEXT_SECONDARY)
    per = ", ".join(f"{STYLE[a][0].split(' ')[0]} {v / 1000:g}k" for a, v in proposal["per_algorithm"].items())
    axes[1].set_title(f"Budget rule, first checkpoint ≥ {1 - proposal['tolerance']:.0%}: {per}", fontsize=9,
                      color=TEXT_PRIMARY, loc="left")
    axes[1].annotate(f"proposed B = {B:,}", (B / 1000.0, axes[1].get_ylim()[0]), xytext=(4, 6),
                     textcoords="offset points", fontsize=8, color=TEXT_PRIMARY)
    axes[1].legend(fontsize=7, frameon=False, loc="lower right", bbox_to_anchor=(1.0, 0.08))
    fig.suptitle(f"Phase 5 budget study on {scenario}: tuned configurations, {int(checkpoints[-1]):,} evaluations",
                 fontsize=10, color=TEXT_PRIMARY, x=0.01, ha="left")
    _save(fig, out_path)


def _median_seed_record(cfg, files: list[str]) -> dict:
    recs = [json.loads(cfg.path(f).read_text(encoding="utf-8")) for f in files]
    order = sorted(range(len(recs)), key=lambda i: (recs[i]["hv"], recs[i]["seed"]))
    return recs[order[(len(order) - 1) // 2]]


def fronts_figure(cfg, final: dict, out_path: Path) -> None:
    """One panel per scenario: archive front (f1, f2) of the median-HV seed (lower median) per algorithm,
    random search front in grey, greedy and existing-anchored points."""
    plt = _plt()
    from matplotlib.lines import Line2D

    scenarios = list(final)
    fig, axes = plt.subplots(1, len(scenarios), figsize=(5.6 * len(scenarios) + 1.6, 4.6), facecolor=SURFACE,
                             layout="constrained", squeeze=False)
    handles = {}
    for ax, sc in zip(axes[0], scenarios):
        _style_axes(ax)
        algs = final[sc]["algorithms"]
        for alg in ("random_search", "ga", "pso", "nsga2"):
            rec = _median_seed_record(cfg, algs[alg]["files"])
            arch = sorted(rec["archive"], key=lambda a: a["f1"])
            label, colour = STYLE[alg]
            ax.plot([a["f1"] for a in arch], [a["f2"] for a in arch], color=colour, linewidth=1.4 if alg !=
                    "random_search" else 1.0, marker="o", markersize=4 if alg != "random_search" else 3,
                    markeredgecolor=SURFACE, markeredgewidth=0.6, zorder=3 if alg != "random_search" else 2)
            handles[alg] = Line2D([], [], color=colour, marker="o", markersize=4, markeredgecolor=SURFACE,
                                  linewidth=1.4, label=f"{label}: archive of the median-HV seed")
        for alg, (label, marker, size) in BASELINE_MARKERS.items():
            rec = json.loads(cfg.path(algs[alg]["files"][0]).read_text(encoding="utf-8"))
            res = rec["run_info"]["result"]
            filled = res["feasible"]
            ax.scatter([res["f1"]], [res["f2"]], s=size, marker=marker, color=TEXT_PRIMARY if filled else SURFACE,
                       edgecolors=TEXT_PRIMARY, linewidths=0.9, zorder=5)
            handles[alg] = Line2D([], [], marker=marker, linestyle="", markersize=9 if marker == "*" else 7,
                                  color=TEXT_PRIMARY, label=f"{label} ({rec['evaluations']:,} evaluations"
                                                            f"{'' if filled else ', infeasible'})")
        ax.set_title(f"{sc}: B = {final[sc]['budget']:,} evaluations per run", fontsize=9, color=TEXT_PRIMARY,
                     loc="left")
        ax.set_xlabel("f1 = Σ w·t  [min]", fontsize=8, color=TEXT_SECONDARY)
        ax.set_ylabel("f2 = Σ w·(g·t)²  [min²]", fontsize=8, color=TEXT_SECONDARY)
    order = ["ga", "pso", "nsga2", "random_search", "greedy", "existing_anchored"]
    fig.legend(handles=[handles[k] for k in order if k in handles], loc="outside right center", fontsize=7,
               frameon=False)
    fig.suptitle("Phase 5 final runs: feasible non-dominated archives (lower-left is better)", fontsize=10,
                 color=TEXT_PRIMARY, x=0.01, ha="left")
    _save(fig, out_path)
