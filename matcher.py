"""Scores how well each region fits the traveller's filters.

The page sends the chosen filters, for example
    {"temperature": "high", "coast": "high", "crowd": "low"}
and optionally a month (1 to 12). Every region gets a score from 0 to 100,
or None when the region has no data for one of the chosen filters.

A trip can also be limited to regions within a distance of a Turkish city,
or to a few countries. Regions past a limit keep their score but are marked
"outside".
"""
import math

# Each level is one third of the 0 to 1 scale: (start, end).
LEVEL_BANDS = {"low": (0.0, 1 / 3), "medium": (1 / 3, 2 / 3), "high": (2 / 3, 1.0)}
# Outside its band a value still earns partial credit, falling to nothing
# once it is this far away.
NEAR_MISS_DISTANCE = 0.2

# The order here is the order of the filter panel.
FILTERS = {
    "temperature": {
        "label": "Temperature",
        "levels": {"low": "Cool", "medium": "Mild", "high": "Hot"},
        "seasonal": True,
    },
    "rainfall": {
        "label": "Rainfall",
        "levels": {"low": "Dry", "medium": "Some rain", "high": "Rainy"},
        "seasonal": True,
    },
    "coast": {
        "label": "Sea and coast",
        "levels": {"low": "Inland", "medium": "Some coast", "high": "Seaside"},
        "seasonal": False,
    },
    "nature": {
        "label": "Mountains and wild nature",
        "levels": {"low": "Flat, built-up", "medium": "Mixed", "high": "Wild"},
        "seasonal": False,
    },
    "historic": {
        "label": "Historic feel",
        "levels": {"low": "Little", "medium": "Some", "high": "Rich"},
        "seasonal": False,
    },
    "crowd": {
        "label": "Crowds",
        "levels": {"low": "Quiet", "medium": "Moderate", "high": "Busy"},
        "seasonal": False,
    },
}

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
SUMMER_MONTHS = (6, 7, 8)

# Summer-style daily highs are placed on a scale from 10 C to 34 C. In thirds
# that makes "cool" below 18 C, "mild" 18 to 26 C and "hot" above 26 C.
TEMP_COLD_C = 10.0
TEMP_HOT_C = 34.0
# Monthly rain is placed on a scale from 0 to 120 mm. In thirds that makes
# "dry" below 40 mm, "some rain" 40 to 80 mm and "rainy" above 80 mm.
RAIN_WET_MM = 120.0

DEFAULT_THRESHOLD = 70

# Where a trip from Turkey starts: the centre of each city.
ORIGINS = {
    "istanbul": {"label": "Istanbul", "lat": 41.0082, "lon": 28.9784},
    "ankara": {"label": "Ankara", "lat": 39.9334, "lon": 32.8597},
    "izmir": {"label": "Izmir", "lat": 38.4237, "lon": 27.1428},
}
# The distance slider. 5000 km reaches every region, the Azores included.
DISTANCE_MIN_KM = 250
DISTANCE_MAX_KM = 5000
DISTANCE_STEP_KM = 250
DISTANCE_DEFAULT_KM = 2000
EARTH_RADIUS_KM = 6371.0


class FilterError(ValueError):
    """The request named a filter, level or month that does not exist."""


def _clamp(value):
    return max(0.0, min(1.0, value))


def validate(filters, month):
    """Check the request and return (filters, month) in a clean form."""
    if not isinstance(filters, dict):
        raise FilterError("'filters' must be an object such as {\"coast\": \"high\"}.")
    clean = {}
    for name, level in filters.items():
        if name not in FILTERS:
            raise FilterError(f"Unknown filter '{name}'. Use one of: {', '.join(FILTERS)}.")
        if level is None:
            continue
        if level not in LEVEL_BANDS:
            raise FilterError(f"Unknown level '{level}' for '{name}'. Use low, medium or high.")
        clean[name] = level
    if month is not None:
        if isinstance(month, bool) or not isinstance(month, int) or not 1 <= month <= 12:
            raise FilterError("'month' must be a number from 1 to 12, or null for summer.")
    return clean, month


