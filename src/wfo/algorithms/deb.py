"""Deb's feasibility rules (Deb 2000, Comput. Methods Appl. Mech. Eng. 186:311-338; decisions.md 2026-12-07).

a is better than b if
* a is feasible and b is not, or
* both are infeasible and a has the lower violation, or
* both are feasible and a has the lower objective value.
"""

from __future__ import annotations

import numpy as np


def deb_better(f_a, v_a, f_b, v_b) -> np.ndarray:
    """Element-wise: is (objective f_a, violation v_a) strictly better than (f_b, v_b)? Violations are >= 0."""
    f_a, v_a, f_b, v_b = (np.asarray(x, dtype=float) for x in (f_a, v_a, f_b, v_b))
    feas_a, feas_b = v_a <= 0.0, v_b <= 0.0
    return np.where(feas_a & feas_b, f_a < f_b, np.where(feas_a | feas_b, feas_a, v_a < v_b))
