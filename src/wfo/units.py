"""Unit conversions. These are definitions, not model parameters.

Project convention: distances in metres, times in minutes, speeds in km/h.
"""

M_PER_KM = 1000.0
MIN_PER_HOUR = 60.0


def travel_minutes(distance_m, speed_kmh):
    """Minutes needed to cover ``distance_m`` metres at ``speed_kmh`` km/h."""
    return distance_m / M_PER_KM / speed_kmh * MIN_PER_HOUR
