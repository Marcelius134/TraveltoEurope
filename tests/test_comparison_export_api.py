
"""Integration tests for the comparison CSV export API."""

import csv
import io

import pytest

from app import create_app
from presets import get_preset
from store import Store


ENDPOINT = "/api/compare/export"


@pytest.fixture(scope="module")
def client():
    app = create_app(Store())
    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


def make_payload(**kwargs):
    payload = {
        "region_ids": ["ES61", "ITI1"],
        "filters": {"temperature": "high"},
        "month": 7,
        "threshold": 70,
        "preset_id": None,
    }

    payload.update(kwargs)

    return payload


def export(client, **kwargs):
    return client.post(
        ENDPOINT,
        json=make_payload(**kwargs),
    )


def parse_response(response):
    return list(
        csv.DictReader(
            io.StringIO(
                response.data.decode("utf-8-sig")
            )
        )
    )


# ---------- Successful requests ----------

def test_export_success(client):
    response = export(client)

    assert response.status_code == 200


def test_export_content_type(client):
    response = export(client)

    assert response.mimetype == "text/csv"
    assert "charset=utf-8" in response.content_type


def test_export_download_filename(client):
    response = export(client)

    disposition = response.headers[
        "Content-Disposition"
    ]

    assert "attachment" in disposition
    assert "europe-travel-comparison.csv" in disposition


def test_export_utf8_bom(client):
    response = export(client)

    assert response.data.startswith(
        b"\xef\xbb\xbf"
    )


def test_export_cache_control(client):
    response = export(client)

    assert response.headers["Cache-Control"] == "no-store"


def test_export_nosniff_header(client):
    response = export(client)

    assert response.headers[
        "X-Content-Type-Options"
    ] == "nosniff"


def test_export_two_regions(client):
    rows = parse_response(export(client))

    assert len(rows) == 2


def test_export_three_regions(client):
    response = export(
        client,
        region_ids=["ES61", "ITI1", "ITI4"],
    )

    assert response.status_code == 200
    assert len(parse_response(response)) == 3


def test_export_preserves_order(client):
    rows = parse_response(
        export(
            client,
            region_ids=["ITI1", "ES61"],
        )
    )

    assert [row["Region ID"] for row in rows] == [
        "ITI1", "ES61"
    ]


def test_export_normalized_region_ids(client):
    rows = parse_response(
        export(
            client,
            region_ids=[" es61 ", "iti1"],
        )
    )

    assert rows[0]["Region ID"] == "ES61"
    assert rows[1]["Region ID"] == "ITI1"


def test_export_unicode(client):
    response = export(client)

    content = response.data.decode("utf-8-sig")

    assert "Málaga" in content
    assert "Córdoba" in content


def test_export_without_filters(client):
    rows = parse_response(
        export(client, filters={})
    )

    assert all(
        row["Match Status"] == "No filters selected"
        for row in rows
    )


def test_export_default_threshold(client):
    payload = make_payload()
    del payload["threshold"]

    response = client.post(
        ENDPOINT,
        json=payload,
    )

    rows = parse_response(response)

    assert response.status_code == 200
    assert rows[0]["Fit Threshold (%)"] == "70"


def test_export_default_period(client):
    rows = parse_response(
        export(client, month=None)
    )

    assert rows[0]["Selected Period"] == (
        "Summer (June-August)"
    )


def test_export_selected_threshold(client):
    rows = parse_response(
        export(client, threshold=85)
    )

    assert rows[0]["Fit Threshold (%)"] == "85"


# ---------- Matching API consistency ----------

@pytest.mark.parametrize(
    "month",
    [1, 4, 7, 10, None],
)
def test_manual_score_matches_api(client, month):
    payload = make_payload(month=month)

    response = client.post(
        ENDPOINT,
        json=payload,
    )

    match_response = client.post(
        "/api/match",
        json={
            "filters": payload["filters"],
            "month": month,
        },
    )

    assert response.status_code == 200
    assert match_response.status_code == 200

    scores = {
        result["id"]: result["score"]
        for result in match_response.json["results"]
    }

    for row in parse_response(response):
        expected = scores[row["Region ID"]]

        assert row["Match Score (%)"] == (
            "" if expected is None else str(expected)
        )


