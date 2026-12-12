"""Phase 6d summary figure: validation gain over the existing layout per scenario (rows) and base instance
(columns), for NSGA-II (median-run min-f1 solution) and greedy, plus a ranking-stability panel: Kendall's tau-b of
each scenario's median-HV ranking of GA, PSO, NSGA-II and random search against the main ranking (in the title, and
as a marker when it is below 1), and the margin of the first-ranked algorithm's median HV over the second's.

Colours: the gain heatmaps are diverging (blue = faster than the existing layout, red = slower, neutral grey at 0;
symmetric limits); every cell also prints its value, so the reading never rests on colour alone. The stability panel uses
one marker per instance (shape and the categorical slots of the reference palette in fixed order); a marker is
filled when NSGA-II ranks first and the main ranking is kept (tau = 1), hollow otherwise.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from wfo.viz.maps import DPI, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY
from wfo.viz.phase6c import GRID_COLOUR, _plt, _save

DIVERGING = ["#ec4647", "#efefef", "#257de0"]  # low (slower than existing) red, 0 grey, high blue
INSTANCE_STYLE = [("#257de0", "o"), ("#f47230", "s"), ("#00b894", "^"), ("#6a4ce2", "D")]


def _label(r: dict) -> str:
    if r["scenario"] == "main":
        return "main setting"
    v = r["value"]
    return f"{r['scenario']}  ({r['parameter']} = {'none' if v is None or v == '' else v})"


def sensitivity_figure(cfg, rows: list[dict], out, label_fn=None) -> None:
    """``out``: one path or a list (formats by suffix); ``label_fn(row)``: row labels (default: scenario names)."""
    from matplotlib.colors import LinearSegmentedColormap

    plt = _plt()
    insts = list(cfg.phase6.phase6d.instances)
    scen = list(dict.fromkeys(r["scenario"] for r in rows))
    by = {(r["scenario"], r["instance"]): r for r in rows}
    labels = [(label_fn or _label)(by[(s, insts[0])]) for s in scen]
    G = {k: np.array([[by[(s, i)][f"{k}_gain_mean_t_pct"] for i in insts] for s in scen], float)
         for k in ("nsga2", "greedy")}
    lim = max(np.nanmax(np.abs(g)) for g in G.values())
    lim = float(np.ceil(lim / 5) * 5) or 5.0
    cmap = LinearSegmentedColormap.from_list("gain", DIVERGING)

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 0.36 * len(scen) + 1.9), facecolor=SURFACE,
                             gridspec_kw={"width_ratios": [1, 1, 1.05], "wspace": 0.08})
    for ax, (k, title) in zip(axes[:2], (("nsga2", "NSGA-II, median-run min-f1"), ("greedy", "greedy"))):
        im = ax.imshow(G[k], cmap=cmap, vmin=-lim, vmax=lim, aspect="auto")
        for (a, b), v in np.ndenumerate(G[k]):
            ax.text(b, a, f"{v:+.1f}", ha="center", va="center", fontsize=6.5, color=TEXT_PRIMARY)
        ax.set_xticks(range(len(insts)), insts, fontsize=7, color=TEXT_SECONDARY)
        ax.set_yticks(range(len(scen)), labels if ax is axes[0] else [], fontsize=7, color=TEXT_SECONDARY)
        ax.set_title(f"{title}: validation gain (%)", fontsize=8, color=TEXT_PRIMARY, loc="left")
        ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.axhline(0.5, color=SURFACE, linewidth=2)  # separates the main row
    cb = fig.colorbar(im, ax=axes[:2], orientation="horizontal", fraction=0.035, pad=0.06, aspect=50)
    cb.set_label("gain = (existing - method) / existing, validation mean t, %; > 0: faster than the existing layout",
                 fontsize=7, color=TEXT_SECONDARY)
    cb.ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
    cb.outline.set_visible(False)

    ax = axes[2]
    ax.set_facecolor(SURFACE)
    algs = ("ga", "pso", "nsga2", "random_search")
    off = np.linspace(-0.24, 0.24, len(insts))
    n_pairs = n_kept = n_first = 0
    for j, (inst, (col, mk)) in enumerate(zip(insts, INSTANCE_STYLE)):
        y = np.arange(len(scen)) + off[j]
        margin, keep = [], []
        for s_ in scen:
            r = by[(s_, inst)]
            hv = sorted((float(r[f"hv_{a}"]) for a in algs), reverse=True)
            margin.append(hv[0] - hv[1])
            ok = bool(r["nsga2_first"]) and float(r["kendall_tau_vs_main"]) == 1.0
            keep.append(ok)
            if s_ != "main":
                n_pairs += 1
                n_kept += float(r["kendall_tau_vs_main"]) == 1.0
                n_first += bool(r["nsga2_first"])
        margin, keep = np.array(margin), np.array(keep)
        ax.scatter(margin[keep], y[keep], s=34, marker=mk, color=col, edgecolor=SURFACE, linewidth=0.8, zorder=3,
                   label=inst)
        ax.scatter(margin[~keep], y[~keep], s=34, marker=mk, facecolor=SURFACE, edgecolor=col, linewidth=1.2,
                   zorder=3)
    ax.set_ylim(len(scen) - 0.5, -0.5)
    ax.set_xlim(left=0)
    ax.set_yticks(range(len(scen)), [])
    ax.grid(axis="x", color=GRID_COLOUR, linewidth=0.6, zorder=0)
    ax.tick_params(labelsize=7, colors=TEXT_SECONDARY, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID_COLOUR)
    ax.set_xlabel("median HV of the first-ranked algorithm minus the second's", fontsize=7, color=TEXT_SECONDARY)
    ax.set_title(f"ranking stability: main ranking kept (tau-b = 1) in {n_kept} of {n_pairs},\n"
                 f"NSGA-II first in {n_first} of {n_pairs} scenario-instance pairs", fontsize=8, color=TEXT_PRIMARY,
                 loc="left")
    ax.legend(fontsize=7, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0), labelcolor=TEXT_SECONDARY)
    fig.subplots_adjust(left=0.2, right=0.93, top=0.92, bottom=0.2)
    _save(fig, out)
