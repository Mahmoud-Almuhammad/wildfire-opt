"""Phase 6c figures: validation response times per instance and arm, existing layout vs the NSGA-II median-run
solution on maps, and the uniform-w control vs the risk-weighted NSGA-II.

Colours: categorical slots of the reference palette in fixed order (GA blue, PSO orange, NSGA-II aqua as in the
Phase 5 figures; greedy-seeded NSGA-II slot 5 magenta, uniform-w NSGA-II slot 7 violet), random search neutral
grey. Every box also carries its name on the axis, so identity never rests on colour alone. Facility types use the
map colours of the earlier phases (helibase blue triangle, engine orange circle, tower aqua square).
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from wfo.viz.maps import BLUE_RAMP, DPI, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, TYPE_STYLE

GRID_COLOUR = "#e7e7e7"
ARMS = [  # (arm, algorithm, label, colour)
    ("main", "ga", "GA", "#257de0"),
    ("main", "pso", "PSO", "#f47230"),
    ("main", "nsga2", "NSGA-II", "#00b894"),
    ("random", "random_search", "random", "#9c9c9c"),
    ("nsga2_greedy_seeded", "nsga2", "NSGA-II\nseeded", "#ee7fac"),
    ("nsga2_uniform_w", "nsga2", "NSGA-II\nuniform w", "#6a4ce2"),
]
REFERENCE = [("greedy", "greedy", "*", 120), ("existing", "existing_anchored", "P", 70)]
EVENT_COLOUR = "#191919"


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
    ax.grid(axis="y", color=GRID_COLOUR, linewidth=0.6, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID_COLOUR)


def _save(fig, out) -> None:
    """Save to one path or a list of paths (the suffix picks the format, e.g. .png and .pdf)."""
    for o in (out if isinstance(out, (list, tuple)) else [out]):
        o = Path(o)
        o.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(o, dpi=DPI, facecolor=SURFACE)
    _plt().close(fig)


def _box(ax, data, pos, colour, width=0.62):
    bp = ax.boxplot(data, positions=[pos], widths=width, patch_artist=True, showfliers=True,
                    medianprops={"color": TEXT_PRIMARY, "linewidth": 1.2},
                    whiskerprops={"color": colour, "linewidth": 1}, capprops={"color": colour, "linewidth": 1},
                    flierprops={"marker": "o", "markersize": 2.5, "markerfacecolor": colour,
                                "markeredgecolor": SURFACE, "markeredgewidth": 0.4})
    for b in bp["boxes"]:
        b.set(facecolor=colour, alpha=0.35, edgecolor=colour, linewidth=1)


def _values(rows, scenario, arm, alg, metric="mean_t", selection="min_f1"):
    return [r[metric] for r in rows if r["scenario"] == scenario and r["arm"] == arm and r["algorithm"] == alg
            and r["selection"] == selection]


def validation_boxes(cfg, rows: list[dict], out: Path) -> None:
    """4 x 3 panels (sub-region x level): validation mean t of each run's min-f1 solution per arm; greedy and the
    existing layout as markers."""
    plt = _plt()
    subs = [s.name for s in cfg.region.sub_regions]
    levels = list(cfg.phase6.construction.resource_levels)
    fig, axes = plt.subplots(len(subs), len(levels), figsize=(12.5, 13), facecolor=SURFACE, sharey="row",
                             layout="constrained")
    labels = [a[2] for a in ARMS] + ["greedy", "existing"]
    for i, sub in enumerate(subs):
        for j, lv in enumerate(levels):
            ax, inst = axes[i, j], f"{sub}_{lv}"
            _style(ax)
            for k, (arm, alg, _, colour) in enumerate(ARMS):
                sc = inst + "_uw" if arm == "nsga2_uniform_w" else inst
                v = _values(rows, sc, arm, alg)
                if v:
                    _box(ax, v, k, colour)
            for k, (arm, alg, marker, size) in enumerate(REFERENCE, start=len(ARMS)):
                v = _values(rows, inst, arm, alg)
                if v:
                    ax.scatter([k], v[:1], marker=marker, s=size, color=TEXT_PRIMARY, edgecolors=SURFACE,
                               linewidths=0.6, zorder=4)
                else:
                    ax.annotate("n/a", (k, 0.5), xycoords=("data", "axes fraction"), ha="center", fontsize=7,
                                color=TEXT_SECONDARY)
            n = next((r["n_events"] for r in rows if r["scenario"] == inst), 0)
            ax.set_title(f"{inst}   ({n} validation events)", fontsize=8.5, color=TEXT_PRIMARY, loc="left")
            ax.set_xlim(-0.6, len(labels) - 0.4)
            ax.set_xticks(range(len(labels)))
            ax.set_xticklabels(labels if i == len(subs) - 1 else [], fontsize=7, rotation=90)
            if j == 0:
                ax.set_ylabel("validation mean t [min]", fontsize=8, color=TEXT_SECONDARY)
    fig.suptitle("Out-of-sample response time at the 2022–2025 FIRMS events (unweighted mean over events), "
                 "min-f1 solution of each run; boxes over 20 seeds", fontsize=10, color=TEXT_PRIMARY, x=0.01, ha="left")
    _save(fig, out)


def uniform_w_figure(cfg, rows: list[dict], table: list[dict], out: Path) -> None:
    """Per sub-region panel: validation mean t of the risk-w (main arm) and uniform-w NSGA-II min-f1 solutions per
    level, with the Holm-adjusted Mann-Whitney p-value above each pair."""
    from matplotlib.patches import Patch

    plt = _plt()
    subs = [s.name for s in cfg.region.sub_regions]
    levels = list(cfg.phase6.construction.resource_levels)
    risk_c, uni_c = ARMS[2][3], ARMS[5][3]
    p_by = {r["instance"]: r for r in table}
    fig, axes = plt.subplots(1, len(subs), figsize=(13, 4.4), facecolor=SURFACE, layout="constrained")
    for ax, sub in zip(axes, subs):
        _style(ax)
        tops = []
        for j, lv in enumerate(levels):
            inst = f"{sub}_{lv}"
            x = _values(rows, inst, "main", "nsga2")
            y = _values(rows, inst + "_uw", "nsga2_uniform_w", "nsga2")
            _box(ax, x, j - 0.2, risk_c, width=0.34)
            _box(ax, y, j + 0.2, uni_c, width=0.34)
            tops.append(max(x + y))
        lo, hi = ax.get_ylim()
        for j, lv in enumerate(levels):
            r = p_by[f"{sub}_{lv}"]
            txt = "p (Holm) n/a" if r["p_holm"] is None else f"p (Holm) {r['p_holm']:.3g}"
            ax.annotate(txt, (j, tops[j]), xytext=(0, 6), textcoords="offset points", ha="center", fontsize=7,
                        color=TEXT_PRIMARY)
        ax.set_ylim(lo, hi + 0.12 * (hi - lo))
        ax.set_xticks(range(len(levels)))
        ax.set_xticklabels(levels, fontsize=8)
        ax.set_title(f"{sub}   ({p_by[f'{sub}_{levels[0]}']['n_events']} validation events)", fontsize=9,
                     color=TEXT_PRIMARY, loc="left")
    axes[0].set_ylabel("validation mean t [min]", fontsize=8, color=TEXT_SECONDARY)
    handles = [Patch(facecolor=risk_c, alpha=0.35, edgecolor=risk_c, label="NSGA-II, risk-weighted w (main arm)"),
               Patch(facecolor=uni_c, alpha=0.35, edgecolor=uni_c, label="NSGA-II, uniform w (control)")]
    fig.legend(handles=handles, loc="outside lower center", ncols=2, fontsize=8, frameon=False)
    fig.suptitle("Do the fire-history weights generalise? Validation mean t of the min-f1 solutions, 20 seeds per "
                 "arm; Mann–Whitney U, Holm across the 12 instances", fontsize=10, color=TEXT_PRIMARY, x=0.01,
                 ha="left")
    _save(fig, out)


@lru_cache(maxsize=1)
def _demand_grid(grid_path: str):
    import geopandas as gpd

    from wfo.grid.build import GRID_LAYER

    g = gpd.read_file(grid_path, layer=GRID_LAYER, columns=["cell_id", "is_demand"])
    return g[g["is_demand"].astype(bool)][["cell_id", "geometry"]].set_index("cell_id")


def layout_map(cfg, instance: str, seed: int, ev: dict, mapping: dict, out: Path) -> None:
    """Two panels: the existing layout and the NSGA-II median-run (min-f1) solution on one base instance, over the
    demand cells shaded by w, with the validation events used."""
    from matplotlib.colors import ListedColormap
    from matplotlib.lines import Line2D

    from wfo.experiments.phase5 import _context

    plt = _plt()
    _, inst = _context(str(cfg.config_dir), instance)
    runs = cfg.path(cfg.paths.outputs.phase6_runs)
    ex = json.loads((runs / "existing" / instance / "existing_anchored.json").read_text(encoding="utf-8"))
    ns = json.loads((runs / "main" / instance / f"nsga2__seed{seed}.json").read_text(encoding="utf-8"))
    ns_point = min(ns["archive"], key=lambda r: (r["f1"], r["f2"]))
    sols = [(f"{instance}: existing layout (existing helibases and towers, greedy engines)", ex["archive"][0]),
            (f"NSGA-II median run (seed {seed}), min-f1 solution", ns_point)]
    cells = _demand_grid(str(cfg.path(cfg.paths.outputs.grid))).loc[inst.cell_id].copy()
    cells["w"] = inst.w
    sub = next(s for s in cfg.region.sub_regions if instance.startswith(s.name + "_"))
    districts = ev["districts"][ev["districts"]["name"].isin(sub.districts)]
    e = ev["events"]
    k = mapping["event_index"]
    cmap = ListedColormap(BLUE_RAMP[:5])
    T = cfg.scenarios.model.coverage_threshold_min
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.4), facecolor=SURFACE, layout="constrained")
    for ax, (title, point) in zip(axes, sols):
        ax.set_facecolor(SURFACE)
        cells.plot(ax=ax, column="w", cmap=cmap, scheme="quantiles", k=5, linewidth=0, alpha=0.75)
        districts.boundary.plot(ax=ax, color=TEXT_SECONDARY, linewidth=0.5)
        ax.scatter(e["x"][k], e["y"][k], marker="x", s=14, color=EVENT_COLOUR, linewidths=0.8, zorder=5)
        for t in ("engine", "tower", "heli"):
            label, colour, marker, _, size = TYPE_STYLE[t]
            xy = getattr(inst, f"{t}_xy")[point["selection"][t]]
            ax.scatter(xy[:, 0], xy[:, 1], s=size, marker=marker, color=colour, edgecolors=TEXT_PRIMARY,
                       linewidths=0.9, zorder=6)
        val = _val(cfg, instance, inst, point, mapping, T)
        ax.set_title(f"{title}\nf1 {point['f1']:.2f} min, f2 {point['f2']:.0f} min² (training w); validation mean t "
                     f"{val[0]:.2f} min, {100 * val[1]:.0f} % of events within {T:g} min", fontsize=8.5,
                     color=TEXT_PRIMARY, loc="left")
        ax.set_axis_off()
    handles = [Line2D([], [], marker=TYPE_STYLE[t][2], linestyle="", color=TYPE_STYLE[t][1], markeredgecolor=TEXT_PRIMARY,
                      markersize=7, label=f"{TYPE_STYLE[t][0]} ({len(sols[0][1]['selection'][t])})")
               for t in ("heli", "engine", "tower")]
    handles.append(Line2D([], [], marker="x", linestyle="", color=EVENT_COLOUR, markersize=6,
                          label=f"2022–2025 FIRMS event used for validation ({mapping['n_used']})"))
    handles.append(Line2D([], [], marker="s", linestyle="", color=BLUE_RAMP[3], alpha=0.75, markersize=7,
                          label="demand cell, darker = higher w (quintiles)"))
    fig.legend(handles=handles, loc="outside lower center", ncols=5, fontsize=8, frameon=False)
    _save(fig, out)


def _val(cfg, scenario: str, inst, point, mapping, T) -> tuple[float, float]:
    """Validation mean t and share within T of one solution (as in wfo.experiments.phase6c)."""
    from wfo.model.problem import EvaluationCounter, Problem, problem_params

    p = Problem(inst, problem_params(cfg, scenario), counter=EvaluationCounter())
    s = point["selection"]
    t, _ = p.cell_response(s["heli"], s["engine"], s["tower"])
    te = t[mapping["rows"]]
    return float(te.mean()), float((te <= T).mean())
