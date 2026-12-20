"""Predefined travel preference profiles for EuropeTravel."""

from copy import deepcopy



PRESETS = [
    {
        "id": "beach",
        "name": "Beach Holiday",
        "description": "Warm weather, low rainfall and coastal destinations.",
        "icon": "umbrella",
        "recommended_months": [6, 7, 8, 9],
        "default_month": 7,
        "season_label": "June - September",
        "filters": {
            "temperature": "high",
            "rainfall": "low",
            "coast": "high",
        },
    },
    {
        "id": "nature",
        "name": "Nature Escape",
        "description": "Mild, drier weather, mountains and natural landscapes.",
        "icon": "trees",
        "recommended_months": [4, 5, 6, 7, 8, 9, 10],
        "default_month": 5,
        "season_label": "April - October",
        "filters": {
            "rainfall": "low",
            "temperature": "medium",
            "nature": "high",
            "crowd": "low",
        },
    },
    {
        "id": "cultural",
        "name": "Cultural Trip",
        "description": "Historic destinations with mild, drier weather.",
        "icon": "landmark",
        "recommended_months": list(range(1, 13)),
        "default_month": None,
        "season_label": "All year",
        "filters": {
            "rainfall": "low",
            "temperature": "medium",
            "historic": "high",
        },
    },
    {
        "id": "quiet",
        "name": "Quiet Retreat",
        "description": "Peaceful destinations with mild, drier weather.",
        "icon": "leaf",
        "recommended_months": list(range(1, 13)),
        "default_month": None,
        "season_label": "All year",
        "filters": {
            "temperature": "medium",
            "rainfall": "low",
            "crowd": "low",
        },
    },
    {
        "id": "winter",
        "name": "Winter Escape",
        "description": "Cold weather and mountain landscapes.",
        "icon": "snowflake",
        "recommended_months": [12, 1, 2],
        "default_month": 1,
        "season_label": "December - February",
        "filters": {
            "temperature": "low",
            "nature": "high",
        },
    },
    {
        "id": "balanced",
        "name": "Balanced Trip",
        "description": "A balanced combination of travel preferences.",
        "icon": "compass",
        "recommended_months": list(range(1, 13)),
        "default_month": None,
        "season_label": "All year",
        "filters": {
            "temperature": "medium",
            "rainfall": "medium",
            "coast": "medium",
            "nature": "medium",
            "historic": "medium",
            "crowd": "medium",
        },
    },
]


def get_presets():
    """Return independent copies of all travel presets."""
    return deepcopy(PRESETS)


def get_preset(preset_id):
    """Return a preset by its ID, or None if it does not exist."""
    for preset in PRESETS:
        if preset["id"] == preset_id:
            return deepcopy(preset)

    return None


def get_preset_filters(preset_id):
    """Return the filter configuration of a selected preset."""
    preset = get_preset(preset_id)

    if preset is None:
        return None

    return preset["filters"]


def is_valid_month(month):
    """Check whether a month is an integer between 1 and 12."""
    return type(month) is int and 1 <= month <= 12


def is_month_compatible(preset_id, month):
    """Check whether a month is recommended for a preset."""
    preset = get_preset(preset_id)

    if preset is None or not is_valid_month(month):
        return False

    return month in preset["recommended_months"]


def resolve_preset_month(preset_id, current_month=None):
    """Keep a compatible month or use the preset's default month."""
    preset = get_preset(preset_id)

    if preset is None:
        return None

    if is_month_compatible(preset_id, current_month):
        return current_month

    return preset["default_month"]


def get_season_status(preset_id, month):
    """Return the seasonal compatibility of a travel preference."""
    preset = get_preset(preset_id)

    if preset is None:
        return None

    if month is None:
        return "no_month"

    if not is_valid_month(month):
        return "invalid_month"

    if is_month_compatible(preset_id, month):
        return "compatible"

    return "outside_season"