def validate_distance(origin, max_km):
    """Check the distance part of a request and return (origin, max_km).

    An origin alone only adds each region's distance to the answer; with
    max_km as well, regions further away are left outside.
    """
    if origin is None:
        if max_km is not None:
            raise FilterError("'max_km' needs an 'origin' to measure from.")
        return None, None
    if origin not in ORIGINS:
        raise FilterError(f"Unknown origin '{origin}'. Use one of: {', '.join(ORIGINS)}.")
    if max_km is None:
        return origin, None
    if isinstance(max_km, bool) or not isinstance(max_km, (int, float)):
        raise FilterError("'max_km' must be a number of kilometres.")
    if not DISTANCE_MIN_KM <= max_km <= DISTANCE_MAX_KM:
        raise FilterError(f"'max_km' must be from {DISTANCE_MIN_KM} to {DISTANCE_MAX_KM}.")
    return origin, max_km


def country_list(regions):
    """Every country in the data, by name, with how many regions it has."""
    countries = {}
    for region in regions:
        entry = countries.setdefault(region["country"], {"code": region["country"], "name": region["country_name"], "regions": 0})
        entry["regions"] += 1
    return sorted(countries.values(), key=lambda entry: entry["name"])


def validate_countries(countries, regions):
    """Check the country part of a request and return a set of codes (empty for all)."""
    if countries is None:
        return set()
    if not isinstance(countries, list) or not all(isinstance(code, str) for code in countries):
        raise FilterError("'countries' must be a list of country codes such as [\"IT\", \"ES\"].")
    known = {region["country"] for region in regions}
    unknown = [code for code in countries if code not in known]
    if unknown:
        raise FilterError(f"Unknown country code '{unknown[0]}'. Use the codes listed in /api/meta.")
    return set(countries)


def distance_km(lat1, lon1, lat2, lon2):
    """Straight-line (great-circle) distance between two points, in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def region_distance(region, origin):
    """Kilometres from a starting city to the middle of a region, rounded."""
    start = ORIGINS[origin]
    lat, lon = region["centroid"]
    return round(distance_km(start["lat"], start["lon"], lat, lon))


def climate_value(region, kind, month=None):
    """Average of a climate series for one month, or for June to August."""
    climate = region.get("climate")
    if not climate:
        return None
    series = climate["temp_max_c"] if kind == "temperature" else climate["precip_mm"]
    months = (month,) if month else SUMMER_MONTHS
    return sum(series[m - 1] for m in months) / len(months)


def feature_value(region, name, month=None):
    """The region's value for one filter on the 0 to 1 scale, or None if unknown."""
    if name == "temperature":
        degrees = climate_value(region, "temperature", month)
        if degrees is None:
            return None
        return _clamp((degrees - TEMP_COLD_C) / (TEMP_HOT_C - TEMP_COLD_C))
    if name == "rainfall":
        millimetres = climate_value(region, "rainfall", month)
        if millimetres is None:
            return None
        return _clamp(millimetres / RAIN_WET_MM)
    return region["features"].get(name)


def level_of(value):
    """Name the third of the scale a value falls in."""
    if value is None:
        return None
    if value < 1 / 3:
        return "low"
    if value < 2 / 3:
        return "medium"
    return "high"


def match_one(value, level):
    """How well a value fits the wanted level, from 0 to 1.

    Inside the level's third of the scale the fit is perfect. Outside it the
    fit drops in a straight line and reaches 0 at NEAR_MISS_DISTANCE away.
    """
    start, end = LEVEL_BANDS[level]
    if value < start:
        distance = start - value
    elif value > end:
        distance = value - end
    else:
        return 1.0
    return _clamp(1.0 - distance / NEAR_MISS_DISTANCE)


def _depth(value, level):
    """How far inside the wanted end of the scale a value sits. Only breaks ties."""
    start, end = LEVEL_BANDS[level]
    centre = {"low": 0.0, "medium": 0.5, "high": 1.0}[level]
    return 1.0 - abs(value - centre)