@pytest.mark.parametrize(
    "preset_id",
    [
        "beach",
        "nature",
        "cultural",
        "quiet",
        "winter",
        "balanced",
    ],
)
@pytest.mark.parametrize("month", [1, 7])
def test_preset_score_matches_api(
    client, preset_id, month
):
    preset = get_preset(preset_id)

    payload = make_payload(
        filters=preset["filters"],
        preset_id=preset_id,
        month=month,
    )

    response = client.post(
        ENDPOINT,
        json=payload,
    )

    match_response = client.post(
        "/api/match",
        json={
            "filters": preset["filters"],
            "preset_id": preset_id,
            "month": month,
        },
    )

    assert response.status_code == 200
    assert match_response.status_code == 200

    results = {
        result["id"]: result
        for result in match_response.json["results"]
    }

    for row in parse_response(response):
        result = results[row["Region ID"]]
        score = result["score"]

        assert row["Travel Profile"] == preset["name"]

        assert row["Match Score (%)"] == (
            "" if score is None else str(score)
        )

        if result.get("eligible") is False:
            assert row["Match Status"] == "Not eligible"


# ---------- Invalid requests ----------

@pytest.mark.parametrize(
    "region_ids",
    [
        [],
        ["ES61"],
        ["ES61", "ITI1", "ITI4", "AL01"],
        ["ES61", "ES61"],
        ["ES61", "es61"],
        ["ES61", "ZZ99"],
        ["ES61", None],
        ["ES61", 123],
        "ES61",
        None,
    ],
)
def test_invalid_regions(client, region_ids):
    response = export(
        client,
        region_ids=region_ids,
    )

    assert response.status_code == 400
    assert "error" in response.json


@pytest.mark.parametrize(
    "month",
    [0, 13, -1, "July", "7", True],
)
def test_invalid_month(client, month):
    response = export(client, month=month)

    assert response.status_code == 400
    assert "error" in response.json


@pytest.mark.parametrize(
    "threshold",
    [-1, 101, "70", True, None, [], {}],
)
def test_invalid_threshold(client, threshold):
    response = export(
        client,
        threshold=threshold,
    )

    assert response.status_code == 400
    assert "error" in response.json


@pytest.mark.parametrize(
    "filters",
    [
        {"budget": "low"},
        {"temperature": "very hot"},
        {"temperature": []},
        [],
        "temperature",
        None,
    ],
)
def test_invalid_filters(client, filters):
    response = export(client, filters=filters)

    assert response.status_code == 400
    assert "error" in response.json


@pytest.mark.parametrize(
    "preset_id",
    ["unknown", 123, True, [], {}],
)
def test_invalid_preset(client, preset_id):
    response = export(
        client,
        preset_id=preset_id,
    )

    assert response.status_code == 400
    assert "error" in response.json


def test_preset_filter_mismatch(client):
    response = export(
        client,
        preset_id="winter",
        filters={"temperature": "high"},
    )

    assert response.status_code == 400
    assert "error" in response.json


@pytest.mark.parametrize(
    "body",
    ["null", "[]", '"text"', "123", "{invalid"],
)
def test_invalid_json_body(client, body):
    response = client.post(
        ENDPOINT,
        data=body,
        content_type="application/json",
    )

    assert response.status_code == 400
    assert "error" in response.json


def test_missing_request_body(client):
    response = client.post(ENDPOINT)

    assert response.status_code == 400


def test_missing_region_ids(client):
    payload = make_payload()
    del payload["region_ids"]

    response = client.post(
        ENDPOINT,
        json=payload,
    )

    assert response.status_code == 400


def test_get_method_not_allowed(client):
    response = client.get(ENDPOINT)

    assert response.status_code == 405
