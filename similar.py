"""Finds the regions most like a given one.

Each region is described by a handful of numbers on a 0 to 1 scale: its coast,
nature, historic feel and crowds, and, where it has climate data, how warm
its summers and winters are and how much rain falls. Two regions are as
alike as those numbers are close.

Like matcher.py this file has no Flask code, so it can be read and tested alone.
"""
import math

import matcher

# Winter highs are placed on a scale from -5 C to 20 C.
WINTER_COLD_C = -5.0
WINTER_MILD_C = 20.0
WINTER_MONTHS = (12, 1, 2)
# Rain over a whole year is placed on a scale from 0 to 1500 mm.
YEAR_WET_MM = 1500.0
# A figure the region has and the other region lacks counts as this far apart,
# so a region with full data prefers neighbours with full data too.
MISSING_GAP = 0.3

DEFAULT_COUNT = 5
MAX_COUNT = 10

# What each figure is called when the page says what was compared.
TOPICS = {
    "coast": "coast",
    "nature": "nature",
    "historic": "historic feel",
    "crowd": "crowds",
    "summer_heat": "climate",
    "winter_heat": "climate",
    "summer_rain": "climate",
    "year_rain": "climate",
}


def _clamp(value):
    return max(0.0, min(1.0, value))


def profile(region):
    """The region's figures on a 0 to 1 scale. Unknown figures are left out."""
    figures = {}
    for name in ("coast", "nature", "historic", "crowd"):
        value = region["features"].get(name)
        if value is not None:
            figures[name] = value
    climate = region.get("climate")
    if climate:
        figures["summer_heat"] = matcher.feature_value(region, "temperature")
        figures["summer_rain"] = matcher.feature_value(region, "rainfall")
        winter = sum(climate["temp_max_c"][month - 1] for month in WINTER_MONTHS) / len(WINTER_MONTHS)
        figures["winter_heat"] = _clamp((winter - WINTER_COLD_C) / (WINTER_MILD_C - WINTER_COLD_C))
        figures["year_rain"] = _clamp(sum(climate["precip_mm"]) / YEAR_WET_MM)
    return figures


def likeness(target, other):
    """How alike two profiles are, from 0 to 100, and which topics were compared.

    The gap between the regions is the root mean square of the differences in
    the target's figures. A figure the other region lacks counts as MISSING_GAP.
    Returns (None, []) when the two regions share no figure at all.
    """
    gaps = []
    compared = []
    for name, value in target.items():
        if name in other:
            gaps.append(abs(value - other[name]))
            if TOPICS[name] not in compared:
                compared.append(TOPICS[name])
        else:
            gaps.append(MISSING_GAP)
    if not compared:
        return None, []
    gap = math.sqrt(sum(g * g for g in gaps) / len(gaps))
    return round((1 - gap) * 100), compared


def most_similar(region, regions, count=DEFAULT_COUNT):
    """The regions most like this one, closest first, never the region itself."""
    target = profile(region)
    found = []
    for other in regions:
        if other["id"] == region["id"]:
            continue
        score, compared = likeness(target, profile(other))
        if score is None:
            continue
        found.append({
            "id": other["id"],
            "name": other["name"],
            "country_name": other["country_name"],
            "similarity": score,
            "compared_on": compared,
        })
    found.sort(key=lambda entry: (-entry["similarity"], entry["id"]))
    return found[:count]
