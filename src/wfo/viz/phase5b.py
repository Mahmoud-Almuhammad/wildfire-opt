"""Phase 5b figure: convergence on the real reference scenario with greedy as reference (same palette as
wfo.viz.phase5: GA slot 1, PSO slot 2, NSGA-II slot 3; greedy as a dark neutral dashed line)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from wfo.viz.maps import SURFACE as SURFACE_COLOUR, TEXT_PRIMARY, TEXT_SECONDARY
from wfo.viz.phase5 import STYLE, _plt, _save, _style_axes

PANELS = (("hv", "archive hypervolume (normalised, ref. (1.1, 1.1))", "hv"),
          ("f1_min", "best f1 in the archive  [min]", "f1"),
          ("f2_min", "best f2 in the archive  [min²]", "f2"))


def budget_real_figure(curves: dict, checkpoints: np.ndarray, greedy: dict, bc, out_path: Path) -> None:
    """curves[alg][key] = (n_seeds, n_checkpoints) for key in hv, f1_min, f2_min."""
    plt = _plt()
    x = np.asarray(checkpoints) / 1000.0
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), facecolor=SURFACE_COLOUR, layout="constrained")
    n_seeds = len(bc.seeds)
    for ax, (key, ylabel, gkey) in zip(axes, PANELS):
        _style_axes(ax)
        for alg in bc.algorithms:
            label, colour = STYLE[alg]
            H = curves[alg][key]
            q25, med, q75 = np.nanquantile(H, [0.25, 0.5, 0.75], axis=0)
            ax.fill_between(x, q25, q75, color=colour, alpha=0.18, linewidth=0, zorder=2)
            ax.plot(x, med, color=colour, linewidth=2, zorder=3, label=label)
        ax.axhline(greedy[gkey], color=TEXT_PRIMARY, linewidth=1.2, linestyle="--", zorder=4,
                   label=f"greedy ({greedy['evaluations']:,} evaluations)")
        for b in bc.report_at:
            ax.axvline(b / 1000.0, color="#c2c2c2", linewidth=0.8, zorder=1)
        ax.set_xlabel("objective evaluations [thousands]", fontsize=8, color=TEXT_SECONDARY)
        ax.set_ylabel(ylabel, fontsize=8, color=TEXT_SECONDARY)
        i0 = int(np.searchsorted(checkpoints, bc.report_at[0]))  # y-range: every band value from the first report point
        lo = np.nanmin([np.nanmin(np.nanquantile(curves[a][key], 0.25, axis=0)[i0:]) for a in bc.algorithms]
                       + [greedy[gkey]])
        hi = np.nanmax([np.nanmax(np.nanquantile(curves[a][key], 0.75, axis=0)[i0:]) for a in bc.algorithms]
                       + [greedy[gkey]])
        pad = 0.08 * (hi - lo) if hi > lo else 1.0
        ax.set_ylim(lo - pad, hi + pad)
    axes[0].set_title(f"Median archive HV, IQR band ({n_seeds} seeds)", fontsize=9, color=TEXT_PRIMARY, loc="left")
    axes[1].set_title("Best f1 found (lower is better)", fontsize=9, color=TEXT_PRIMARY, loc="left")
    axes[2].set_title("Best f2 found (lower is better)", fontsize=9, color=TEXT_PRIMARY, loc="left")
    axes[1].legend(fontsize=7, frameon=False, loc="upper right")
    fig.suptitle(f"Phase 5b budget check on {bc.scenario}: tuned configurations, {bc.max_evaluations:,} evaluations "
                 f"(y-axes from {bc.report_at[0]:,}; grey lines at {', '.join(f'{b // 1000}k' for b in bc.report_at)})",
                 fontsize=10, color=TEXT_PRIMARY, x=0.01, ha="left")
    _save(fig, out_path)



