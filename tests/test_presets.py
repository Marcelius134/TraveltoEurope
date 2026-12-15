
"""Tests for predefined travel preference profiles."""

import pytest
from presets import (
    is_valid_month,
    is_month_compatible,
    resolve_preset_month,
    get_season_status,
)
from presets import get_presets, get_preset, get_preset_filters


VALID_FILTERS = {
    "temperature",
    "rainfall",
    "coast",
    "nature",
    "historic",
    "crowd",
}

VALID_LEVELS = {"low", "medium", "high"}


def test_preset_count():
    assert len(get_presets()) == 6


def test_preset_ids_are_unique():
    ids = [preset["id"] for preset in get_presets()]
    assert len(ids) == len(set(ids))


def test_preset_structure():
    required_fields = {
        "id",
        "name",
        "description",
        "icon",
        "filters",
    }

    for preset in get_presets():
        assert required_fields.issubset(preset.keys())


def test_preset_text_fields():
    for preset in get_presets():
        for field in ("id", "name", "description", "icon"):
            assert isinstance(preset[field], str)
            assert preset[field].strip()


def test_presets_have_filters():
    for preset in get_presets():
        assert isinstance(preset["filters"], dict)
        assert len(preset["filters"]) > 0


def test_valid_filter_names():
    for preset in get_presets():
        assert set(preset["filters"]).issubset(VALID_FILTERS)


def test_valid_filter_levels():
    for preset in get_presets():
        for level in preset["filters"].values():
            assert level in VALID_LEVELS


@pytest.mark.parametrize(
    "preset_id",
    ["beach", "nature", "cultural", "quiet", "winter", "balanced"],
)
def test_get_preset_by_id(preset_id):
    preset = get_preset(preset_id)

    assert preset is not None
    assert preset["id"] == preset_id


def test_unknown_preset():
    assert get_preset("unknown") is None


def test_empty_preset_id():
    assert get_preset("") is None


def test_unknown_preset_filters():
    assert get_preset_filters("unknown") is None


def test_beach_filters():
    assert get_preset_filters("beach") == {
        "temperature": "high",
        "rainfall": "low",
        "coast": "high",
    }

def test_nature_filters():
    assert get_preset_filters("nature") == {
        "temperature": "medium",
        "nature": "high",
        "crowd": "low",
        "rainfall": "low",
    }


def test_cultural_filters():
    assert get_preset_filters("cultural") == {
        "temperature": "medium",
        "historic": "high",
        "rainfall": "low",
    }
    
def test_quiet_filters():
    assert get_preset_filters("quiet") == {
        "crowd": "low",
        "temperature": "medium",
        "rainfall": "low",
    }


def test_winter_filters():
    assert get_preset_filters("winter") == {
        "temperature": "low",
        "nature": "high",
    }


def test_balanced_filters():
    filters = get_preset_filters("balanced")

    assert set(filters) == VALID_FILTERS
    assert all(level == "medium" for level in filters.values())


def test_get_presets_returns_independent_copy():
    presets = get_presets()
    presets[0]["filters"]["temperature"] = "low"

    assert get_presets()[0]["filters"]["temperature"] == "high"


def test_get_preset_returns_independent_copy():
    preset = get_preset("beach")
    preset["name"] = "Modified"

    assert get_preset("beach")["name"] == "Beach Holiday"


def test_get_preset_filters_returns_independent_copy():
    filters = get_preset_filters("beach")
    filters["temperature"] = "low"

    assert get_preset_filters("beach")["temperature"] == "high"


def test_presets_have_distinct_filter_configurations():
    configurations = [
        tuple(sorted(preset["filters"].items()))
        for preset in get_presets()
    ]

    assert len(configurations) == len(set(configurations))


# ---------- Seasonal compatibility tests ----------


def test_presets_have_seasonal_information():
    for preset in get_presets():
        assert "recommended_months" in preset
        assert "default_month" in preset
        assert "season_label" in preset


def test_recommended_months_are_valid():
    for preset in get_presets():
        assert preset["recommended_months"]
        assert all(
            is_valid_month(month)
            for month in preset["recommended_months"]
        )


def test_default_month_is_recommended():
    for preset in get_presets():
        month = preset["default_month"]

        if month is not None:
            assert month in preset["recommended_months"]


@pytest.mark.parametrize("month", range(1, 13))
def test_valid_month(month):
    assert is_valid_month(month)


@pytest.mark.parametrize(
    "month", [0, 13, -1, None, "8", 1.5, True]
)
def test_invalid_month(month):
    assert not is_valid_month(month)


@pytest.mark.parametrize("month", [12, 1, 2])
def test_winter_compatible_months(month):
    assert is_month_compatible("winter", month)


@pytest.mark.parametrize("month", [6, 7, 8])
def test_winter_incompatible_months(month):
    assert not is_month_compatible("winter", month)


@pytest.mark.parametrize("month", [6, 7, 8, 9])
def test_beach_compatible_months(month):
    assert is_month_compatible("beach", month)


def test_winter_changes_august_to_january():
    assert resolve_preset_month("winter", 8) == 1


def test_winter_preserves_february():
    assert resolve_preset_month("winter", 2) == 2


def test_beach_changes_january_to_july():
    assert resolve_preset_month("beach", 1) == 7


def test_beach_preserves_august():
    assert resolve_preset_month("beach", 8) == 8


def test_nature_uses_default_month():
    assert resolve_preset_month("nature", None) == 5


@pytest.mark.parametrize(
    "preset_id", ["cultural", "quiet", "balanced"]
)
def test_all_year_presets_preserve_month(preset_id):
    assert resolve_preset_month(preset_id, 10) == 10


def test_all_year_preset_without_month():
    assert resolve_preset_month("balanced", None) is None


def test_unknown_preset_month():
    assert resolve_preset_month("unknown", 8) is None


def test_unknown_preset_compatibility():
    assert not is_month_compatible("unknown", 8)


def test_season_status_compatible():
    assert get_season_status("winter", 12) == "compatible"


def test_season_status_outside_season():
    assert get_season_status("winter", 8) == "outside_season"


def test_season_status_no_month():
    assert get_season_status("winter", None) == "no_month"


def test_season_status_invalid_month():
    assert get_season_status("winter", 13) == "invalid_month"


def test_season_status_unknown_preset():
    assert get_season_status("unknown", 8) is None
