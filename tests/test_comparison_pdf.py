
"""Unit tests for destination comparison PDF reports."""

from io import BytesIO

import pytest
from pypdf import PdfReader

from store import Store
from presets import get_preset
from comparison_pdf import (
    generate_comparison_pdf,
    prepare_report_data,
    format_measurement,
)


@pytest.fixture(scope="module")
def store():
    return Store()


def make_pdf(store, **overrides):
    options = {
        "region_ids": ["ES61", "ITI1"],
        "filters": {"temperature": "high"},
        "month": 7,
        "threshold": 70,
        "preset_id": None,
    }

    options.update(overrides)

    return generate_comparison_pdf(
        store=store,
        **options,
    )


def read_pdf(content):
    return PdfReader(BytesIO(content))


def extract_text(content):
    reader = read_pdf(content)

    return "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )


# ---------- PDF file validation ----------

def test_pdf_returns_bytes(store):
    assert isinstance(make_pdf(store), bytes)


def test_pdf_header(store):
    assert make_pdf(store).startswith(b"%PDF-")


def test_pdf_not_empty(store):
    assert len(make_pdf(store)) > 1000


def test_pdf_is_readable(store):
    reader = read_pdf(make_pdf(store))
    assert len(reader.pages) >= 1


def test_pdf_not_encrypted(store):
    reader = read_pdf(make_pdf(store))
    assert not reader.is_encrypted


def test_pdf_metadata(store):
    reader = read_pdf(make_pdf(store))

    assert "EuropeTravel" in reader.metadata.title
    assert reader.metadata.author == "EuropeTravel"


def test_pdf_landscape_orientation(store):
    reader = read_pdf(make_pdf(store))

    for page in reader.pages:
        assert page.mediabox.width > page.mediabox.height


# ---------- Report content ----------

@pytest.mark.parametrize("expected", [
    "EuropeTravel",
    "Destination Comparison Report",
    "Andalusia",
    "Tuscany",
    "Spain",
    "Italy",
    "July",
    "70%",
    "Temperature",
    "Rainfall",
    "Sea and coast",
    "Nature",
    "Historic feel",
    "Crowds",
    "Best months",
    "Missing data",
    "Main cities",
    "Destination highlights",
    "Explore your destinations",
    "Manual filters",
])
def test_report_contains_expected_text(store, expected):
    text = extract_text(make_pdf(store))
    assert expected in text


def test_region_order(store):
    text = extract_text(make_pdf(store))

    assert text.index("Andalusia") < text.index("Tuscany")


def test_reverse_region_order(store):
    content = make_pdf(
        store,
        region_ids=["ITI1", "ES61"],
    )

    text = extract_text(content)

    assert text.index("Tuscany") < text.index("Andalusia")


def test_temperature_values(store):
    text = extract_text(make_pdf(store))

    assert "36.0" in text
    assert "32.0" in text


def test_rainfall_values(store):
    text = extract_text(make_pdf(store))

    assert "2.0 mm" in text
    assert "35.0 mm" in text


def test_special_characters(store):
    text = extract_text(make_pdf(store))

    assert "Málaga" in text
    assert "Córdoba" in text


def test_estimation_notice(store):
    text = extract_text(make_pdf(store))

    assert "estimates" in text.lower()


# ---------- Page layout ----------

def test_two_region_report_layout(store):
    reader = read_pdf(make_pdf(store))

    assert len(reader.pages) == 2

    first_page = reader.pages[0].extract_text()
    second_page = reader.pages[1].extract_text()

    assert "Detailed comparison" in first_page
    assert "Best months" in first_page
    assert "Missing data" in first_page

    assert "Explore your destinations" in second_page
    assert "Main cities" in second_page


def test_page_numbers(store):
    reader = read_pdf(make_pdf(store))

    for index, page in enumerate(reader.pages, start=1):
        assert f"Page {index}" in page.extract_text()


def test_three_regions(store):
    third_region = next(
        region
        for region in store.regions
        if region["id"] not in ["ES61", "ITI1"]
    )

    content = make_pdf(
        store,
        region_ids=[
            "ES61",
            "ITI1",
            third_region["id"],
        ],
    )

    text = extract_text(content)

    assert "Andalusia" in text
    assert "Tuscany" in text
    assert third_region["name"] in text


# ---------- Travel profiles ----------

