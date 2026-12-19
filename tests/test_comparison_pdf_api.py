
"""Integration tests for the comparison PDF API."""

from io import BytesIO

import pytest
from pypdf import PdfReader

from app import create_app
from store import Store
from presets import get_preset


ENDPOINT = "/api/compare/export/pdf"


@pytest.fixture(scope="module")
def store():
    return Store()


@pytest.fixture(scope="module")
def client(store):
    app = create_app(store)
    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


def make_payload(**overrides):
    payload = {
        "region_ids": ["ES61", "ITI1"],
        "filters": {"temperature": "high"},
        "month": 7,
        "threshold": 70,
        "preset_id": None,
    }

    payload.update(overrides)

    return payload


def export_pdf(client, **overrides):
    return client.post(
        ENDPOINT,
        json=make_payload(**overrides),
    )


def extract_text(response):
    reader = PdfReader(BytesIO(response.data))

    return "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )


# ---------- HTTP response validation ----------

def test_pdf_export_success(client):
    response = export_pdf(client)
    assert response.status_code == 200


def test_pdf_content_type(client):
    response = export_pdf(client)
    assert response.content_type == "application/pdf"


def test_pdf_attachment_filename(client):
    response = export_pdf(client)

    assert response.headers["Content-Disposition"] == (
        'attachment; filename="europe-travel-comparison.pdf"'
    )


def test_pdf_cache_control(client):
    response = export_pdf(client)
    assert response.headers["Cache-Control"] == "no-store"


def test_pdf_content_type_protection(client):
    response = export_pdf(client)

    assert response.headers[
        "X-Content-Type-Options"
    ] == "nosniff"


def test_pdf_binary_content(client):
    response = export_pdf(client)

    assert response.data.startswith(b"%PDF-")
    assert len(response.data) > 1000


def test_pdf_can_be_parsed(client):
    response = export_pdf(client)
    reader = PdfReader(BytesIO(response.data))

    assert len(reader.pages) >= 1
    assert not reader.is_encrypted


def test_pdf_two_page_layout(client):
    response = export_pdf(client)
    reader = PdfReader(BytesIO(response.data))

    assert len(reader.pages) == 2

    assert "Detailed comparison" in (
        reader.pages[0].extract_text()
    )

    assert "Explore your destinations" in (
        reader.pages[1].extract_text()
    )


# ---------- Report content ----------

@pytest.mark.parametrize("expected", [
    "EuropeTravel",
    "Andalusia",
    "Tuscany",
    "Spain",
    "Italy",
    "July",
    "Temperature",
    "Rainfall",
    "Best months",
    "Main cities",
    "Málaga",
    "Córdoba",
])
def test_pdf_report_content(client, expected):
    response = export_pdf(client)

    assert response.status_code == 200
    assert expected in extract_text(response)


def test_region_order(client):
    response = export_pdf(
        client,
        region_ids=["ITI1", "ES61"],
    )

    text = extract_text(response)

    assert text.index("Tuscany") < text.index("Andalusia")


def test_three_region_export(client, store):
    third_region = next(
        region
        for region in store.regions
        if region["id"] not in ["ES61", "ITI1"]
    )

    response = export_pdf(
        client,
        region_ids=[
            "ES61",
            "ITI1",
            third_region["id"],
        ],
    )

    assert response.status_code == 200

    text = extract_text(response)

    assert "Andalusia" in text
    assert "Tuscany" in text
    assert third_region["name"] in text


def test_no_filters(client):
    response = export_pdf(
        client,
        filters={},
        month=None,
    )

    assert response.status_code == 200

    text = extract_text(response)

    assert "No filters selected" in text
    assert "N/A" in text


def test_default_threshold(client):
    payload = make_payload()
    payload.pop("threshold")

    response = client.post(ENDPOINT, json=payload)

    assert response.status_code == 200
    assert "Fit threshold: 70%" in extract_text(response)


def test_default_period(client):
    response = export_pdf(client, month=None)

    assert response.status_code == 200
    assert "Summer" in extract_text(response)


# ---------- Travel profiles ----------

@pytest.mark.parametrize("preset_id", [
    "beach",
    "nature",
    "cultural",
    "quiet",
    "winter",
    "balanced",
])
@pytest.mark.parametrize("month", [1, 7])
def test_travel_profile_export(client, preset_id, month):
    preset = get_preset(preset_id)

    response = export_pdf(
        client,
        filters=preset["filters"],
        preset_id=preset_id,
        month=month,
    )

    assert response.status_code == 200

    text = extract_text(response)

    assert preset["name"] in text
    assert "Andalusia" in text
    assert "Tuscany" in text


