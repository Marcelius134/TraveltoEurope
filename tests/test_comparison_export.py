
"""Tests for CSV comparison export."""

import csv
import io

import pytest

from store import Store
from presets import get_preset

from comparison_export import (
    CSV_HEADERS,
    safe_csv_value,
    format_number,
    validate_threshold,
    validate_region_ids,
    get_period_name,
    get_match_status,
    generate_comparison_csv,
)


@pytest.fixture(scope="module")
def store():
    return Store()


def parse_csv(content):
    return list(
        csv.DictReader(
            io.StringIO(content.lstrip("\ufeff"))
        )
    )


def export_csv(store, **kwargs):
    options = {
        "store": store,
        "region_ids": ["ES61", "ITI1"],
        "filters": {"temperature": "high"},
        "month": 7,
        "threshold": 70,
    }

    options.update(kwargs)

    return generate_comparison_csv(**options)


# ---------- CSV safety ----------

@pytest.mark.parametrize(
    "value",
    ["=1+1", "+123", "-123", "@SUM(A1)", "  =1+1",
     "\tvalue", "\rvalue", "\nvalue"],
)
def test_formula_injection_protection(value):
    assert safe_csv_value(value) == "'" + value


@pytest.mark.parametrize(
    "value",
    ["Málaga", "Türkiye", "München", "Normal text",
     100, -5, 12.5],
)
def test_safe_values_are_preserved(value):
    assert safe_csv_value(value) == value


def test_none_value_is_empty():
    assert safe_csv_value(None) == ""


def test_missing_number_is_empty():
    assert format_number(None) == ""


def test_number_rounding():
    assert format_number(12.345) == 12.3


# ---------- Threshold validation ----------

@pytest.mark.parametrize(
    "threshold", [0, 50, 70, 85.5, 100]
)
def test_valid_thresholds(threshold):
    assert validate_threshold(threshold) == threshold


@pytest.mark.parametrize(
    "threshold",
    [-1, 101, "70", None, True, [], {},
     float("nan"), float("inf")],
)
def test_invalid_thresholds(threshold):
    with pytest.raises(ValueError):
        validate_threshold(threshold)


# ---------- Region validation ----------

def test_two_regions_are_valid():
    assert validate_region_ids(
        ["ES61", "ITI1"]
    ) == ["ES61", "ITI1"]


def test_three_regions_are_valid():
    assert validate_region_ids(
        ["ES61", "ITI1", "ITI4"]
    ) == ["ES61", "ITI1", "ITI4"]


def test_region_ids_are_normalized():
    assert validate_region_ids(
        [" es61 ", "iti1"]
    ) == ["ES61", "ITI1"]


@pytest.mark.parametrize(
    "region_ids",
    [
        [],
        ["ES61"],
        ["ES61", "ITI1", "ITI4", "AL01"],
        ["ES61", "ES61"],
        ["ES61", "es61"],
        ["ES61", ""],
        ["ES61", None],
        ["ES61", 123],
        "ES61",
        None,
    ],
)
def test_invalid_region_ids(region_ids):
    with pytest.raises(ValueError):
        validate_region_ids(region_ids)


# ---------- Period formatting ----------

def test_default_period():
    assert get_period_name(None) == "Summer (June-August)"


@pytest.mark.parametrize(
    "month, expected",
    [(1, "January"), (7, "July"), (12, "December")],
)
def test_month_names(month, expected):
    assert get_period_name(month) == expected


# ---------- Match status ----------

@pytest.mark.parametrize(
    "result, filters, threshold, expected",
    [
        (
            {"score": 90},
            {"coast": "high"},
            70,
            "Match",
        ),
        (
            {"score": 50},
            {"coast": "high"},
            70,
            "Below threshold",
        ),
        (
            {"score": None},
            {"temperature": "high"},
            70,
            "Unknown",
        ),
        (
            {"score": 0, "eligible": False},
            {"temperature": "low"},
            0,
            "Not eligible",
        ),
        (
            {"score": None},
            {},
            70,
            "No filters selected",
        ),
    ],
)
def test_match_status(result, filters, threshold, expected):
    assert get_match_status(
        result, filters, threshold
    ) == expected


# ---------- CSV structure ----------

def test_csv_has_utf8_bom(store):
    assert export_csv(store).startswith("\ufeff")


def test_csv_headers(store):
    rows = parse_csv(export_csv(store))

    assert list(rows[0].keys()) == CSV_HEADERS


def test_csv_contains_two_regions(store):
    rows = parse_csv(export_csv(store))

    assert len(rows) == 2


def test_csv_contains_three_regions(store):
    rows = parse_csv(
        export_csv(
            store,
            region_ids=["ES61", "ITI1", "ITI4"],
        )
    )

    assert len(rows) == 3


def test_csv_preserves_region_order(store):
    rows = parse_csv(
        export_csv(
            store,
            region_ids=["ITI1", "ES61"],
        )
    )

    assert [row["Region ID"] for row in rows] == [
        "ITI1", "ES61"
    ]


def test_csv_region_names(store):
    rows = parse_csv(export_csv(store))

    assert rows[0]["Region"] == "Andalusia"
    assert rows[1]["Region"] == "Tuscany"


