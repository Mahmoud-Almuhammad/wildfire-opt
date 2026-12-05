"""Unit conversions. These are definitions, not model parameters.

Project convention: distances in metres, times in minutes, speeds in km/h.
"""

M_PER_KM = 1000.0
MIN_PER_HOUR = 60.0


def travel_minutes(distance_m, speed_kmh):
    """Minutes needed to cover ``distance_m`` metres at ``speed_kmh`` km/h."""
    return distance_m / M_PER_KM / speed_kmh * MIN_PER_HOUR


def m_per_min(speed_kmh):
    """Speed in metres per minute from km/h."""
    return speed_kmh * M_PER_KM / MIN_PER_HOUR


PERCENT = 100.0


def slope_percent(slope_deg):
    """Slope in percent (rise/run x 100) from degrees."""
    import numpy as np

    return PERCENT * np.tan(np.radians(slope_deg))
