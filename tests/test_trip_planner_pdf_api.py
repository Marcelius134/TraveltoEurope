
"""Integration tests for the trip planner PDF export API."""

from copy import deepcopy
from io import BytesIO

import pytest
from pypdf import PdfReader

from app import create_app
from store import Store
import trip_planner as planner


ENDPOINT = "/api/trips/export/pdf"


# ---------- Fixtures ----------

@pytest.fixture(scope="module")
def store():
    return Store()


@pytest.fixture(scope="module")
def app(store):
    application = create_app(store)
    application.config["TESTING"] = True
    return application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def empty_trip():
    return planner.create_trip(
        "European Adventure",
        "2027-06-01",
        "2027-06-07",
    )


@pytest.fixture
def planned_trip(store, empty_trip):

    trip = planner.add_destination(
        store, empty_trip, 1, "city", "paris-fr"
    )

    trip = planner.add_destination(
        store, trip, 2, "region", "ITI1"
    )

    trip = planner.add_destination(
        store, trip, 3, "city", "munich-de"
    )

    trip = planner.add_activity(
        trip, 1, "city", "paris-fr",
        "Visit the Louvre Museum"
    )

    trip = planner.update_trip_notes(
        trip, "Summer holiday across Europe."
    )

    trip = planner.update_day_notes(
        trip, 2, "Explore the countryside."
    )

    trip = planner.update_destination_notes(
        trip, 1, "city", "paris-fr",
        "Book museum tickets."
    )

    return trip


def export_pdf(client, trip):
    return client.post(
        ENDPOINT,
        json={"trip": trip},
    )


def read_pdf(response):
    assert response.status_code == 200

    reader = PdfReader(
        BytesIO(response.data)
    )

    text = "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )

    return reader, text


# ---------- HTTP response ----------

class TestPDFResponse:

    def test_success_status(self, client, planned_trip):
        response = export_pdf(client, planned_trip)
        assert response.status_code == 200

    def test_content_type(self, client, planned_trip):
        response = export_pdf(client, planned_trip)
        assert response.content_type == "application/pdf"

    def test_pdf_signature(self, client, planned_trip):
        response = export_pdf(client, planned_trip)
        assert response.data.startswith(b"%PDF")

    def test_attachment_header(self, client, planned_trip):
        response = export_pdf(client, planned_trip)

        assert "attachment" in (
            response.headers["Content-Disposition"]
        )

    def test_filename(self, client, planned_trip):
        response = export_pdf(client, planned_trip)

        assert "europe-travel-itinerary.pdf" in (
            response.headers["Content-Disposition"]
        )

    def test_cache_control(self, client, planned_trip):
        response = export_pdf(client, planned_trip)

        assert response.headers["Cache-Control"] == "no-store"

    def test_nosniff_header(self, client, planned_trip):
        response = export_pdf(client, planned_trip)

        assert (
            response.headers["X-Content-Type-Options"]
            == "nosniff"
        )

    def test_content_length(self, client, planned_trip):
        response = export_pdf(client, planned_trip)

        assert int(
            response.headers["Content-Length"]
        ) == len(response.data)

    def test_readable_pdf(self, client, planned_trip):
        response = export_pdf(client, planned_trip)
        reader, _ = read_pdf(response)

        assert len(reader.pages) >= 1

    def test_pdf_metadata(self, client, planned_trip):
        response = export_pdf(client, planned_trip)
        reader, _ = read_pdf(response)

        assert "European Adventure" in reader.metadata.title
        assert reader.metadata.author == "EuropeTravel"

    def test_get_not_allowed(self, client):
        response = client.get(ENDPOINT)
        assert response.status_code == 405


# ---------- PDF content ----------

