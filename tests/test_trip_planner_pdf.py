
"""Unit tests for personal trip itinerary PDF generation."""

from copy import deepcopy
from io import BytesIO

import pytest
from pypdf import PdfReader

import trip_planner as planner

from store import Store
from trip_planner_pdf import (
    generate_trip_pdf,
    prepare_trip_report,
    format_date,
)


@pytest.fixture(scope="module")
def store():
    return Store()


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


def read_pdf(pdf):
    reader = PdfReader(BytesIO(pdf))

    text = "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )

    return reader, text


# ---------- PDF generation ----------

class TestPDFGeneration:

    def test_returns_bytes(self, store, planned_trip):
        pdf = generate_trip_pdf(store, planned_trip)
        assert isinstance(pdf, bytes)

    def test_pdf_signature(self, store, planned_trip):
        pdf = generate_trip_pdf(store, planned_trip)
        assert pdf.startswith(b"%PDF")

    def test_pdf_readable(self, store, planned_trip):
        pdf = generate_trip_pdf(store, planned_trip)
        reader, _ = read_pdf(pdf)
        assert len(reader.pages) >= 1

    def test_pdf_metadata(self, store, planned_trip):
        pdf = generate_trip_pdf(store, planned_trip)
        reader, _ = read_pdf(pdf)
        assert "European Adventure" in reader.metadata.title
        assert reader.metadata.author == "EuropeTravel"

    def test_original_trip_unchanged(
        self, store, planned_trip
    ):
        original = deepcopy(planned_trip)
        generate_trip_pdf(store, planned_trip)
        assert planned_trip == original


# ---------- Report preparation ----------

class TestReportPreparation:

    def test_report_contains_trip(
        self, store, planned_trip
    ):
        report = prepare_trip_report(store, planned_trip)
        assert report["trip"]["id"] == planned_trip["id"]

    def test_report_summary(
        self, store, planned_trip
    ):
        report = prepare_trip_report(store, planned_trip)

        assert report["summary"] == (
            planner.get_trip_summary(planned_trip)
        )

    def test_generated_at(self, store, planned_trip):
        report = prepare_trip_report(store, planned_trip)
        assert report["generated_at"].tzinfo is not None

    @pytest.mark.parametrize(
        "value,expected",
        [
            ("2027-01-01", "01 January 2027"),
            ("2027-06-15", "15 June 2027"),
            ("2027-12-31", "31 December 2027"),
            ("2028-02-29", "29 February 2028"),
        ],
    )
    def test_date_format(self, value, expected):
        assert format_date(value) == expected


# ---------- Report content ----------

class TestPDFContent:

    @pytest.fixture
    def pdf_text(self, store, planned_trip):
        _, text = read_pdf(
            generate_trip_pdf(store, planned_trip)
        )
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
    def test_all_days_present(self, pdf_text, day):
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


# ---------- Empty and short trips ----------

class TestEmptyTrips:

    def test_empty_trip_pdf(self, store, empty_trip):
        pdf = generate_trip_pdf(store, empty_trip)
        _, text = read_pdf(pdf)
        assert "Free day" in text

    def test_zero_completion(self, store, empty_trip):
        pdf = generate_trip_pdf(store, empty_trip)
        _, text = read_pdf(pdf)
        assert "0.0%" in text

    def test_single_day_trip(self, store):
        trip = planner.create_trip(
            "One Day Adventure",
            "2027-06-01",
            "2027-06-01",
        )

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert "DAY 1" in text
        assert "DAY 2" not in text

    def test_complete_trip(self, store):
        trip = planner.create_trip(
            "Paris Day",
            "2027-06-01",
            "2027-06-01",
        )

        trip = planner.add_destination(
            store, trip, 1, "city", "paris-fr"
        )

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert "100.0%" in text


# ---------- Long itineraries ----------

