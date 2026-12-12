"""Phase 6a map: the four sub-regions (district groups) with the existing helibases and towers.

Groups use categorical slots 1-4 of the reference palette as fills of their demand cells (recessive alpha),
with a legend and direct labels; existing facilities are dark markers with distinct shapes.
"""

from __future__ import annotations

from pathlib import Path

from wfo.viz.maps import DPI, NON_DEMAND, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY

GROUP_COLOURS = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # categorical slots 1-4 (fixed order)
CELL_ALPHA = 0.55
FACILITY = {"heli": ("existing helibase", "^", 60), "tower": ("existing lookout tower", "s", 26)}


def subregions_map(grid, cell_group: dict, districts, province, groups: dict, labels: dict, existing_xy: dict,
                   info: dict, out_path, colours: list[str] | None = None, title: str | None = None,
                   legend_loc: str = "upper right", legend_anchor: tuple | None = None) -> None:
    """``out_path``: one path or a list (formats by suffix). ``colours``: fills per group (default: categorical
    slots 1-4); ``title``: None = the Phase 6a title, "" = no title."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.patheffects as pe
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    colour = {g: (colours or GROUP_COLOURS)[i] for i, g in enumerate(groups)}
    demand = grid[grid["is_demand"].astype(bool)].copy()
    demand["group"] = demand["cell_id"].map(cell_group)
    fig, ax = plt.subplots(figsize=(10, 7.4), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    for g in groups:
        demand[demand["group"] == g].plot(ax=ax, color=colour[g], alpha=CELL_ALPHA, linewidth=0)
    districts.boundary.plot(ax=ax, color=TEXT_SECONDARY, linewidth=0.3)
    dissolved = districts.assign(group=districts["name"].map({d: g for g, ds in groups.items() for d in ds}))
    dissolved = dissolved.dissolve(by="group")
    dissolved.boundary.plot(ax=ax, color=TEXT_PRIMARY, linewidth=1.0)
    province.boundary.plot(ax=ax, color=TEXT_PRIMARY, linewidth=0.4, linestyle=":")
    handles = []
    for t in ("tower", "heli"):
        label, marker, size = FACILITY[t]
        xy = existing_xy[t]
        ax.scatter(xy[:, 0], xy[:, 1], s=size, marker=marker, color=TEXT_PRIMARY, edgecolors=SURFACE,
                   linewidths=0.8, zorder=6)
        handles.append(Line2D([], [], marker=marker, linestyle="", markersize=7 if t == "heli" else 5.5,
                              color=TEXT_PRIMARY, markeredgecolor=SURFACE, label=f"{label} ({len(xy)})"))
    halo = [pe.withStroke(linewidth=3, foreground=SURFACE)]
    for g in groups:
        p = dissolved.loc[g].geometry
        part = max(getattr(p, "geoms", [p]), key=lambda q: q.area).representative_point()
        ax.annotate(f"{g} {labels[g]}", (part.x, part.y), fontsize=9, fontweight="bold", color=TEXT_PRIMARY,
                    ha="center", va="center", path_effects=halo, zorder=5)
    group_handles = []
    for g in groups:
        r = info[g]
        group_handles.append(Patch(
            facecolor=colour[g], alpha=CELL_ALPHA, edgecolor=TEXT_PRIMARY, linewidth=0.6,
            label=f"{g} {labels[g]}: {', '.join(groups[g])}\n    share of w {r['w_share']:.2f}; existing "
                  f"{r['existing']['heli']} helibases, {r['existing']['tower']} towers"))
    ax.legend(handles=group_handles + handles + [
        Line2D([], [], color=TEXT_SECONDARY, linewidth=0.6, label="district border (OSM)"),
        Patch(facecolor=SURFACE, edgecolor=NON_DEMAND, label="not a demand cell")],
        loc=legend_loc, bbox_to_anchor=legend_anchor, fontsize=7, labelspacing=0.8, frameon=True, framealpha=0.92, edgecolor=NON_DEMAND)
    xmin, ymin, xmax, ymax = demand.total_bounds
    pad = 0.02 * max(xmax - xmin, ymax - ymin)
    ax.set_xlim(xmin - pad, xmax + pad)
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
    n_out = sum(info[g]["outside_cells_assigned"] for g in groups)
    if title is not None:
        if title:
            ax.set_title(title, fontsize=9, color=TEXT_PRIMARY, loc="left")
    else:
        ax.set_title(f"Phase 6 sub-regions: demand cells by group ({len(demand):,} cells; {n_out} cells outside every "
                     f"district polygon assigned to the nearest district)\n"
                     "Each group is an independent planning unit: facilities outside it are ignored",
                     fontsize=9, color=TEXT_PRIMARY, loc="left")
    for o in (out_path if isinstance(out_path, (list, tuple)) else [out_path]):
        o = Path(o)
        o.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(o, dpi=DPI, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
