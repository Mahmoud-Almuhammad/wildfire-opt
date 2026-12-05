"""Problem instance shared by synthetic (Phase 1) and real (Phase 3) data.

One instance = one ``.npz`` file (see docs/decisions.md):

==========  ======================  =======  ==========================================
key         shape                   dtype    meaning
==========  ======================  =======  ==========================================
w           (n_cells,)              float64  risk weights, >= 0, sum to 1
cell_xy     (n_cells, 2)            float64  cell centres, metres, projected CRS
T_h         (n_cells, n_heli)       float64  minutes from helibase candidate j to cell i
T_a         (n_cells, n_engine)     float64  minutes from engine candidate j to cell i
V           (n_tower, n_cells)      bool     tower candidate k sees cell i
heli_xy     (n_heli, 2)             float64  candidate coordinates
engine_xy   (n_engine, 2)           float64
tower_xy    (n_tower, 2)            float64
cell_id     (n_cells,)              int64    unique IDs; map rows to grid.gpkg
heli_id     (n_heli,)               int64    unique candidate IDs
engine_id   (n_engine,)             int64
tower_id    (n_tower,)              int64
heli_existing   (n_heli,)           bool     candidate is an existing facility (v2)
engine_existing (n_engine,)         bool     (v2)
tower_existing  (n_tower,)          bool     (v2)
cell_slope_deg  (n_cells,)          float64  optional (v3): mean slope in degrees (f2 growth factor)
cell_veg_score  (n_cells,)          float64  optional (v3): vegetation score >= 0 (f2 fuel factor)
meta_json   ()                      str      JSON: name, crs, source, seed, created (+ extras)
format_ver  ()                      int      FORMAT_VERSION
==========  ======================  =======  ==========================================

A candidate type may have zero candidates (e.g. ``T_h`` of shape (n_cells, 0)),
but n_cells >= 1 and n_heli + n_engine >= 1.

Format history: version 1 had no ``*_existing`` flags; :func:`load_instance`
still reads version-1 files and sets every flag to False. Version 3 adds the
optional per-cell ``cell_slope_deg`` and ``cell_veg_score`` (both or neither;
None when absent, as in every v1/v2 file). Files are always written as the
current version. The flags default to all False when not given.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

FORMAT_VERSION = 3
SUPPORTED_VERSIONS = (1, 2, 3)

# Numerical tolerance for sum(w) == 1 (a floating-point tolerance, not a model parameter).
W_SUM_ATOL = 1e-9

META_REQUIRED = ("name", "crs", "source", "seed", "created")

_FLOAT, _BOOL, _INT = "float", "bool", "int"
ARRAY_KINDS = {
    "w": _FLOAT,
    "cell_xy": _FLOAT,
    "T_h": _FLOAT,
    "T_a": _FLOAT,
    "V": _BOOL,
    "heli_xy": _FLOAT,
    "engine_xy": _FLOAT,
    "tower_xy": _FLOAT,
    "cell_id": _INT,
    "heli_id": _INT,
    "engine_id": _INT,
    "tower_id": _INT,
    "heli_existing": _BOOL,
    "engine_existing": _BOOL,
    "tower_existing": _BOOL,
}
FLAG_KEYS = ("heli_existing", "engine_existing", "tower_existing")
_V1_KEYS = tuple(k for k in ARRAY_KINDS if k not in FLAG_KEYS)
# Optional per-cell arrays (v3): stored only when present; both or neither.
OPTIONAL_KINDS = {"cell_slope_deg": _FLOAT, "cell_veg_score": _FLOAT}
_DTYPES = {_FLOAT: np.float64, _BOOL: np.bool_, _INT: np.int64}
_META_KEY = "meta_json"
_VERSION_KEY = "format_version"
_XY_DIM = 2


class InstanceError(ValueError):
    """Invalid instance data or file. The message names the field (and file)."""


def make_meta(name: str, crs: str, source: str, seed: int | None, **extra: Any) -> dict:
    """Build a meta dict with a UTC ``created`` timestamp."""
    meta = {
        "name": name,
        "crs": crs,
        "source": source,
        "seed": seed,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    meta.update(extra)
    return meta


def _as_array(name: str, value: Any) -> np.ndarray:
    kind = ARRAY_KINDS.get(name) or OPTIONAL_KINDS[name]
    arr = np.asarray(value)
    if arr.size > 0:  # empty arrays of any dtype are accepted and cast
        dk = arr.dtype.kind
        if kind == _FLOAT and dk not in "fiu":
            raise InstanceError(f"{name}: expected a numeric array, got dtype {arr.dtype}")
        if kind == _BOOL and dk != "b":
            raise InstanceError(f"{name}: expected a bool array, got dtype {arr.dtype}")
        if kind == _INT and dk not in "iu":
            raise InstanceError(f"{name}: expected an integer array, got dtype {arr.dtype}")
    out = np.array(arr, dtype=_DTYPES[kind], copy=True)
    out.setflags(write=False)
    return out


def _check_shape(name: str, arr: np.ndarray, expected: tuple) -> None:
    if arr.shape != expected:
        raise InstanceError(f"{name}: expected shape {expected}, got {arr.shape}")


def _check_meta(meta: Any) -> dict:
    if not isinstance(meta, dict):
        raise InstanceError(f"meta: expected a dict, got {type(meta).__name__}")
    missing = [k for k in META_REQUIRED if k not in meta]
    if missing:
        raise InstanceError(f"meta: missing keys {missing}")
    for key in ("name", "crs", "source"):
        if not isinstance(meta[key], str) or not meta[key].strip():
            raise InstanceError(f"meta.{key}: expected a non-empty string, got {meta[key]!r}")
    seed = meta["seed"]
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        raise InstanceError(f"meta.seed: expected an integer or null, got {seed!r}")
    try:
        datetime.fromisoformat(meta["created"])
    except (TypeError, ValueError):
        raise InstanceError(f"meta.created: expected an ISO-8601 timestamp, got {meta['created']!r}") from None
    try:
        # JSON round trip: checks serialisability and decouples from the caller's dict.
        return json.loads(json.dumps(meta, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise InstanceError(f"meta: not JSON-serialisable ({exc})") from None


@dataclass(frozen=True, eq=False)
class Instance:
    w: np.ndarray
    cell_xy: np.ndarray
    T_h: np.ndarray
    T_a: np.ndarray
    V: np.ndarray
    heli_xy: np.ndarray
    engine_xy: np.ndarray
    tower_xy: np.ndarray
    cell_id: np.ndarray
    heli_id: np.ndarray
    engine_id: np.ndarray
    tower_id: np.ndarray
    meta: dict
    heli_existing: np.ndarray | None = None
    engine_existing: np.ndarray | None = None
    tower_existing: np.ndarray | None = None
    cell_slope_deg: np.ndarray | None = None
    cell_veg_score: np.ndarray | None = None

    def __post_init__(self) -> None:
        for name, ids in zip(FLAG_KEYS, (self.heli_id, self.engine_id, self.tower_id)):
            if getattr(self, name) is None:  # not given -> no existing facilities
                n_ids = np.shape(ids)[0] if np.ndim(ids) else 0
                object.__setattr__(self, name, np.zeros(n_ids, dtype=bool))
        for name in ARRAY_KINDS:
            object.__setattr__(self, name, _as_array(name, getattr(self, name)))
        object.__setattr__(self, "meta", _check_meta(self.meta))
        present = [k for k in OPTIONAL_KINDS if getattr(self, k) is not None]
        if present and len(present) != len(OPTIONAL_KINDS):
            raise InstanceError(f"{', '.join(OPTIONAL_KINDS)}: give both or neither (got only {present})")
        for name in present:
            object.__setattr__(self, name, _as_array(name, getattr(self, name)))

        # Dimensions
        for name, ndim in (("w", 1), ("T_h", 2), ("T_a", 2), ("V", 2)):
            arr = getattr(self, name)
            if arr.ndim != ndim:
                raise InstanceError(f"{name}: expected {ndim}-D array, got shape {arr.shape}")
        n = self.w.shape[0]
        n_heli, n_engine, n_tower = self.T_h.shape[1], self.T_a.shape[1], self.V.shape[0]
        if n < 1:
            raise InstanceError("w: an instance needs at least one cell")
        if n_heli + n_engine < 1:
            raise InstanceError("T_h, T_a: n_heli + n_engine must be at least 1")

        _check_shape("cell_xy", self.cell_xy, (n, _XY_DIM))
        _check_shape("T_h", self.T_h, (n, n_heli))
        _check_shape("T_a", self.T_a, (n, n_engine))
        _check_shape("V", self.V, (n_tower, n))
        _check_shape("heli_xy", self.heli_xy, (n_heli, _XY_DIM))
        _check_shape("engine_xy", self.engine_xy, (n_engine, _XY_DIM))
        _check_shape("tower_xy", self.tower_xy, (n_tower, _XY_DIM))
        for name, size in (("cell_id", n), ("heli_id", n_heli), ("engine_id", n_engine), ("tower_id", n_tower)):
            arr = getattr(self, name)
            _check_shape(name, arr, (size,))
            if np.unique(arr).size != arr.size:
                raise InstanceError(f"{name}: IDs must be unique")
        for name, size in zip(FLAG_KEYS, (n_heli, n_engine, n_tower)):
            _check_shape(name, getattr(self, name), (size,))

        # Values
        for name, kind in ARRAY_KINDS.items():
            arr = getattr(self, name)
            if kind == _FLOAT and not np.all(np.isfinite(arr)):
                raise InstanceError(f"{name}: contains NaN or inf")
        for name in present:
            arr = getattr(self, name)
            _check_shape(name, arr, (n,))
            if not np.all(np.isfinite(arr)):
                raise InstanceError(f"{name}: contains NaN or inf")
            if np.any(arr < 0):
                raise InstanceError(f"{name}: values must be >= 0")
        for name in ("T_h", "T_a"):
            if np.any(getattr(self, name) < 0):
                raise InstanceError(f"{name}: travel times must be >= 0")
        if np.any(self.w < 0):
            raise InstanceError("w: risk weights must be >= 0")
        total = float(self.w.sum())
        if abs(total - 1.0) > W_SUM_ATOL:
            raise InstanceError(f"w: risk weights must sum to 1 (got {total!r})")

    @property
    def n_cells(self) -> int:
        return self.w.shape[0]

    @property
    def n_heli(self) -> int:
        return self.T_h.shape[1]

    @property
    def n_engine(self) -> int:
        return self.T_a.shape[1]

    @property
    def n_tower(self) -> int:
        return self.V.shape[0]

    @property
    def has_cell_attributes(self) -> bool:
        """True when the optional per-cell slope and vegetation arrays (v3) are present."""
        return self.cell_slope_deg is not None

    def arrays(self) -> dict[str, np.ndarray]:
        """All arrays to store: the required ones plus the optional ones that are present."""
        out = {name: getattr(self, name) for name in ARRAY_KINDS}
        out.update({k: getattr(self, k) for k in OPTIONAL_KINDS if getattr(self, k) is not None})
        return out

    def equals(self, other: "Instance") -> bool:
        """Exact equality of all arrays (values, shapes, dtypes) and meta."""
        if not isinstance(other, Instance):
            return False
        mine, theirs = self.arrays(), other.arrays()
        if mine.keys() != theirs.keys():
            return False
        for name, a in mine.items():
            b = theirs[name]
            if a.dtype != b.dtype or not np.array_equal(a, b):
                return False
        return self.meta == other.meta

    def summary(self) -> str:
        n_ex = [int(getattr(self, k).sum()) for k in FLAG_KEYS]
        return (
            f"{self.meta['name']}: {self.n_cells} cells, {self.n_heli} heli, "
            f"{self.n_engine} engine, {self.n_tower} tower candidates "
            f"(existing: {n_ex[0]} heli, {n_ex[1]} engine, {n_ex[2]} tower)"
        )


def save_instance(path: str | os.PathLike, inst: Instance) -> Path:
    """Write ``inst`` to one compressed ``.npz`` file (parent dirs are created)."""
    path = Path(path)
    if path.suffix != ".npz":
        raise InstanceError(f"{path}: instance files must end in .npz")
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        **inst.arrays(),
        **{_META_KEY: np.array(json.dumps(inst.meta)), _VERSION_KEY: np.array(FORMAT_VERSION)},
    )
    return path


def load_instance(path: str | os.PathLike) -> Instance:
    """Read and validate an instance written by :func:`save_instance`."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"{path}: instance file not found")
    try:
        with np.load(path, allow_pickle=False) as z:
            keys = set(z.files)
            if _VERSION_KEY not in keys:
                raise InstanceError(f"missing '{_VERSION_KEY}'; not an instance file?")
            version = int(z[_VERSION_KEY])
            if version not in SUPPORTED_VERSIONS:
                raise InstanceError(f"format_version {version} is not supported (expected one of {SUPPORTED_VERSIONS})")
            names = _V1_KEYS if version == 1 else tuple(ARRAY_KINDS)
            if version >= 3:
                names += tuple(k for k in OPTIONAL_KINDS if k in keys)
            expected = set(names) | {_META_KEY, _VERSION_KEY}
            if keys != expected:
                raise InstanceError(
                    f"keys do not match format {version}: "
                    f"missing {sorted(expected - keys)}, unexpected {sorted(keys - expected)}"
                )
            arrays = {name: z[name] for name in names}
            meta = json.loads(str(z[_META_KEY]))
        return Instance(**arrays, meta=meta)
    except InstanceError as exc:
        raise InstanceError(f"{path}: {exc}") from None
    except (ValueError, OSError) as exc:  # corrupt zip, bad JSON, pickled object arrays
        raise InstanceError(f"{path}: cannot read instance ({exc})") from None


# Field order check: every dataclass field except meta is a known array.
assert [f.name for f in fields(Instance) if f.name != "meta"] == list(ARRAY_KINDS) + list(OPTIONAL_KINDS)