class TestLongTrips:

    def test_ninety_day_trip(self, store):
        trip = planner.create_trip(
            "Long European Adventure",
            "2027-01-01",
            "2027-03-31",
        )

        reader, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert len(reader.pages) > 1
        assert "DAY 90" in text

    def test_long_trip_notes(self, store, empty_trip):
        notes = "Travel information. " * 100

        trip = planner.update_trip_notes(
            empty_trip, notes
        )

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert text.count("Travel information.") == 100

    def test_maximum_activities(self, store, empty_trip):
        trip = planner.add_destination(
            store, empty_trip, 1, "city", "paris-fr"
        )

        for index in range(20):
            trip = planner.add_activity(
                trip,
                1,
                "city",
                "paris-fr",
                f"Activity number {index + 1:02d}",
            )

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        for index in range(20):
            assert (
                f"Activity number {index + 1:02d}"
                in text
            )

    def test_page_numbers(self, store, planned_trip):
        reader, _ = read_pdf(
            generate_trip_pdf(store, planned_trip)
        )

        for index, page in enumerate(
            reader.pages, start=1
        ):
            assert (
                f"Page {index}"
                in page.extract_text()
            )

    def test_long_destination_content(
        self, store, empty_trip
    ):
        trip = planner.add_destination(
            store, empty_trip, 1, "city", "paris-fr"
        )

        for index in range(20):
            activity = (
                f"Activity {index + 1:02d} "
                + "Detailed travel information. " * 6
            )

            trip = planner.add_activity(
                trip, 1, "city", "paris-fr", activity
            )

        trip = planner.update_destination_notes(
            trip, 1, "city", "paris-fr",
            "Destination information. " * 75,
        )

        reader, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert len(reader.pages) > 1
        assert "Activity 01" in text
        assert "Activity 20" in text
        assert "DAY 7" in text


# ---------- Special characters ----------

class TestSpecialCharacters:

    @pytest.mark.parametrize(
        "name",
        [
            "Paris & Rome",
            "Trip <2027>",
            'My "European" Adventure',
            "Summer's Holiday",
            "München Adventure",
            "Café in Paris",
            "Señorita Travel",
        ],
    )
    def test_special_character_names(
        self, store, empty_trip, name
    ):
        trip = planner.rename_trip(empty_trip, name)

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert name in text

    def test_html_is_plain_text(
        self, store, empty_trip
    ):
        trip = planner.update_trip_notes(
            empty_trip,
            "<b>Travel notes</b> & information",
        )

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert "<b>Travel notes</b>" in text

    def test_multiline_notes(self, store, empty_trip):
        trip = planner.update_trip_notes(
            empty_trip,
            "First note\nSecond note\nThird note",
        )

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert "First note" in text
        assert "Second note" in text
        assert "Third note" in text

    def test_turkish_characters(self, store, empty_trip):
        name = "İstanbul Şehir Gezisi"

        trip = planner.rename_trip(empty_trip, name)

        _, text = read_pdf(
            generate_trip_pdf(store, trip)
        )

        assert name in text


# ---------- Validation ----------

class TestPDFValidation:

    @pytest.mark.parametrize(
        "invalid_trip",
        [None, {}, [], "invalid", 123, True],
    )
    def test_invalid_trip(self, store, invalid_trip):
        with pytest.raises(planner.TripPlannerError):
            generate_trip_pdf(store, invalid_trip)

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
    def test_missing_required_fields(
        self, store, empty_trip, field
    ):
        trip = deepcopy(empty_trip)
        del trip[field]

        with pytest.raises(planner.TripPlannerError):
            generate_trip_pdf(store, trip)

    def test_invalid_date(self, store, empty_trip):
        trip = deepcopy(empty_trip)
        trip["start_date"] = "invalid-date"

        with pytest.raises(planner.TripPlannerError):
            generate_trip_pdf(store, trip)

    def test_invalid_destination(
        self, store, planned_trip
    ):
        trip = deepcopy(planned_trip)

        trip["days"][0]["destinations"][0]["id"] = (
            "unknown-destination"
        )

        with pytest.raises(planner.TripPlannerError):
            generate_trip_pdf(store, trip)
