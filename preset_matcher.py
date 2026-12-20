"""Profile-specific destination matching for EuropeTravel.

Keeps the original manual filter matcher unchanged while
adding essential criteria and weighted travel preferences.
"""

import matcher
from presets import get_preset


# ---------- Profile-specific configuration ----------

PRESET_RULES = {
    "beach": {
        "min_temperature": 24.0,
        "required_levels": {
            "coast": "high",
        },
        "weights": {
            "temperature": 0.45,
            "rainfall": 0.20,
            "coast": 0.35,
        },
    },
    "nature": {
        "required_levels": {
            "nature": "high",
        },
        "weights": {
            "temperature": 0.30,
            "rainfall": 0.15,
            "nature": 0.40,
            "crowd": 0.15,
        },
    },
    "cultural": {
        "required_levels": {
            "historic": "high",
        },
        "weights": {
            "temperature": 0.30,
            "rainfall": 0.15,
            "historic": 0.55,
        },
    },
    "quiet": {
        "required_levels": {
            "crowd": "low",
        },
        "weights": {
            "temperature": 0.25,
            "rainfall": 0.15,
            "crowd": 0.60,
        },
    },
    "winter": {
        "max_temperature": 10.0,
        "required_levels": {
            "nature": "high",
        },
        "weights": {
            "temperature": 0.70,
            "nature": 0.30,
        },
    },
    "balanced": {
        "required_levels": {},
        "weights": {
            "temperature": 0.20,
            "rainfall": 0.20,
            "coast": 0.15,
            "nature": 0.15,
            "historic": 0.15,
            "crowd": 0.15,
        },
    },
}


# ---------- Helpers ----------

def clamp(value, minimum=0, maximum=100):
    """Keep a score within its permitted range."""
    return max(minimum, min(maximum, value))


def get_configuration(preset_id, month=None):
    """Validate the preset and its selected month."""
    preset = get_preset(preset_id)

    if preset is None:
        raise matcher.FilterError(
            f"Unknown travel preset '{preset_id}'."
        )

    filters, month = matcher.validate(
        preset["filters"], month
    )

    return filters, month, PRESET_RULES[preset_id]


# ---------- Essential criteria ----------

def check_eligibility(region, rules, month=None):
    """Check whether a region meets essential profile criteria."""

    reasons = []
    missing = []

    min_temperature = rules.get("min_temperature")
    max_temperature = rules.get("max_temperature")

    if min_temperature is not None or max_temperature is not None:

        temperature = matcher.climate_value(
            region, "temperature", month
        )

        if temperature is None:
            missing.append("temperature")

        else:
            if (
                min_temperature is not None
                and temperature < min_temperature
            ):
                reasons.append(
                    f"Temperature is below {min_temperature:g} C."
                )

            if (
                max_temperature is not None
                and temperature > max_temperature
            ):
                reasons.append(
                    f"Temperature is above {max_temperature:g} C."
                )

    for name, required_level in rules.get(
        "required_levels", {}
    ).items():

        value = matcher.feature_value(
            region, name, month
        )

        if value is None:
            missing.append(name)
            continue

        actual_level = matcher.level_of(value)

        if actual_level != required_level:
            reasons.append(
                f"{name.capitalize()} does not meet "
                f"the required {required_level} level."
            )

    if reasons:
        return {
            "eligible": False,
            "reasons": reasons,
            "missing": missing,
        }

    if missing:
        return {
            "eligible": None,
            "reasons": [],
            "missing": missing,
        }

    return {
        "eligible": True,
        "reasons": [],
        "missing": [],
    }


# ---------- Profile-specific scores ----------

def winter_temperature_score(temperature):
    """Reward colder temperatures for winter travel."""
    return round(
        clamp(100 - temperature * 5)
    )


def ideal_temperature_score(temperature, ideal, tolerance):
    """Reward proximity to a heuristic ideal monthly daytime high."""
    return round(clamp(100 * (1 - abs(temperature - ideal) / tolerance)))


def beach_temperature_score(temperature):
    return ideal_temperature_score(temperature, 28, 12)


TEMPERATURE_TARGETS = {
    "nature": (20, 18),
    "cultural": (21, 20),
    "quiet": (20, 22),
    "balanced": (22, 20),
}


def dry_weather_score(rainfall):
    """Prefer lower monthly precipitation; not a rain-day forecast."""
    return round(clamp(100 * (1 - rainfall / 120)))


def score_preset_region(region, preset_id, month=None):
    """Calculate one region's travel profile suitability."""

    filters, month, rules = get_configuration(
        preset_id, month
    )

    base = matcher.score_region(
        region, filters, month
    )

    eligibility = check_eligibility(
        region, rules, month
    )

    matches = dict(base["matches"])

    missing = sorted(
        set(
            base["missing"] +
            eligibility["missing"]
        )
    )

    temperature = None

    if "temperature" in filters:
        temperature = matcher.climate_value(
            region, "temperature", month
        )

    # Use profile-specific temperature scoring.

    if temperature is not None:

        if preset_id == "winter":
            matches["temperature"] = (
                winter_temperature_score(temperature)
            )

        elif preset_id == "beach":
            matches["temperature"] = (
                beach_temperature_score(temperature)
            )

        elif preset_id in TEMPERATURE_TARGETS:
            matches["temperature"] = ideal_temperature_score(
                temperature, *TEMPERATURE_TARGETS[preset_id]
            )

    if filters.get("rainfall") == "low":
        rainfall = matcher.climate_value(region, "rainfall", month)
        if rainfall is not None:
            matches["rainfall"] = dry_weather_score(rainfall)

    # Distinguish known incompatibility from missing data.

    if eligibility["eligible"] is False:
        score = 0

    elif missing or eligibility["eligible"] is None:
        score = None

    else:
        weights = rules["weights"]

        total_weight = sum(weights.values())

        score = round(
            sum(
                matches[name] * weight
                for name, weight in weights.items()
            ) / total_weight
        )

    return {
        "id": region["id"],
        "score": score,
        "matches": matches,
        "missing": missing,
        "eligible": eligibility["eligible"],
        "reasons": eligibility["reasons"],
        "_depth": base["_depth"],
    }


# ---------- Rank destinations ----------

def score_preset_all(regions, preset_id, month=None):
    """Rank regions using a selected travel profile."""

    get_configuration(preset_id, month)

    results = [
        score_preset_region(
            region, preset_id, month
        )
        for region in regions
    ]

    results.sort(
        key=lambda result: (
            result["score"] is None,
            -(result["score"] or 0),
            result["eligible"] is False,
            -result["_depth"],
            result["id"],
        )
    )

    for result in results:
        del result["_depth"]

    return results


# ---------- Monthly suitability ----------

def score_preset_by_month(region, preset_id):
    """Return profile suitability for all twelve months."""

    return [
        score_preset_region(
            region, preset_id, month
        )["score"]
        for month in range(1, 13)
    ]