class TestPDFContent:

    @pytest.fixture
    def pdf_text(self, client, planned_trip):
        response = export_pdf(client, planned_trip)
        _, text = read_pdf(response)
        return text

    @pytest.mark.parametrize(
        "expected",
        [
            "EuropeTravel",
            "PERSONAL TRAVEL ITINERARY",
            "European Adventure",
            "01 June 2027",
            "07 June 2027",
            "Trip Overview",
            "Total days",
            "Countries",
            "Total stops",
            "Unique destinations",
            "Planned days",
            "Free days",
            "Regions covered",
            "Unique cities",
            "Activities",
            "42.9%",
            "France",
            "Germany",
            "Italy",
            "Daily Itinerary",
            "Paris",
            "Tuscany",
            "Munich",
            "Visit the Louvre Museum",
            "Summer holiday across Europe.",
            "Explore the countryside.",
            "Book museum tickets.",
            "Trip Notes",
            "Day notes",
            "Destination notes",
            "Free day",
            "About this itinerary",
            "Page 1",
        ],
    )
    def test_expected_content(self, pdf_text, expected):
        assert expected in pdf_text

    @pytest.mark.parametrize("day", range(1, 8))
    def test_day_present(self, pdf_text, day):
        assert f"DAY {day}" in pdf_text

    def test_day_order(self, pdf_text):
        positions = [
            pdf_text.index(f"DAY {day}")
            for day in range(1, 8)
        ]

        assert positions == sorted(positions)

    def test_destination_order(self, pdf_text):
        assert (
            pdf_text.index("Paris")
            < pdf_text.index("Tuscany")
            < pdf_text.index("Munich")
        )


# ---------- Different trip types ----------

