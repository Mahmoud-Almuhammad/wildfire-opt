"""Seeded synthetic instances for developing the model and algorithms.

    python -m wfo.data.synthetic --config configs/synthetic.yaml --out data/processed/synthetic_small.npz
    python -m wfo.data.synthetic --config configs/synthetic.yaml --instance tiny
    python -m wfo.data.synthetic --config configs/synthetic.yaml --instance all

Construction (all parameters in configs/synthetic.yaml):

* cells: centres of an n_rows x n_cols square grid, local metres, origin (0, 0)
* candidates: uniform random points in the grid extent, per type
* w: background + sum of Gaussian hotspots, normalised to sum 1
* T_h = heli_setup + Euclidean distance / heli_speed
* T_a = engine_setup + distance * detour_factor / engine_speed
* V[k, i] = (distance <= tower_radius) and not randomly occluded
* cell_slope_deg, cell_veg_score: Gaussian-bump fields mapped onto the configured
  ranges (drawn last, so adding them left the other arrays unchanged)
* travel / visibility: per-instance blocks override the global ones; with
  ``n_existing`` the first n candidates of each type are flagged existing
"""

from __future__ import annotations

import argparse
import dataclasses
import sys
from pathlib import Path

import numpy as np

from wfo.config import SYNTHETIC_FILE, SyntheticConfig, default_config_dir, load_synthetic
from wfo.model.instance import Instance, load_instance, make_meta, save_instance
from wfo.units import travel_minutes

ALL = "all"