def test_csv_country_names(store):
    rows = parse_csv(export_csv(store))

    assert rows[0]["Country"] == "Spain"
    assert rows[1]["Country"] == "Italy"


def test_csv_selected_month(store):
    rows = parse_csv(export_csv(store))

    assert all(
        row["Selected Period"] == "July"
        for row in rows
    )


def test_csv_default_period(store):
    rows = parse_csv(
        export_csv(store, month=None)
    )

    assert all(
        row["Selected Period"] == "Summer (June-August)"
        for row in rows
    )


def test_csv_threshold(store):
    rows = parse_csv(
        export_csv(store, threshold=85)
    )

    assert all(
        row["Fit Threshold (%)"] == "85"
        for row in rows
    )


def test_csv_manual_profile(store):
    rows = parse_csv(export_csv(store))

    assert all(
        row["Travel Profile"] == "Manual filters"
        for row in rows
    )


def test_csv_manual_match_score(store):
    rows = parse_csv(export_csv(store))

    assert rows[0]["Match Score (%)"] == "100"
    assert rows[1]["Match Score (%)"] == "100"


def test_csv_temperature(store):
    rows = parse_csv(export_csv(store))

    assert float(rows[0]["Temperature (C)"]) == 36
    assert float(rows[1]["Temperature (C)"]) == 32


def test_csv_rainfall(store):
    rows = parse_csv(export_csv(store))

    assert float(rows[0]["Rainfall (mm)"]) == 2
    assert float(rows[1]["Rainfall (mm)"]) == 35


def test_csv_unicode_characters(store):
    content = export_csv(store)

    assert "Málaga" in content
    assert "Córdoba" in content


def test_csv_city_names(store):
    rows = parse_csv(export_csv(store))

    assert "Seville" in rows[0]["Main Cities"]
    assert "Florence" in rows[1]["Main Cities"]


def test_csv_summary(store):
    rows = parse_csv(export_csv(store))

    assert all(row["Summary"] for row in rows)


def test_csv_best_months(store):
    rows = parse_csv(export_csv(store))

    assert "July" in rows[0]["Best Months"]
    assert "July" in rows[1]["Best Months"]


def test_csv_without_filters(store):
    rows = parse_csv(
        export_csv(store, filters={})
    )

    for row in rows:
        assert row["Match Score (%)"] == ""
        assert row["Match Status"] == "No filters selected"
        assert row["Best Months"] == "Not applicable"


def test_csv_nonseasonal_filters(store):
    rows = parse_csv(
        export_csv(
            store,
            filters={"coast": "high"},
        )
    )

    assert all(
        row["Best Months"] == "Not applicable"
        for row in rows
    )


# ---------- Travel preset compatibility ----------

@pytest.mark.parametrize(
    "preset_id",
    ["beach", "nature", "cultural",
     "quiet", "winter", "balanced"],
)
def test_csv_supports_all_presets(store, preset_id):
    preset = get_preset(preset_id)

    rows = parse_csv(
        export_csv(
            store,
            filters=preset["filters"],
            preset_id=preset_id,
        )
    )

    assert len(rows) == 2

    assert all(
        row["Travel Profile"] == preset["name"]
        for row in rows
    )


def test_csv_winter_profile(store):
    preset = get_preset("winter")

    rows = parse_csv(
        export_csv(
            store,
            filters=preset["filters"],
            preset_id="winter",
            month=7,
        )
    )

    assert rows[0]["Match Score (%)"] == "0"
    assert rows[0]["Match Status"] == "Not eligible"


def test_csv_profile_threshold_zero(store):
    preset = get_preset("winter")

    rows = parse_csv(
        export_csv(
            store,
            filters=preset["filters"],
            preset_id="winter",
            month=7,
            threshold=0,
        )
    )

    assert rows[0]["Match Status"] == "Not eligible"


# ---------- Missing data ----------

def test_csv_missing_climate(store):
    region = next(
        region for region in store.regions
        if not region.get("climate")
    )

    rows = parse_csv(
        export_csv(
            store,
            region_ids=[region["id"], "ES61"],
        )
    )

    assert rows[0]["Temperature (C)"] == ""
    assert rows[0]["Rainfall (mm)"] == ""
    assert rows[0]["Match Score (%)"] == ""
    assert rows[0]["Match Status"] == "Unknown"
    assert "temperature" in rows[0]["Missing Data"]


# ---------- Invalid export requests ----------

def test_csv_unknown_region(store):
    with pytest.raises(ValueError, match="Unknown region"):
        export_csv(
            store,
            region_ids=["ES61", "ZZ99"],
        )


def test_csv_unknown_preset(store):
    with pytest.raises(ValueError):
        export_csv(
            store,
            preset_id="unknown",
        )


def test_csv_invalid_preset_type(store):
    with pytest.raises(ValueError):
        export_csv(
            store,
            preset_id=123,
        )


def test_csv_preset_filter_mismatch(store):
    with pytest.raises(ValueError):
        export_csv(
            store,
            preset_id="winter",
            filters={"temperature": "high"},
        )


def test_csv_invalid_month(store):
    with pytest.raises(ValueError):
        export_csv(store, month=13)


def test_csv_invalid_filter(store):
    with pytest.raises(ValueError):
        export_csv(
            store,
            filters={"budget": "low"},
        )