@pytest.mark.parametrize("preset_id", [
    "beach",
    "nature",
    "cultural",
    "quiet",
    "winter",
    "balanced",
])
def test_all_travel_profiles(store, preset_id):
    preset = get_preset(preset_id)

    content = make_pdf(
        store,
        filters=preset["filters"],
        preset_id=preset_id,
    )

    text = extract_text(content)

    assert preset["name"] in text
    assert "Andalusia" in text
    assert "Tuscany" in text


def test_beach_profile_scores(store):
    preset = get_preset("beach")

    content = make_pdf(
        store,
        filters=preset["filters"],
        preset_id="beach",
    )

    text = extract_text(content)

    assert "69%" in text
    assert "79%" in text
    assert "Below threshold" in text
    assert "Match" in text


# ---------- Filters and periods ----------

def test_no_filters(store):
    content = make_pdf(
        store,
        filters={},
        month=None,
    )

    text = extract_text(content)

    assert "No filters selected" in text
    assert "N/A" in text


def test_default_summer_period(store):
    content = make_pdf(store, month=None)

    assert "Summer" in extract_text(content)


@pytest.mark.parametrize("month, name", [
    (1, "January"),
    (2, "February"),
    (3, "March"),
    (4, "April"),
    (5, "May"),
    (6, "June"),
    (7, "July"),
    (8, "August"),
    (9, "September"),
    (10, "October"),
    (11, "November"),
    (12, "December"),
])
def test_selected_month(store, month, name):
    content = make_pdf(store, month=month)

    assert f"Period: {name}" in extract_text(content)


@pytest.mark.parametrize("threshold", [
    0, 25, 50, 70, 90, 100,
])
def test_valid_thresholds(store, threshold):
    content = make_pdf(store, threshold=threshold)

    assert (
        f"Fit threshold: {threshold}%"
        in extract_text(content)
    )


# ---------- Measurement formatting ----------

@pytest.mark.parametrize("value, unit, expected", [
    (36, "°C", "36 °C"),
    (5.7, "mm", "5.7 mm"),
    (0, "mm", "0 mm"),
    (None, "mm", "Not available"),
    ("", "°C", "Not available"),
])
def test_format_measurement(value, unit, expected):
    assert format_measurement(value, unit) == expected


# ---------- Invalid requests ----------

@pytest.mark.parametrize("region_ids", [
    [],
    ["ES61"],
    ["ES61", "ES61"],
    ["ES61", "es61"],
    ["ES61", "INVALID"],
    ["ES61", "ITI1", "FR10", "DE11"],
    None,
    "ES61",
    ["ES61", None],
])
def test_invalid_region_ids(store, region_ids):
    with pytest.raises(ValueError):
        make_pdf(store, region_ids=region_ids)


@pytest.mark.parametrize("month", [
    0, 13, -1, "July", True, 7.5,
])
def test_invalid_month(store, month):
    with pytest.raises(ValueError):
        make_pdf(store, month=month)


@pytest.mark.parametrize("threshold", [
    -1, 101, "70", None, True,
    float("nan"), float("inf"),
])
def test_invalid_threshold(store, threshold):
    with pytest.raises(ValueError):
        make_pdf(store, threshold=threshold)


@pytest.mark.parametrize("preset_id", [
    "invalid", "", 123, True,
])
def test_invalid_preset(store, preset_id):
    with pytest.raises(ValueError):
        make_pdf(store, preset_id=preset_id)


def test_preset_filter_mismatch(store):
    with pytest.raises(ValueError):
        make_pdf(
            store,
            preset_id="beach",
            filters={"temperature": "low"},
        )


# ---------- Shared report data ----------

def test_report_data_order(store):
    entries = prepare_report_data(
        store=store,
        region_ids=["ES61", "ITI1"],
        filters={"temperature": "high"},
        month=7,
        threshold=70,
    )

    assert len(entries) == 2
    assert entries[0]["row"]["Region"] == "Andalusia"
    assert entries[1]["row"]["Region"] == "Tuscany"


def test_report_data_scores(store):
    entries = prepare_report_data(
        store=store,
        region_ids=["ES61", "ITI1"],
        filters={"temperature": "high"},
        month=7,
        threshold=70,
    )

    for entry in entries:
        assert entry["row"]["Match Score (%)"] == 100
        assert entry["row"]["Match Status"] == "Match"