class TestTripTypes:

    def test_empty_trip(self, client, empty_trip):
        response = export_pdf(client, empty_trip)
        _, text = read_pdf(response)

        assert "Free day" in text
        assert "0.0%" in text

    def test_single_day(self, client):
        trip = planner.create_trip(
            "One Day Holiday",
            "2027-06-01",
            "2027-06-01",
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert "DAY 1" in text
        assert "DAY 2" not in text

    def test_ninety_day_trip(self, client):
        trip = planner.create_trip(
            "Long European Holiday",
            "2027-01-01",
            "2027-03-31",
        )

        reader, text = read_pdf(
            export_pdf(client, trip)
        )

        assert len(reader.pages) > 1
        assert "DAY 90" in text

    def test_fully_planned_trip(self, client, store):
        trip = planner.create_trip(
            "Paris Holiday",
            "2027-06-01",
            "2027-06-01",
        )

        trip = planner.add_destination(
            store, trip, 1, "city", "paris-fr"
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert "100.0%" in text

    def test_repeated_destination(
        self, client, store, empty_trip
    ):
        trip = planner.add_destination(
            store, empty_trip, 1, "city", "paris-fr"
        )

        trip = planner.add_destination(
            store, trip, 3, "city", "paris-fr"
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert text.count("Paris") >= 2

    def test_long_notes(self, client, empty_trip):
        notes = "Travel information. " * 100

        trip = planner.update_trip_notes(
            empty_trip, notes
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert text.count("Travel information.") == 100


# ---------- Unicode support ----------

class TestUnicode:

    @pytest.mark.parametrize(
        "name",
        [
            "İstanbul Şehir Gezisi",
            "Çeşme ve İzmir",
            "Doğu Avrupa Seyahati",
            "München Adventure",
            "Café in Paris",
            "Señorita Travel",
            "Łódź Adventure",
            "Praha & Český Krumlov",
            "Paris <2027>",
            'My "European" Holiday',
        ],
    )
    def test_unicode_trip_name(
        self, client, empty_trip, name
    ):
        trip = planner.rename_trip(
            empty_trip, name
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert name in text

    def test_turkish_notes(self, client, empty_trip):
        notes = "İstanbul, Çeşme, İzmir, Şişli, Iğdır"

        trip = planner.update_trip_notes(
            empty_trip, notes
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert notes in text

    def test_turkish_activity(
        self, client, store, empty_trip
    ):
        trip = planner.add_destination(
            store, empty_trip, 1, "city", "paris-fr"
        )

        activity = "Şehir merkezini keşfet"

        trip = planner.add_activity(
            trip, 1, "city", "paris-fr",
            activity
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert activity in text

    def test_html_escaping(self, client, empty_trip):
        notes = "<b>Travel notes</b> & information"

        trip = planner.update_trip_notes(
            empty_trip, notes
        )

        _, text = read_pdf(
            export_pdf(client, trip)
        )

        assert notes in text


# ---------- Request validation ----------

class TestRequestValidation:

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"trip": None},
            {"trip": {}},
            {"trip": []},
            {"trip": "invalid"},
            {"trip": 123},
            {"trip": True},
        ],
    )
    def test_invalid_payload(self, client, payload):
        response = client.post(
            ENDPOINT,
            json=payload,
        )

        assert response.status_code == 400
        assert response.is_json
        assert "error" in response.get_json()

    @pytest.mark.parametrize(
        "payload",
        [
            [],
            "invalid",
            123,
            True,
        ],
    )
    def test_invalid_request_body(self, client, payload):
        response = client.post(
            ENDPOINT,
            json=payload,
        )

        assert response.status_code == 400

    def test_missing_json(self, client):
        response = client.post(ENDPOINT)
        assert response.status_code == 400

    def test_malformed_json(self, client):
        response = client.post(
            ENDPOINT,
            data='{"trip":',
            content_type="application/json",
        )

        assert response.status_code == 400

    @pytest.mark.parametrize(
        "field",
        [
            "id",
            "name",
            "start_date",
            "end_date",
            "days",
        ],
    )
    def test_missing_trip_fields(
        self, client, empty_trip, field
    ):
        trip = deepcopy(empty_trip)
        del trip[field]

        response = export_pdf(client, trip)

        assert response.status_code == 400

    @pytest.mark.parametrize(
        "field,value",
        [
            ("id", "invalid-uuid"),
            ("name", ""),
            ("name", "A" * 101),
            ("start_date", "invalid-date"),
            ("end_date", "2026-01-01"),
            ("notes", "A" * 2001),
            ("days", []),
            ("days", None),
        ],
    )
    def test_invalid_trip_fields(
        self, client, empty_trip, field, value
    ):
        trip = deepcopy(empty_trip)
        trip[field] = value

        response = export_pdf(client, trip)

        assert response.status_code == 400

    def test_unknown_destination(
        self, client, planned_trip
    ):
        trip = deepcopy(planned_trip)

        trip["days"][0]["destinations"][0]["id"] = (
            "unknown-destination"
        )

        response = export_pdf(client, trip)

        assert response.status_code == 400

    def test_invalid_destination_kind(
        self, client, planned_trip
    ):
        trip = deepcopy(planned_trip)

        trip["days"][0]["destinations"][0]["kind"] = (
            "invalid"
        )

        response = export_pdf(client, trip)

        assert response.status_code == 400

    def test_duplicate_destination(
        self, client, planned_trip
    ):
        trip = deepcopy(planned_trip)

        destinations = trip["days"][0]["destinations"]

        destinations.append(
            deepcopy(destinations[0])
        )

        response = export_pdf(client, trip)

        assert response.status_code == 400

    def test_invalid_activity(
        self, client, planned_trip
    ):
        trip = deepcopy(planned_trip)

        trip["days"][0]["destinations"][0]["activities"] = [
            "A" * 201
        ]

        response = export_pdf(client, trip)

        assert response.status_code == 400

    def test_error_is_not_pdf(self, client):
        response = client.post(
            ENDPOINT,
            json={"trip": None},
        )

        assert response.status_code == 400
        assert not response.data.startswith(b"%PDF")


# ---------- Data integrity ----------

class TestDataIntegrity:

    def test_repeated_exports(
        self, client, planned_trip
    ):
        first = export_pdf(client, planned_trip)
        second = export_pdf(client, planned_trip)

        _, first_text = read_pdf(first)
        _, second_text = read_pdf(second)

        assert "European Adventure" in first_text
        assert "European Adventure" in second_text

        assert "Paris" in first_text
        assert "Paris" in second_text

    def test_independent_trips(
        self, client, empty_trip
    ):
        first = planner.rename_trip(
            empty_trip, "First Unique Holiday"
        )

        second = planner.rename_trip(
            empty_trip, "Second Unique Holiday"
        )

        _, first_text = read_pdf(
            export_pdf(client, first)
        )

        _, second_text = read_pdf(
            export_pdf(client, second)
        )

        assert "First Unique Holiday" in first_text
        assert "Second Unique Holiday" not in first_text

        assert "Second Unique Holiday" in second_text
        assert "First Unique Holiday" not in second_text

    def test_summary_consistency(
        self, client, planned_trip
    ):
        response = client.post(
            "/api/trips/summary",
            json={"trip": planned_trip},
        )

        assert response.status_code == 200

        summary = response.get_json()["summary"]

        _, text = read_pdf(
            export_pdf(client, planned_trip)
        )

        assert (
            f"{summary['completion_percentage']}%"
            in text
        )
