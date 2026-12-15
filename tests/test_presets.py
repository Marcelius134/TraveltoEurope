
"""Tests for predefined travel preference profiles."""

import pytest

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
    }


def test_cultural_filters():
    assert get_preset_filters("cultural") == {
        "temperature": "medium",
        "historic": "high",
    }


def test_quiet_filters():
    assert get_preset_filters("quiet") == {
        "crowd": "low",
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
