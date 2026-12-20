"""Tests for profile-specific destination matching."""

import pytest
import matcher

from presets import get_presets

from preset_matcher import (
    PRESET_RULES,
    check_eligibility,
    score_preset_region,
    score_preset_all,
    score_preset_by_month,
    winter_temperature_score,
    beach_temperature_score,
)


def make_region(
    region_id="TEST",
    temperature=20,
    rainfall=30,
    coast=0.9,
    nature=0.9,
    historic=0.9,
    crowd=0.1,
):
    """Create an independent region for algorithm tests."""

    return {
        "id": region_id,
        "name": region_id,
        "country_name": "Test Country",
        "climate": {
            "temp_max_c": [temperature] * 12,
            "precip_mm": [rainfall] * 12,
        },
        "features": {
            "coast": coast,
            "nature": nature,
            "historic": historic,
            "crowd": crowd,
        },
    }


# ---------- Configuration ----------

def test_all_presets_have_rules():
    for preset in get_presets():
        assert preset["id"] in PRESET_RULES


@pytest.mark.parametrize(
    "preset_id", list(PRESET_RULES)
)
def test_weights_sum_to_one(preset_id):
    weights = PRESET_RULES[preset_id]["weights"]

    assert sum(weights.values()) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "preset", get_presets()
)
def test_weights_match_preset_filters(preset):
    rules = PRESET_RULES[preset["id"]]

    assert set(rules["weights"]) == set(preset["filters"])


# ---------- Winter Escape ----------

def test_winter_rejects_warm_destination():
    region = make_region(temperature=15)

    result = score_preset_region(region, "winter", 1)

    assert result["score"] == 0
    assert result["eligible"] is False


def test_winter_accepts_cold_destination():
    region = make_region(temperature=0)

    result = score_preset_region(region, "winter", 1)

    assert result["eligible"] is True
    assert result["score"] == 100


def test_winter_rejects_low_nature():
    region = make_region(
        temperature=0,
        nature=0.2,
    )

    result = score_preset_region(region, "winter", 1)

    assert result["eligible"] is False
    assert result["score"] == 0


def test_winter_temperature_boundary():
    region = make_region(temperature=10)

    result = score_preset_region(region, "winter", 1)

    assert result["eligible"] is True


def test_winter_above_temperature_boundary():
    region = make_region(temperature=10.1)

    result = score_preset_region(region, "winter", 1)

    assert result["eligible"] is False


def test_winter_prefers_colder_destination():
    cold = make_region("COLD", temperature=0)
    mild = make_region("MILD", temperature=8)

    results = score_preset_all(
        [mild, cold], "winter", 1
    )

    assert results[0]["id"] == "COLD"


# ---------- Beach Holiday ----------

def test_beach_accepts_warm_coastal_destination():
    region = make_region(temperature=28, rainfall=0)

    result = score_preset_region(region, "beach", 7)

    assert result["eligible"] is True
    assert result["score"] == 100


def test_beach_rejects_cold_destination():
    region = make_region(temperature=15)

    result = score_preset_region(region, "beach", 7)

    assert result["eligible"] is False
    assert result["score"] == 0


def test_beach_rejects_inland_destination():
    region = make_region(
        temperature=30,
        coast=0.1,
    )

    result = score_preset_region(region, "beach", 7)

    assert result["eligible"] is False
    assert result["score"] == 0


def test_beach_temperature_boundary():
    region = make_region(temperature=24)

    result = score_preset_region(region, "beach", 7)

    assert result["eligible"] is True


def test_beach_below_temperature_boundary():
    region = make_region(temperature=23.9)

    result = score_preset_region(region, "beach", 7)

    assert result["eligible"] is False


# ---------- Other travel profiles ----------

def test_nature_requires_high_nature():
    region = make_region(nature=0.2)

    result = score_preset_region(region, "nature", 5)

    assert result["eligible"] is False
    assert result["score"] == 0


def test_nature_accepts_high_nature():
    region = make_region(nature=0.9)

    result = score_preset_region(region, "nature", 5)

    assert result["eligible"] is True


def test_cultural_requires_high_historic_value():
    region = make_region(historic=0.2)

    result = score_preset_region(region, "cultural", 5)

    assert result["eligible"] is False
    assert result["score"] == 0


def test_cultural_accepts_historic_destination():
    region = make_region(historic=0.9)

    result = score_preset_region(region, "cultural", 5)

    assert result["eligible"] is True


def test_quiet_rejects_crowded_destination():
    region = make_region(crowd=0.9)

    result = score_preset_region(region, "quiet", 5)

    assert result["eligible"] is False
    assert result["score"] == 0


def test_quiet_accepts_peaceful_destination():
    region = make_region(crowd=0.1, rainfall=0)

    result = score_preset_region(region, "quiet", 5)

    assert result["eligible"] is True
    assert result["score"] == 100


def test_balanced_ideal_conditions_match_original_algorithm():
    region = make_region(
        temperature=22,
        rainfall=60,
        coast=0.5,
        nature=0.5,
        historic=0.5,
        crowd=0.5,
    )

    filters = {
        name: "medium"
        for name in matcher.FILTERS
    }

    original = matcher.score_region(
        region, filters, 5
    )

    updated = score_preset_region(
        region, "balanced", 5
    )

    assert updated["score"] == original["score"]