def test_beach_profile_scores(client):
    preset = get_preset("beach")

    response = export_pdf(
        client,
        filters=preset["filters"],
        preset_id="beach",
    )

    text = extract_text(response)

    assert "69%" in text
    assert "79%" in text
    assert "Below threshold" in text
    assert "Match" in text


# ---------- Missing climate data ----------

def test_missing_climate_data(client, store):
    region = next(
        region
        for region in store.regions
        if not region.get("climate")
        and region["id"] != "ES61"
    )

    response = export_pdf(
        client,
        region_ids=["ES61", region["id"]],
    )

    assert response.status_code == 200

    text = extract_text(response)

    assert "Not available" in text
    assert "N/A" in text
    assert "Missing data" in text


# ---------- Matching consistency ----------

@pytest.mark.parametrize("month", [1, 4, 7, 10, 12])
def test_manual_matching_consistency(client, month):
    payload = make_payload(month=month)

    match_response = client.post(
        "/api/match",
        json={
            "filters": payload["filters"],
            "month": month,
        },
    )

    assert match_response.status_code == 200

    results = {
        result["id"]: result
        for result in match_response.get_json()["results"]
    }

    pdf_response = client.post(
        ENDPOINT,
        json=payload,
    )

    assert pdf_response.status_code == 200

    text = extract_text(pdf_response)

    for region_id in payload["region_ids"]:
        score = results[region_id]["score"]

        expected = (
            "N/A" if score is None else f"{score}%"
        )

        assert expected in text


@pytest.mark.parametrize("preset_id", [
    "beach",
    "nature",
    "cultural",
    "quiet",
    "winter",
    "balanced",
])
def test_preset_matching_consistency(client, preset_id):
    preset = get_preset(preset_id)

    payload = make_payload(
        filters=preset["filters"],
        preset_id=preset_id,
    )

    match_response = client.post(
        "/api/match",
        json={
            "filters": payload["filters"],
            "month": payload["month"],
            "preset_id": preset_id,
        },
    )

    assert match_response.status_code == 200

    results = {
        result["id"]: result
        for result in match_response.get_json()["results"]
    }

    pdf_response = client.post(
        ENDPOINT,
        json=payload,
    )

    assert pdf_response.status_code == 200

    text = extract_text(pdf_response)

    for region_id in payload["region_ids"]:
        score = results[region_id]["score"]

        expected = (
            "N/A" if score is None else f"{score}%"
        )

        assert expected in text


# ---------- Invalid requests ----------

@pytest.mark.parametrize("overrides", [
    {"region_ids": []},
    {"region_ids": ["ES61"]},
    {"region_ids": ["ES61", "ES61"]},
    {"region_ids": ["ES61", "es61"]},
    {"region_ids": ["ES61", "INVALID"]},
    {"region_ids": None},
    {"region_ids": "ES61"},
    {"region_ids": ["ES61", None]},
    {"region_ids": ["ES61", "ITI1", "FR10", "DE11"]},
    {"month": 0},
    {"month": 13},
    {"month": -1},
    {"month": True},
    {"month": "July"},
    {"month": 7.5},
    {"threshold": -1},
    {"threshold": 101},
    {"threshold": "70"},
    {"threshold": None},
    {"threshold": True},
    {"preset_id": "invalid"},
    {"preset_id": ""},
    {"preset_id": 123},
    {"preset_id": True},
    {"preset_id": "beach"},
    {"filters": []},
    {"filters": {"unknown": "high"}},
    {"filters": {"temperature": "invalid"}},
    {"filters": {"temperature": []}},
])
def test_invalid_requests(client, overrides):
    response = export_pdf(client, **overrides)

    assert response.status_code == 400
    assert response.is_json
    assert "error" in response.get_json()


@pytest.mark.parametrize("body", [
    "",
    "null",
    "[]",
    '"invalid"',
    "123",
    "{invalid json}",
])
def test_invalid_json_body(client, body):
    response = client.post(
        ENDPOINT,
        data=body,
        content_type="application/json",
    )

    assert response.status_code == 400
    assert response.is_json


def test_get_method_not_allowed(client):
    response = client.get(ENDPOINT)
    assert response.status_code == 405


# ---------- Existing CSV compatibility ----------

def test_csv_endpoint_still_works(client):
    response = client.post(
        "/api/compare/export",
        json=make_payload(),
    )

    assert response.status_code == 200
    assert response.content_type.startswith("text/csv")