def _distances(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Euclidean distances, shape (len(a), len(b)); works when b is empty."""
    return np.linalg.norm(a[:, None, :] - b[None, :, :], axis=-1)


def _uniform_points(rng: np.random.Generator, k: int, width: float, height: float) -> np.ndarray:
    return rng.uniform(low=(0.0, 0.0), high=(width, height), size=(k, 2))


def _bump_field(rng: np.random.Generator, cell_xy: np.ndarray, n_bumps: int, sigma_frac, extent: float,
                width: float, height: float, value_range) -> np.ndarray:
    """Sum of Gaussian bumps (uniform centres, sigma = U(sigma_frac) * extent, amplitude U(0, 1)),
    min-max mapped onto value_range (a constant field maps to the range midpoint)."""
    centres = _uniform_points(rng, n_bumps, width, height)
    sigma = rng.uniform(*sigma_frac, size=n_bumps) * extent
    amp = rng.uniform(0.0, 1.0, size=n_bumps)
    f = (amp * np.exp(-(_distances(cell_xy, centres) ** 2) / (2 * sigma**2))).sum(axis=1)
    lo, hi = value_range
    span = f.max() - f.min()
    if span == 0:
        return np.full(len(f), (lo + hi) / 2)
    return lo + (f - f.min()) / span * (hi - lo)


def generate_instance(cfg: SyntheticConfig, name: str, source: str | None = None) -> Instance:
    """Generate instance ``name`` from ``cfg``. Same config + seed -> identical arrays."""
    if name not in cfg.instances:
        raise KeyError(f"unknown synthetic instance '{name}'; available: {sorted(cfg.instances)}")
    spec = cfg.instances[name]
    travel = spec.travel if spec.travel is not None else cfg.travel
    vis = spec.visibility if spec.visibility is not None else cfg.visibility
    hot = spec.hotspots
    rng = np.random.default_rng(spec.seed)

    cs = spec.cell_size_m
    width, height = spec.n_cols * cs, spec.n_rows * cs
    xs = np.linspace(cs / 2, width - cs / 2, spec.n_cols)
    ys = np.linspace(cs / 2, height - cs / 2, spec.n_rows)
    gx, gy = np.meshgrid(xs, ys)  # row-major: cell index = row * n_cols + col
    cell_xy = np.column_stack([gx.ravel(), gy.ravel()])

    # Risk: Gaussian hotspots on a constant background (draw order is fixed for reproducibility).
    centres = _uniform_points(rng, hot.count, width, height)
    sigma = rng.uniform(*hot.sigma_m, size=hot.count)
    amplitude = rng.uniform(*hot.amplitude, size=hot.count)
    d_hot = _distances(cell_xy, centres)
    w_raw = hot.background + (amplitude * np.exp(-(d_hot**2) / (2 * sigma**2))).sum(axis=1)
    w = w_raw / w_raw.sum()

    heli_xy = _uniform_points(rng, spec.n_heli, width, height)
    engine_xy = _uniform_points(rng, spec.n_engine, width, height)
    tower_xy = _uniform_points(rng, spec.n_tower, width, height)

    T_h = travel.heli_setup_min + travel_minutes(_distances(cell_xy, heli_xy), travel.heli_speed_kmh)
    T_a = travel.engine_setup_min + travel_minutes(
        _distances(cell_xy, engine_xy) * travel.engine_detour_factor, travel.engine_speed_kmh
    )

    in_range = _distances(tower_xy, cell_xy) <= vis.tower_radius_m
    not_occluded = rng.random(size=in_range.shape) >= vis.occlusion_prob
    V = in_range & not_occluded

    ca = cfg.cell_attributes
    extent = max(width, height)
    slope = _bump_field(rng, cell_xy, ca.n_bumps, ca.bump_sigma_frac, extent, width, height, ca.slope_deg_range)
    veg = _bump_field(rng, cell_xy, ca.n_bumps, ca.bump_sigma_frac, extent, width, height, ca.veg_score_range)
    ex = spec.n_existing
    flags = {t: np.arange(n) < (getattr(ex, t) if ex is not None else 0)
             for t, n in (("heli", spec.n_heli), ("engine", spec.n_engine), ("tower", spec.n_tower))}

    meta = make_meta(
        name=name,
        crs=cfg.crs,
        source=source or f"synthetic#{name}",
        seed=spec.seed,
        generator=__name__,
        params={
            "instance": dataclasses.asdict(spec),
            "travel": dataclasses.asdict(travel),
            "visibility": dataclasses.asdict(vis),
            "cell_attributes": dataclasses.asdict(ca),
        },
    )
    return Instance(
        w=w,
        cell_xy=cell_xy,
        T_h=T_h,
        T_a=T_a,
        V=V,
        heli_xy=heli_xy,
        engine_xy=engine_xy,
        tower_xy=tower_xy,
        cell_id=np.arange(spec.n_rows * spec.n_cols),
        heli_id=np.arange(spec.n_heli),
        engine_id=np.arange(spec.n_engine),
        tower_id=np.arange(spec.n_tower),
        meta=meta,
        heli_existing=flags["heli"],
        engine_existing=flags["engine"],
        tower_existing=flags["tower"],
        cell_slope_deg=slope,
        cell_veg_score=veg,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m wfo.data.synthetic", description="Generate synthetic problem instances."
    )
    parser.add_argument(
        "--config", type=Path, default=default_config_dir() / SYNTHETIC_FILE, help="synthetic.yaml"
    )
    parser.add_argument(
        "--instance",
        default=None,
        help=f"instance name from the config, or '{ALL}' (default: the config's default_instance)",
    )
    parser.add_argument("--out", type=Path, default=None, help="output .npz (default: the instance's 'out')")
    args = parser.parse_args(argv)

    cfg = load_synthetic(args.config)
    choice = args.instance or cfg.default_instance
    if choice == ALL:
        if args.out is not None:
            parser.error(f"--out cannot be used with --instance {ALL}; outputs come from the config")
        names = list(cfg.instances)
    elif choice in cfg.instances:
        names = [choice]
    else:
        parser.error(f"unknown instance '{choice}'; choose from {sorted(cfg.instances)} or '{ALL}'")

    for name in names:
        inst = generate_instance(cfg, name, source=f"synthetic:{args.config.as_posix()}#{name}")
        out = args.out if args.out is not None else Path(cfg.instances[name].out)
        save_instance(out, inst)
        loaded = load_instance(out)
        if not loaded.equals(inst):
            print(f"ERROR: {out} does not read back identically", file=sys.stderr)
            return 1
        print(f"wrote {out}  ({loaded.summary()}, seed {loaded.meta['seed']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
