"""The comparison report (CSV and PDF) with the distance and country limits."""
import csv
import io

import pytest
from pypdf import PdfReader

from app import create_app
from comparison_export import CSV_HEADERS, OUTSIDE_STATUS, generate_comparison_csv
from comparison_pdf import generate_comparison_pdf
from presets import get_preset
from store import Store

# Apulia (Italy), Crete (Greece), Andalusia (Spain)
REGIONS = ["ITF4", "EL43", "ES61"]


@pytest.fixture(scope="module")
def store():
    return Store()


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config.update(TESTING=True)
    return app.test_client()


def csv_rows(text):
    return list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))


def pdf_text(content):
    return "".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


# ---------- CSV ----------

def test_without_limits_the_columns_stay_as_they_were(store):
    rows = csv_rows(generate_comparison_csv(store, REGIONS, {"coast": "high"}, 7))
    assert list(rows[0].keys()) == CSV_HEADERS


def test_an_origin_adds_a_distance_column_after_the_status(store):
    rows = csv_rows(generate_comparison_csv(store, REGIONS, {"coast": "high"}, 7, origin="istanbul"))
    keys = list(rows[0].keys())
    assert keys[keys.index("Match Status") + 1] == "Distance (km)"
    assert "Limits" not in keys  # an origin alone limits nothing
    distances = {row["Region ID"]: int(row["Distance (km)"]) for row in rows}
    assert distances["EL43"] < distances["ITF4"] < distances["ES61"]


def test_a_distance_limit_marks_far_regions_outside(store):
    rows = csv_rows(generate_comparison_csv(store, REGIONS, {"coast": "high"}, 7, origin="istanbul", max_km=1500))
    by_id = {row["Region ID"]: row for row in rows}
    assert by_id["ES61"]["Limits"] == "Outside: distance"
    assert by_id["ES61"]["Match Status"] == OUTSIDE_STATUS
    assert by_id["EL43"]["Limits"] == "Inside"
    assert by_id["EL43"]["Match Status"] != OUTSIDE_STATUS


def test_a_country_limit_without_an_origin(store):
    rows = csv_rows(generate_comparison_csv(store, REGIONS, {"coast": "high"}, 7, countries=["IT"]))
    by_id = {row["Region ID"]: row for row in rows}
    assert "Distance (km)" not in rows[0]
    assert by_id["ITF4"]["Limits"] == "Inside"
    assert by_id["EL43"]["Limits"] == "Outside: country"


def test_outside_for_two_reasons(store):
    rows = csv_rows(generate_comparison_csv(store, ["ES61"] + REGIONS[:1], {}, None, origin="istanbul", max_km=1000, countries=["IT"]))
    assert {row["Region ID"]: row["Limits"] for row in rows}["ES61"] == "Outside: distance, country"


def test_limits_never_change_the_score(store):
    plain = {r["Region ID"]: r["Match Score (%)"] for r in csv_rows(generate_comparison_csv(store, REGIONS, {"coast": "high"}, 7))}
    limited = {r["Region ID"]: r["Match Score (%)"] for r in csv_rows(
        generate_comparison_csv(store, REGIONS, {"coast": "high"}, 7, origin="istanbul", max_km=500, countries=["EL"]))}
    assert plain == limited


def test_limits_work_with_a_travel_profile(store):
    beach = get_preset("beach")
    rows = csv_rows(generate_comparison_csv(store, REGIONS, beach["filters"], 7, preset_id="beach", origin="ankara", max_km=1500))
    assert all(row["Travel Profile"] == beach["name"] for row in rows)
    assert {row["Region ID"]: row["Limits"] for row in rows}["ES61"] == "Outside: distance"


@pytest.mark.parametrize(
    "limits",
    [
        {"origin": "paris"},
        {"max_km": 1000},
        {"origin": "istanbul", "max_km": 10},
        {"origin": "istanbul", "max_km": "far"},
        {"countries": "IT"},
        {"countries": ["ZZ"]},
    ],
)
def test_bad_limits_are_rejected(store, limits):
    with pytest.raises(ValueError):
        generate_comparison_csv(store, REGIONS, {"coast": "high"}, 7, **limits)
    with pytest.raises(ValueError):
        generate_comparison_pdf(store, REGIONS, {"coast": "high"}, 7, **limits)


# ---------- PDF ----------

def test_the_pdf_shows_distances_and_the_limits(store):
    text = pdf_text(generate_comparison_pdf(store, REGIONS, {"coast": "high"}, 7, origin="istanbul", max_km=1500, countries=["IT", "EL"]))
    assert "Limits: Up to 1,500 km from Istanbul | Countries: Greece, Italy" in text
    assert "Distance" in text and "Your limits" in text
    assert OUTSIDE_STATUS in text


def test_the_pdf_without_limits_has_no_limit_rows(store):
    text = pdf_text(generate_comparison_pdf(store, REGIONS, {"coast": "high"}, 7))
    assert "Your limits" not in text and "Limits:" not in text and OUTSIDE_STATUS not in text


# ---------- API ----------

def body(**extra):
    payload = {"region_ids": REGIONS, "filters": {"coast": "high"}, "month": 7, "threshold": 70, "preset_id": None}
    payload.update(extra)
    return payload


def test_the_csv_endpoint_takes_the_limits(client):
    response = client.post("/api/compare/export", json=body(origin="istanbul", max_km=1500))
    assert response.status_code == 200
    rows = csv_rows(response.get_data(as_text=True))
    assert {row["Region ID"]: row["Limits"] for row in rows}["ES61"] == "Outside: distance"


def test_the_pdf_endpoint_takes_the_limits(client):
    response = client.post("/api/compare/export/pdf", json=body(countries=["ES"]))
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert "Countries: Spain" in pdf_text(response.get_data())


@pytest.mark.parametrize("url", ["/api/compare/export", "/api/compare/export/pdf"])
def test_bad_limits_give_a_400_with_a_message(client, url):
    response = client.post(url, json=body(origin="paris", max_km=1000))
    assert response.status_code == 400
    assert "paris" in response.get_json()["error"]