# ---------- Missing data ----------

def test_missing_climate_is_unknown():
    region = make_region()
    region["climate"] = None

    result = score_preset_region(region, "winter", 1)

    assert result["score"] is None
    assert result["eligible"] is None
    assert "temperature" in result["missing"]


def test_missing_required_feature_is_unknown():
    region = make_region(temperature=0)
    region["features"]["nature"] = None

    result = score_preset_region(region, "winter", 1)

    assert result["score"] is None
    assert result["eligible"] is None


def test_missing_supporting_feature():
    region = make_region(temperature=30)
    region["features"]["coast"] = 0.9
    region["climate"] = None

    result = score_preset_region(region, "beach", 7)

    assert result["score"] is None


def test_known_incompatibility_with_missing_data():
    region = make_region(temperature=15)
    region["features"]["nature"] = None

    result = score_preset_region(region, "winter", 1)

    assert result["score"] == 0
    assert result["eligible"] is False


# ---------- Ranking ----------

def test_eligible_destination_ranks_first():
    suitable = make_region("GOOD", temperature=0)
    unsuitable = make_region("BAD", temperature=25)

    results = score_preset_all(
        [unsuitable, suitable], "winter", 1
    )

    assert results[0]["id"] == "GOOD"


def test_unknown_destinations_rank_last():
    known = make_region("KNOWN", temperature=0)
    unknown = make_region("UNKNOWN")
    unknown["climate"] = None

    results = score_preset_all(
        [unknown, known], "winter", 1
    )

    assert results[-1]["id"] == "UNKNOWN"
    assert results[-1]["score"] is None


def test_ranking_removes_internal_depth():
    region = make_region(temperature=0)

    results = score_preset_all(
        [region], "winter", 1
    )

    assert "_depth" not in results[0]


def test_empty_region_list():
    assert score_preset_all([], "winter", 1) == []


# ---------- Monthly matching ----------

def test_monthly_scores_have_twelve_values():
    region = make_region(temperature=0)

    scores = score_preset_by_month(region, "winter")

    assert len(scores) == 12


def test_monthly_winter_and_summer_difference():
    region = make_region()

    region["climate"]["temp_max_c"] = [
        0, 2, 8, 15, 20, 25,
        30, 29, 23, 15, 8, 2,
    ]

    scores = score_preset_by_month(region, "winter")

    assert scores[0] == 100
    assert scores[6] == 0


# ---------- Validation ----------

def test_unknown_preset_raises_error():
    region = make_region()

    with pytest.raises(matcher.FilterError):
        score_preset_region(region, "unknown", 1)


@pytest.mark.parametrize(
    "month", [0, 13, -1, True, "January"]
)
def test_invalid_month_raises_error(month):
    region = make_region()

    with pytest.raises(matcher.FilterError):
        score_preset_region(region, "winter", month)


@pytest.mark.parametrize(
    "temperature", [-30, 0, 10, 20, 50]
)
def test_winter_temperature_score_range(temperature):
    score = winter_temperature_score(temperature)

    assert 0 <= score <= 100


@pytest.mark.parametrize(
    "temperature", [-30, 0, 24, 30, 50]
)
def test_beach_temperature_score_range(temperature):
    score = beach_temperature_score(temperature)

    assert 0 <= score <= 100


@pytest.mark.parametrize(
    "preset_id", list(PRESET_RULES)
)
def test_profile_score_range(preset_id):
    region = make_region()

    result = score_preset_region(
        region, preset_id, 7
    )

    assert 0 <= result["score"] <= 100


@pytest.mark.parametrize("preset_id", ["beach", "nature", "cultural", "quiet", "balanced"])
def test_monthly_weather_changes_score(preset_id):
    region = make_region(temperature=28 if preset_id == "beach" else 20,
                         coast=0.5 if preset_id == "balanced" else 0.9,
                         nature=0.5 if preset_id == "balanced" else 0.9,
                         historic=0.5 if preset_id == "balanced" else 0.9,
                         crowd=0.5 if preset_id == "balanced" else 0.1)
    region["climate"]["temp_max_c"][0] = 0
    assert score_preset_region(region, preset_id, 7)["score"] > score_preset_region(region, preset_id, 1)["score"]


def test_beach_penalizes_excessive_heat():
    assert beach_temperature_score(28) > beach_temperature_score(38)
    assert beach_temperature_score(28) > beach_temperature_score(24)


@pytest.mark.parametrize("preset_id", ["beach", "nature", "cultural", "quiet"])
def test_drier_weather_improves_score(preset_id):
    dry = make_region(temperature=28 if preset_id == "beach" else 20, rainfall=10)
    wet = make_region(temperature=28 if preset_id == "beach" else 20, rainfall=100)
    assert score_preset_region(dry, preset_id, 7)["score"] > score_preset_region(wet, preset_id, 7)["score"]


def test_quiet_missing_climate_not_invented():
    region = make_region(crowd=0.1)
    region["climate"] = None
    result = score_preset_region(region, "quiet", 5)
    assert result["score"] is None
    assert set(result["missing"]) == {"temperature", "rainfall"}


def test_quiet_crowd_requirement_still_applies():
    region = make_region(crowd=0.9, rainfall=0)
    assert score_preset_region(region, "quiet", 5)["eligible"] is False
