"""Environment self-check: ``python -m wfo.check_env``.

Reports Python/OS, CPU count and package versions, checks GDAL and PROJ,
reprojects a small GeoDataFrame to the project CRS (configs/region.yaml) and
back, and loads all configs. Exits with status 1 if any check fails.
"""

from __future__ import annotations

import importlib
import os
import platform
import sys
import traceback
from pathlib import Path
from typing import Callable

# (label, import name) of every package the project relies on.
PACKAGES = [
    ("numpy", "numpy"),
    ("pandas", "pandas"),
    ("scipy", "scipy"),
    ("geopandas", "geopandas"),
    ("rasterio", "rasterio"),
    ("gdal (osgeo)", "osgeo.gdal"),
    ("shapely", "shapely"),
    ("pyproj", "pyproj"),
    ("osmnx", "osmnx"),
    ("networkx", "networkx"),
    ("earthengine-api", "ee"),
    ("pymoo", "pymoo"),
    ("mealpy", "mealpy"),
    ("scikit-posthocs", "scikit_posthocs"),
    ("matplotlib", "matplotlib"),
    ("pyyaml", "yaml"),
    ("joblib", "joblib"),
    ("pyarrow", "pyarrow"),
    ("pytest", "pytest"),
    ("wfo", "wfo"),
]

PROJ_ENV_VARS = ("PROJ_LIB", "PROJ_DATA", "GDAL_DATA")


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []

    def info(self, label: str, value: object) -> None:
        print(f"  {label:<28} {value}")

    def ok(self, label: str, value: object = "ok") -> None:
        print(f"  {label:<28} {value}")

    def fail(self, label: str, message: str) -> None:
        self.failures.append(label)
        print(f"  {label:<28} FAILED: {message}")

    def run(self, label: str, fn: Callable[[], object]) -> object:
        try:
            result = fn()
        except Exception as exc:  # report every failure, keep checking
            self.fail(label, f"{type(exc).__name__}: {exc}")
            if os.environ.get("WFO_DEBUG"):
                traceback.print_exc()
            return None
        self.ok(label, "ok" if result is None else result)
        return result


def _version(module) -> str:
    return str(getattr(module, "__version__", "unknown"))


def check_system(r: Report) -> None:
    print("System")
    r.info("python", f"{platform.python_version()} ({sys.executable})")
    r.info("os", platform.platform())
    r.info("cpu count (os)", os.cpu_count())
    try:
        import joblib

        r.info("cpu count (joblib)", joblib.cpu_count())
    except Exception as exc:
        r.fail("cpu count (joblib)", str(exc))
    in_conda = Path(sys.prefix, "conda-meta").is_dir()
    r.info("conda env", os.environ.get("CONDA_DEFAULT_ENV", "?") + ("" if in_conda else " (not a conda prefix!)"))
    if not in_conda:
        r.fail("conda prefix", f"{sys.prefix} is not a conda environment")


def check_imports(r: Report) -> None:
    print("Packages")
    for label, name in PACKAGES:
        r.run(label, lambda name=name: _version(importlib.import_module(name)))


def check_gdal(r: Report) -> None:
    print("GDAL")

    def compare() -> str:
        import rasterio
        from osgeo import gdal

        osgeo_v = gdal.__version__
        rio_v = rasterio.__gdal_version__
        if osgeo_v != rio_v:
            raise RuntimeError(
                f"osgeo uses GDAL {osgeo_v} but rasterio uses GDAL {rio_v}; "
                "a pip wheel is probably mixed in - recreate the env from environment.yml"
            )
        return f"osgeo {osgeo_v} == rasterio {rio_v}"

    r.run("gdal version match", compare)

    def drivers() -> str:
        from osgeo import gdal

        missing = [d for d in ("GTiff", "GPKG") if gdal.GetDriverByName(d) is None]
        if missing:
            raise RuntimeError(f"missing GDAL drivers: {missing}")
        return f"{gdal.GetDriverCount()} drivers (GTiff, GPKG present)"

    r.run("gdal drivers", drivers)


