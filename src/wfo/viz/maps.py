"""Maps for checking the risk grid.

Colours follow a validated reference palette: sequential = one blue ramp
(light -> dark), the point overlay uses the first contrasting categorical hue
(orange) with a thin surface-coloured ring, borders and text use neutral inks.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np

from wfo.units import M_PER_KM

# Reference palette (dataviz skill, references/palette.md), light mode.
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
POINT_COLOUR = "#f47230"
NON_DEMAND = "#efefef"
SURFACE = "#ffffff"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"

# Districts named in the figure (large 2021 fires) - a visual check, not a model input.
LABELLED_DISTRICTS = ("Milas", "Marmaris", "Köyceğiz")
CHECK_YEAR = 2021
DPI = 300


def _w_formula(cfg) -> str:
    wc = cfg.risk.weights
    if wc.form == "density_background":
        return f"w = {1 - wc.background_share:g}·d/Σd + {wc.background_share:g}/N"
    return f"w = {wc.fire_density:g}·d_n + {wc.slope:g}·slope_n + {wc.vegetation:g}·veg_n (min–max normalised)"


def risk_map(grid, points, province, districts, cfg, out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    import matplotlib.patheffects as pe

    demand = grid[grid["is_demand"]]
    other = grid[~grid["is_demand"]]
    n_classes = len(BLUE_RAMP)
    # Quantile classes: w is strongly right-skewed (KDE peaks), equal-count bins keep the pattern readable.
    edges = np.quantile(demand["w"], np.linspace(0, 1, n_classes + 1))
    edges = np.unique(edges)
    cmap = ListedColormap(BLUE_RAMP[: len(edges) - 1])
    norm = BoundaryNorm(edges, cmap.N)

    fig, ax = plt.subplots(figsize=(10, 7.2), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    other.plot(ax=ax, color=NON_DEMAND, linewidth=0)
    demand.plot(ax=ax, column="w", cmap=cmap, norm=norm, linewidth=0)
    districts.boundary.plot(ax=ax, color=TEXT_SECONDARY, linewidth=0.4)
    province.boundary.plot(ax=ax, color=TEXT_PRIMARY, linewidth=0.8)

    yr = points[(points["year"] == CHECK_YEAR) & (points["split"] == "train")]
    ax.scatter(yr.geometry.x, yr.geometry.y, s=3, color=POINT_COLOUR, edgecolors=SURFACE, linewidths=0.2,
               zorder=5)

    halo = [pe.withStroke(linewidth=2.5, foreground=SURFACE)]
    for _, d in districts[districts["name"].isin(LABELLED_DISTRICTS)].iterrows():
        p = d.geometry.representative_point()
        ax.annotate(d["name"], (p.x, p.y), fontsize=9, color=TEXT_PRIMARY, ha="center", path_effects=halo, zorder=6)

    xmin, ymin, xmax, ymax = grid.total_bounds
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    cb = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.01, spacing="uniform")
    cb.set_label("risk weight w (quantile classes over demand cells)", color=TEXT_PRIMARY, fontsize=8)
    cb.ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
    cb.ax.set_yticks(edges)
    cb.ax.set_yticklabels([f"{e:.1e}" for e in edges])
    cb.outline.set_visible(False)

    handles = [
        Line2D([], [], marker="o", linestyle="", markersize=4, color=POINT_COLOUR, markeredgecolor=SURFACE,
               label=f"FIRMS detections {CHECK_YEAR} (training, after filters)"),
        Patch(facecolor=NON_DEMAND, label=f"land, not demand (forest_frac < {cfg.region.grid.min_forest_frac:.2f})"),
        Line2D([], [], color=TEXT_SECONDARY, linewidth=0.6, label="district borders (OSM)"),
    ]
    ax.legend(handles=handles, loc="lower left", fontsize=7, frameon=True, framealpha=0.9, edgecolor=NON_DEMAND)
    n_dem = len(demand)
    ax.set_title(
        f"Muğla risk grid: {len(grid):,} cells of {cfg.region.grid.cell_size_m / M_PER_KM:.0f} km, "
        f"{n_dem:,} demand cells (N); {_w_formula(cfg)}\n"
        f"d = Gaussian KDE (h = {cfg.risk.density.kde_bandwidth_m / M_PER_KM:g} km) of FIRMS fire "
        f"{cfg.risk.density.unit}, {cfg.risk.firms.train_years[0]}–{cfg.risk.firms.train_years[1]}",
        fontsize=9, color=TEXT_PRIMARY, loc="left",
    )
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


# Candidate map: w as a recessive neutral ramp (so the three categorical marker
# hues stand out), candidate types in categorical slots 1-3 with distinct marker
# shapes (secondary encoding), existing facilities larger with a dark ring.
NEUTRAL_RAMP = ["#f9f9f9", "#efefef", "#e7e7e7", "#c2c2c2", "#9c9c9c"]
TYPE_STYLE = {  # type -> (label, colour, marker, size of generated, size of existing)
    "heli": ("helibase", "#257de0", "^", 22, 70),
    "engine": ("engine standby", "#f47230", "o", 9, 40),
    "tower": ("lookout tower", "#00b894", "s", 14, 45),
}


def candidates_map(grid, heli, engine, tower, province, districts, cfg, out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    demand = grid[grid["is_demand"]]
    other = grid[~grid["is_demand"]]
    edges = np.unique(np.quantile(demand["w"], np.linspace(0, 1, len(NEUTRAL_RAMP) + 1)))
    cmap = ListedColormap(NEUTRAL_RAMP[: len(edges) - 1])
    norm = BoundaryNorm(edges, cmap.N)

    fig, ax = plt.subplots(figsize=(10, 7.4), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    other.plot(ax=ax, color=SURFACE, linewidth=0)
    demand.plot(ax=ax, column="w", cmap=cmap, norm=norm, linewidth=0)
    districts.boundary.plot(ax=ax, color=TEXT_SECONDARY, linewidth=0.3)
    province.boundary.plot(ax=ax, color=TEXT_PRIMARY, linewidth=0.8)

    handles = []
    for kind, tab in (("engine", engine), ("tower", tower), ("heli", heli)):  # helibases drawn on top
        label, colour, marker, s_gen, s_ex = TYPE_STYLE[kind]
        gen, ex = tab[~tab["existing"]], tab[tab["existing"]]
        ax.scatter(gen["x"], gen["y"], s=s_gen, marker=marker, color=colour, edgecolors=SURFACE, linewidths=0.5,
                   zorder=5)
        ax.scatter(ex["x"], ex["y"], s=s_ex, marker=marker, color=colour, edgecolors=TEXT_PRIMARY, linewidths=1.2,
                   zorder=6)
        handles.append(Line2D([], [], marker=marker, linestyle="", markersize=7, color=colour,
                              markeredgecolor=SURFACE, label=f"{label}: {len(gen)} generated"))
        if len(ex):
            handles.append(Line2D([], [], marker=marker, linestyle="", markersize=9, color=colour,
                                  markeredgecolor=TEXT_PRIMARY, markeredgewidth=1.2,
                                  label=f"{label}: {len(ex)} existing (OSM/OurAirports)"))
    handles.append(Patch(facecolor=SURFACE, edgecolor=NON_DEMAND, label="land, not demand"))
    ax.legend(handles=handles, loc="lower left", fontsize=7, frameon=True, framealpha=0.92, edgecolor=NON_DEMAND)

    xmin, ymin, xmax, ymax = grid.total_bounds
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("")
    ax.set_ylabel("")
    for s in ax.spines.values():
        s.set_visible(False)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    cb = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.01, spacing="uniform")
    cb.set_label("risk weight w (quantile classes over demand cells)", color=TEXT_PRIMARY, fontsize=8)
    cb.ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
    cb.ax.set_yticks(edges)
    cb.ax.set_yticklabels([f"{e:.1e}" for e in edges])
    cb.outline.set_visible(False)
    R = cfg.resources
    ax.set_title(
        f"Muğla Phase 3 candidates over {len(demand):,} demand cells ({_w_formula(cfg)})\n"
        f"helibases: Maraş et al. rules, one per {R.candidates.helibase.block_m / M_PER_KM:g} km block; "
        f"engines: road nodes, one per {R.candidates.engine.spacing_m / M_PER_KM:g} km block; "
        + (f"towers: {R.candidates.tower.top_n} DEM peaks by greedy marginal visible w"
           if R.candidates.tower.selection == "greedy_marginal"
           else f"towers: top {R.candidates.tower.top_n} DEM peaks by visible w"),
        fontsize=9, color=TEXT_PRIMARY, loc="left",
    )
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


AXIS_CUT_QUANTILE = 0.995  # x-axis limit of the time ECDF (the far tail is a few cells)


def time_ecdf(series: dict, thresholds, out_path: Path, title: str) -> None:
    """Cumulative share of demand cells by time from the nearest candidate, one
    line per resource type (categorical slots in fixed order), thresholds as
    reference lines. ``series`` maps label -> times (one per demand cell)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colours = ["#257de0", "#f47230"]
    # direct labels: first series left of its line (it is the steeper one), second to the right
    label_pos = [(0.6, -8, "right"), (0.4, 8, "left")]
    fig, ax = plt.subplots(figsize=(7, 4.2), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    all_t = np.concatenate([np.asarray(t, dtype=float) for t in series.values()])
    tmax = float(np.max(all_t))
    xcut = float(np.quantile(all_t, AXIS_CUT_QUANTILE))
    for (label, t), colour, (ly, dx, ha) in zip(series.items(), colours, label_pos):
        x = np.sort(np.asarray(t, dtype=float))
        y = np.arange(1, x.size + 1) / x.size
        ax.step(x, y, where="post", color=colour, linewidth=2, label=label)
        xl = x[min(int(ly * x.size), x.size - 1)]
        ax.annotate(label.split(" (")[0], (xl, ly), xytext=(dx, -3), textcoords="offset points", fontsize=8,
                    color=TEXT_PRIMARY, ha=ha)
    for t in thresholds:
        ax.axvline(t, color="#c2c2c2", linewidth=1, zorder=0)
        ax.annotate(f"{t:g} min", (t, 0.02), xytext=(3, 0), textcoords="offset points", fontsize=7,
                    color=TEXT_SECONDARY)
    ax.set_xlim(0, xcut)
    ax.set_ylim(0, 1.0)
    ax.set_xlabel(f"minutes from the nearest candidate (setup + travel); axis cut at the "
                  f"{AXIS_CUT_QUANTILE:.1%} quantile, max {tmax:.0f} min", fontsize=8, color=TEXT_SECONDARY)
    ax.set_ylabel("share of demand cells", fontsize=8, color=TEXT_SECONDARY)
    ax.tick_params(labelsize=7, colors=TEXT_SECONDARY)
    ax.grid(axis="y", color="#e7e7e7", linewidth=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#c2c2c2")
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    ax.set_title(title, fontsize=9, color=TEXT_PRIMARY, loc="left")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


TOWER_TINT = "#a6e8d8"  # light step of the tower hue: cells visible from the generated towers


def tower_selection_map(grid, panels: list[dict], existing_xy: np.ndarray, province, districts, out_path: Path,
                        title: str) -> None:
    """Side-by-side maps of generated tower sets. Each panel dict has ``label``, ``xy`` (generated
    towers), ``visible_ids`` (cell_ids of demand cells visible from them) and ``note`` (one line of
    numbers). Existing towers are drawn on every panel with a dark ring."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    demand = grid[grid["is_demand"]]
    label, colour, marker, s_gen, s_ex = TYPE_STYLE["tower"]
    xmin, ymin, xmax, ymax = grid.total_bounds
    panel_w = 7.2
    fig, axes = plt.subplots(1, len(panels), figsize=(panel_w * len(panels), panel_w * (ymax - ymin) / (xmax - xmin) + 1.2),
                             facecolor=SURFACE, layout="constrained")
    axes = np.atleast_1d(axes)
    for ax, p in zip(axes, panels):
        ax.set_facecolor(SURFACE)
        vis = demand["cell_id"].isin(p["visible_ids"])
        demand[~vis].plot(ax=ax, color=NEUTRAL_RAMP[2], linewidth=0)
        demand[vis].plot(ax=ax, color=TOWER_TINT, linewidth=0)
        districts.boundary.plot(ax=ax, color=TEXT_SECONDARY, linewidth=0.3)
        province.boundary.plot(ax=ax, color=TEXT_PRIMARY, linewidth=0.8)
        xy = np.asarray(p["xy"]).reshape(-1, 2)
        ax.scatter(xy[:, 0], xy[:, 1], s=s_gen, marker=marker, color=colour, edgecolors=SURFACE, linewidths=0.5,
                   zorder=5)
        ax.scatter(existing_xy[:, 0], existing_xy[:, 1], s=s_ex, marker=marker, color=SURFACE,
                   edgecolors=TEXT_PRIMARY, linewidths=1.2, zorder=6)
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_xlabel("")
        ax.set_ylabel("")
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_title(f"{p['label']}\n{p['note']}", fontsize=9, color=TEXT_PRIMARY, loc="left")
    handles = [
        Line2D([], [], marker=marker, linestyle="", markersize=7, color=colour, markeredgecolor=SURFACE,
               label=f"generated {label} candidate"),
        Line2D([], [], marker=marker, linestyle="", markersize=8, color=SURFACE, markeredgecolor=TEXT_PRIMARY,
               markeredgewidth=1.2, label=f"existing {label} (OSM)"),
        Patch(facecolor=TOWER_TINT, label="demand cell visible from ≥ 1 generated tower"),
        Patch(facecolor=NEUTRAL_RAMP[2], label="demand cell not visible from generated towers"),
    ]
    axes[0].legend(handles=handles, loc="lower left", fontsize=7, frameon=True, framealpha=0.92,
                   edgecolor=NON_DEMAND)
    fig.suptitle(title, fontsize=10, color=TEXT_PRIMARY, x=0.01, ha="left")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI, facecolor=SURFACE)
    plt.close(fig)
