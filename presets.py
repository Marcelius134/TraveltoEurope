
"""Predefined travel preference profiles for EuropeTravel."""

from copy import deepcopy


PRESETS = [
    {
        "id": "beach",
        "name": "Beach Holiday",
        "description": "Warm weather, low rainfall and coastal destinations.",
        "icon": "umbrella",
        "filters": {
            "temperature": "high",
            "rainfall": "low",
            "coast": "high",
        },
    },
    {
        "id": "nature",
        "name": "Nature Escape",
        "description": "Mild weather, mountains and natural landscapes.",
        "icon": "trees",
        "filters": {
            "temperature": "medium",
            "nature": "high",
            "crowd": "low",
        },
    },
    {
        "id": "cultural",
        "name": "Cultural Trip",
        "description": "Historic destinations with mild temperatures.",
        "icon": "landmark",
        "filters": {
            "temperature": "medium",
            "historic": "high",
        },
    },
    {
        "id": "quiet",
        "name": "Quiet Retreat",
        "description": "Peaceful destinations away from busy towns.",
        "icon": "leaf",
        "filters": {
            "crowd": "low",
        },
    },
    {
        "id": "winter",
        "name": "Winter Escape",
        "description": "Cold weather and mountain landscapes.",
        "icon": "snowflake",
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