def check_proj(r: Report, crs_text: str) -> None:
    print("PROJ")
    for var in PROJ_ENV_VARS:
        r.info(f"env {var}", os.environ.get(var, "(not set)"))

    def data_dir() -> str:
        import pyproj
        from pyproj.datadir import get_data_dir

        d = Path(get_data_dir())
        if not (d / "proj.db").is_file():
            raise RuntimeError(f"proj.db not found in {d}")
        return f"PROJ {pyproj.proj_version_str}, proj.db in {d}"

    r.run("proj data", data_dir)

    def pyproj_crs() -> str:
        from pyproj import CRS

        crs = CRS.from_user_input(crs_text)
        return crs.name

    def rasterio_crs() -> str:
        from rasterio.crs import CRS

        crs = CRS.from_user_input(crs_text)
        if not crs.is_projected:
            raise RuntimeError(f"rasterio reads {crs_text} as not projected")
        return crs.to_string()

    def osr_crs() -> str:
        from osgeo import osr

        osr.UseExceptions()
        srs = osr.SpatialReference()
        srs.SetFromUserInput(crs_text)
        if not srs.IsProjected():
            raise RuntimeError(f"osr reads {crs_text} as not projected")
        return srs.GetName()

    r.run(f"{crs_text} in pyproj", pyproj_crs)
    r.run(f"{crs_text} in rasterio", rasterio_crs)
    r.run(f"{crs_text} in osr", osr_crs)


def check_reprojection(r: Report, crs_text: str) -> None:
    """Reproject points around the centre of the CRS's area of use and back."""
    print("Reprojection")

    def roundtrip() -> str:
        import geopandas as gpd
        import numpy as np
        from pyproj import CRS
        from shapely.geometry import Point

        target = CRS.from_user_input(crs_text)
        geographic = target.geodetic_crs
        aou = target.area_of_use
        if aou is None:
            raise RuntimeError(f"{crs_text} has no area of use")
        lon_c = (aou.west + aou.east) / 2
        lat_c = (aou.south + aou.north) / 2
        # Three points spread over the middle half of the area of use.
        dlon = (aou.east - aou.west) / 4
        dlat = (aou.north - aou.south) / 4
        lons = np.array([lon_c - dlon, lon_c, lon_c + dlon])
        lats = np.array([lat_c - dlat, lat_c, lat_c + dlat])
        gdf = gpd.GeoDataFrame(
            {"id": range(len(lons))}, geometry=[Point(x, y) for x, y in zip(lons, lats)], crs=geographic
        )
        projected = gdf.to_crs(target)
        xy = np.column_stack([projected.geometry.x, projected.geometry.y])
        if not np.all(np.isfinite(xy)):
            raise RuntimeError(f"non-finite projected coordinates: {xy.tolist()}")
        back = projected.to_crs(geographic)
        if not (np.allclose(back.geometry.x, lons) and np.allclose(back.geometry.y, lats)):
            raise RuntimeError("round trip did not return the original coordinates")
        return f"{len(gdf)} points {geographic.name} -> {target.to_string()} -> back, ok (centre x={xy[1, 0]:.0f} m, y={xy[1, 1]:.0f} m)"

    r.run(f"GeoDataFrame -> {crs_text}", roundtrip)


def check_configs(r: Report) -> str | None:
    """Load all configs; return the project CRS, or None if loading failed."""
    print("Configs")

    def load() -> str:
        import dataclasses

        from wfo.config import default_config_dir, load_all

        cfg = load_all()
        n_files = sum(dataclasses.is_dataclass(getattr(cfg, f.name)) for f in dataclasses.fields(cfg))
        return f"{n_files} files from {default_config_dir()}"

    if r.run("load all configs", load) is None:
        return None
    from wfo.config import load_region

    return load_region().crs


def main() -> int:
    r = Report()
    check_system(r)
    check_imports(r)
    check_gdal(r)
    crs_text = check_configs(r)
    if crs_text is not None:
        check_proj(r, crs_text)
        check_reprojection(r, crs_text)
    print()
    if r.failures:
        print(f"FAILED ({len(r.failures)}): {', '.join(r.failures)}")
        return 1
    print("OK: environment looks good")
    return 0


if __name__ == "__main__":
    sys.exit(main())