def score_region(region, filters, month=None):
    """Score one region against already validated filters."""
    matches = {}
    missing = []
    depth = 0.0
    for name, level in filters.items():
        value = feature_value(region, name, month)
        if value is None:
            missing.append(name)
        else:
            matches[name] = round(match_one(value, level) * 100)
            depth += _depth(value, level)
    if missing or not matches:
        score = None
    else:
        score = round(sum(matches.values()) / len(matches))
    return {"id": region["id"], "score": score, "matches": matches, "missing": missing, "_depth": depth}


def score_all(regions, filters, month=None, origin=None, max_km=None, countries=None):
    """Score every region. Returns a list ordered best first, unknown last.

    With an origin, each result also carries "distance_km". With max_km too,
    regions further away get "distance" in their "outside" list and go last.
    With countries, regions of other countries get "country" in that list.
    """
    filters, month = validate(filters, month)
    origin, max_km = validate_distance(origin, max_km)
    countries = validate_countries(countries, regions)
    limited = max_km is not None or bool(countries)
    results = []
    for region in regions:
        result = score_region(region, filters, month)
        result["outside"] = []
        if origin:
            result["distance_km"] = region_distance(region, origin)
            if max_km is not None and result["distance_km"] > max_km:
                result["outside"].append("distance")
        if countries and region["country"] not in countries:
            result["outside"].append("country")
        if limited and not filters:
            # Only a limit was chosen: every region inside it fits fully.
            result["score"] = 100
        results.append(result)
    # Regions inside the limits first, then best score. Equal scores are
    # ordered by distance (closest first), then by how firmly the region sits
    # in the wanted range, then by id so the order never changes between runs.
    results.sort(
        key=lambda r: (
            bool(r["outside"]),
            r["score"] is None,
            -(r["score"] or 0),
            r.get("distance_km", 0),
            -r["_depth"],
            r["id"],
        )
    )
    for result in results:
        del result["_depth"]
    return results


def apply_limits(results, regions, origin=None, max_km=None, countries=None):
    """Add the distance and country limits to results that are already scored.

    Used for travel-profile (preset) results, which are scored elsewhere. The
    order of the scored results is kept; regions outside a limit go last.
    """
    origin, max_km = validate_distance(origin, max_km)
    countries = validate_countries(countries, regions)
    by_id = {region["id"]: region for region in regions}
    for result in results:
        region = by_id[result["id"]]
        result["outside"] = []
        if origin:
            result["distance_km"] = region_distance(region, origin)
            if max_km is not None and result["distance_km"] > max_km:
                result["outside"].append("distance")
        if countries and region["country"] not in countries:
            result["outside"].append("country")
    results.sort(key=lambda r: bool(r["outside"]))  # stable: keeps the scored order
    return results


def score_by_month(region, filters):
    """Score one region for each month of the year: twelve scores, January first.

    A score is None when the region has no data for one of the chosen filters.
    """
    filters, _ = validate(filters, None)
    return [score_region(region, filters, month)["score"] for month in range(1, 13)]


def is_seasonal(filters):
    """True when at least one chosen filter changes from month to month."""
    return any(FILTERS[name]["seasonal"] for name, level in filters.items() if name in FILTERS and level)


def describe(region):
    """A plain sentence about a region, used when nobody has written a summary."""
    features = region["features"]
    parts = []
    coast = level_of(features.get("coast"))
    if coast == "high":
        parts.append("a long coastline")
    elif coast == "medium":
        parts.append("some coastline")
    elif coast == "low":
        parts.append("no real coastline")
    nature = level_of(features.get("nature"))
    if nature == "high":
        parts.append("mountainous, thinly settled country")
    elif nature == "low":
        parts.append("mostly flat or built-up land")
    historic = level_of(features.get("historic"))
    if historic == "high":
        parts.append("a lot of heritage to see")
    crowd = level_of(features.get("crowd"))
    if crowd == "high":
        parts.append("busy towns")
    elif crowd == "low":
        parts.append("few crowds")

    sentence = f"A region of {region['country_name']}"
    if parts:
        sentence += " with " + ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]
    sentence += "."

    summer = climate_value(region, "temperature")
    if summer is not None:
        sentence += f" Summer afternoons reach about {round(summer)} °C."
    return sentence
