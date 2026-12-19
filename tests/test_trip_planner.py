
"""Unit tests for personal trip planning."""

from copy import deepcopy
from uuid import UUID

import pytest

from store import Store
from trip_planner import (
    TripPlannerError,
    validate_text,
    parse_date,
    validate_trip_dates,
    generate_trip_days,
    create_trip,
    resolve_destination,
    validate_activities,
    validate_destination,
    validate_day_destinations,
    get_trip_day,
    add_destination,
    remove_destination,
    move_destination,
    reorder_destination,
    add_activity,
    remove_activity,
    update_trip_notes,
    update_day_notes,
    update_destination_notes,
    rename_trip,
    update_trip_dates,
    get_trip_summary,
    validate_trip_id,
    validate_trip,
    validate_saved_trips,
)


# ---------- Fixtures ----------

@pytest.fixture(scope="module")
def store():
    return Store()


@pytest.fixture
def trip():
    return create_trip(
        "European Adventure",
        "2027-07-12",
        "2027-07-18",
    )


@pytest.fixture
def planned_trip(store, trip):
    trip = add_destination(
        store, trip, 1, "region", "ES61"
    )

    trip = add_destination(
        store, trip, 2, "region", "ITI1"
    )

    trip = add_activity(
        trip, 1, "region", "ES61", "Visit Alhambra"
    )

    return trip


# ---------- Text validation ----------

class TestTextValidation:

    def test_trim_whitespace(self):
        assert validate_text(
            "  Europe  ", "Name", 100
        ) == "Europe"

    @pytest.mark.parametrize("value", [
        None, 123, True, [], {}
    ])
    def test_invalid_text_type(self, value):
        with pytest.raises(TripPlannerError):
            validate_text(value, "Name", 100)

    @pytest.mark.parametrize("value", [
        "", " ", "   "
    ])
    def test_required_text(self, value):
        with pytest.raises(TripPlannerError):
            validate_text(value, "Name", 100, required=True)

    def test_maximum_length(self):
        assert validate_text(
            "A" * 100, "Name", 100
        ) == "A" * 100

    def test_excessive_length(self):
        with pytest.raises(TripPlannerError):
            validate_text("A" * 101, "Name", 100)


# ---------- Date validation ----------

class TestDateValidation:

    @pytest.mark.parametrize("value", [
        "2027-07-12",
        "2028-02-29",
        "2027-12-31",
    ])
    def test_valid_date(self, value):
        assert parse_date(value).isoformat() == value

    @pytest.mark.parametrize("value", [
        "",
        None,
        123,
        "2027-02-29",
        "2027-13-01",
        "2027-04-31",
        "12-07-2027",
        "2027/07/12",
        "20270712",
        "2027-7-12",
        "2027-07-12T10:00:00",
    ])
    def test_invalid_date(self, value):
        with pytest.raises(TripPlannerError):
            parse_date(value)

    def test_single_day(self):
        _, _, duration = validate_trip_dates(
            "2027-07-12", "2027-07-12"
        )
        assert duration == 1

    def test_inclusive_duration(self):
        _, _, duration = validate_trip_dates(
            "2027-07-12", "2027-07-18"
        )
        assert duration == 7

    def test_reverse_dates(self):
        with pytest.raises(TripPlannerError):
            validate_trip_dates(
                "2027-07-18", "2027-07-12"
            )

    def test_maximum_duration(self):
        _, _, duration = validate_trip_dates(
            "2027-01-01", "2027-03-31"
        )
        assert duration == 90

    def test_excessive_duration(self):
        with pytest.raises(TripPlannerError):
            validate_trip_dates(
                "2027-01-01", "2027-04-01"
            )

    def test_year_transition(self):
        days = generate_trip_days(
            "2027-12-30", "2028-01-02"
        )

        assert len(days) == 4
        assert days[2]["date"] == "2028-01-01"

    def test_leap_year(self):
        days = generate_trip_days(
            "2028-02-28", "2028-03-01"
        )

        assert len(days) == 3
        assert days[1]["date"] == "2028-02-29"


# ---------- Trip creation ----------

class TestTripCreation:

    def test_create_trip(self, trip):
        assert trip["name"] == "European Adventure"
        assert trip["duration"] == 7
        assert len(trip["days"]) == 7

    def test_valid_uuid(self, trip):
        assert str(UUID(trip["id"])) == trip["id"]

    def test_unique_ids(self, trip):
        another = create_trip(
            trip["name"],
            trip["start_date"],
            trip["end_date"],
        )
        assert another["id"] != trip["id"]

    def test_sequential_days(self, trip):
        assert [
            day["day_number"] for day in trip["days"]
        ] == list(range(1, 8))

    def test_empty_destinations(self, trip):
        assert all(
            day["destinations"] == []
            for day in trip["days"]
        )

    def test_independent_day_lists(self, trip):
        trip["days"][0]["destinations"].append("test")
        assert trip["days"][1]["destinations"] == []

    @pytest.mark.parametrize("name", [
        "", " ", None, 123, "A" * 101
    ])
    def test_invalid_trip_name(self, name):
        with pytest.raises(TripPlannerError):
            create_trip(
                name, "2027-07-12", "2027-07-18"
            )


# ---------- Destination resolution ----------

class TestDestinationResolution:

    def test_region(self, store):
        result = resolve_destination(
            store, "region", "ES61"
        )
        assert result["name"] == "Andalusia"
        assert result["country"] == "Spain"

    def test_region_case_normalization(self, store):
        result = resolve_destination(
            store, "region", "es61"
        )
        assert result["id"] == "ES61"

    def test_city(self, store):
        city = store.cities[0]

        result = resolve_destination(
            store, "city", city["id"]
        )

        assert result["name"] == city["name"]
        assert result["region_id"] == city["region_id"]

    def test_city_case_normalization(self, store):
        city = store.cities[0]

        result = resolve_destination(
            store, "city", city["id"].upper()
        )

        assert result["id"] == city["id"]

    @pytest.mark.parametrize("kind, destination_id", [
        ("region", "INVALID"),
        ("city", "INVALID"),
        ("country", "ES"),
        ("region", ""),
        ("region", None),
        ("city", 123),
    ])
    def test_invalid_destination(
        self, store, kind, destination_id
    ):
        with pytest.raises(TripPlannerError):
            resolve_destination(
                store, kind, destination_id
            )

    def test_canonical_destination(self, store):
        result = validate_destination(store, {
            "kind": "region",
            "id": "ES61",
            "name": "Fake name",
            "country": "Fake country",
        })

        assert result["name"] == "Andalusia"
        assert result["country"] == "Spain"

    def test_invalid_destination_object(self, store):
        with pytest.raises(TripPlannerError):
            validate_destination(store, "ES61")


# ---------- Destination management ----------

class TestDestinationManagement:

    def test_add_destination(self, store, trip):
        updated = add_destination(
            store, trip, 1, "region", "ES61"
        )
        assert len(updated["days"][0]["destinations"]) == 1

    def test_original_trip_preserved(self, store, trip):
        original = deepcopy(trip)

        add_destination(
            store, trip, 1, "region", "ES61"
        )

        assert trip == original

    def test_duplicate_same_day(self, store, planned_trip):
        with pytest.raises(TripPlannerError):
            add_destination(
                store, planned_trip, 1, "region", "ES61"
            )

    def test_same_destination_different_days(
        self, store, planned_trip
    ):
        updated = add_destination(
            store, planned_trip, 3, "region", "ES61"
        )

        assert updated["days"][2]["destinations"][0]["id"] == "ES61"

    @pytest.mark.parametrize("day", [
        0, -1, 8, True, None, "1", 1.5
    ])
    def test_invalid_day(self, trip, day):
        with pytest.raises(TripPlannerError):
            get_trip_day(trip, day)

    def test_remove_destination(self, planned_trip):
        updated = remove_destination(
            planned_trip, 1, "region", "ES61"
        )

        assert updated["days"][0]["destinations"] == []

    def test_remove_missing_destination(self, trip):
        with pytest.raises(TripPlannerError):
            remove_destination(
                trip, 1, "region", "ES61"
            )

    def test_move_destination(self, store, planned_trip):
        updated = move_destination(
            store, planned_trip, 1, 3, "region", "ES61"
        )

        assert updated["days"][0]["destinations"] == []
        assert updated["days"][2]["destinations"][0]["id"] == "ES61"

    def test_move_preserves_activities(
        self, store, planned_trip
    ):
        updated = move_destination(
            store, planned_trip, 1, 3, "region", "ES61"
        )

        assert updated["days"][2]["destinations"][0]["activities"] == [
            "Visit Alhambra"
        ]

    def test_move_preserves_notes(self, store, planned_trip):
        planned_trip = update_destination_notes(
            planned_trip, 1, "region", "ES61", "Book tickets"
        )

        updated = move_destination(
            store, planned_trip, 1, 3, "region", "ES61"
        )

        assert updated["days"][2]["destinations"][0]["notes"] == "Book tickets"

    def test_move_to_same_day(self, store, planned_trip):
        updated = move_destination(
            store, planned_trip, 1, 1, "region", "ES61"
        )

        assert updated == planned_trip

    def test_move_duplicate_rejected(
        self, store, planned_trip
    ):
        planned_trip = add_destination(
            store, planned_trip, 3, "region", "ES61"
        )

        original = deepcopy(planned_trip)

        with pytest.raises(TripPlannerError):
            move_destination(
                store, planned_trip, 1, 3, "region", "ES61"
            )

        assert planned_trip == original

    def test_reorder_destinations(self, store, planned_trip):
        planned_trip = add_destination(
            store, planned_trip, 1, "region", "ITI1"
        )

        updated = reorder_destination(
            planned_trip, 1, 0, 1
        )

        assert [
            item["id"]
            for item in updated["days"][0]["destinations"]
        ] == ["ITI1", "ES61"]

    @pytest.mark.parametrize("position", [
        -1, 1, 10, True, "0"
    ])
    def test_invalid_reorder_position(
        self, planned_trip, position
    ):
        with pytest.raises(TripPlannerError):
            reorder_destination(
                planned_trip, 1, 0, position
            )

    def test_maximum_daily_destinations(self, store):
        destinations = [
            {"kind": "region", "id": region["id"]}
            for region in store.regions[:10]
        ]

        assert len(
            validate_day_destinations(store, destinations)
        ) == 10

    def test_excessive_daily_destinations(self, store):
        destinations = [
            {"kind": "region", "id": region["id"]}
            for region in store.regions[:11]
        ]

        with pytest.raises(TripPlannerError):
            validate_day_destinations(store, destinations)


# ---------- Activity management ----------

class TestActivities:

    def test_add_activity(self, planned_trip):
        updated = add_activity(
            planned_trip, 1, "region", "ES61", "Explore Seville"
        )

        assert len(
            updated["days"][0]["destinations"][0]["activities"]
        ) == 2

    def test_remove_activity(self, planned_trip):
        updated = remove_activity(
            planned_trip, 1, "region", "ES61", 0
        )

        assert updated["days"][0]["destinations"][0]["activities"] == []

    @pytest.mark.parametrize("activity", [
        "",
        " ",
        None,
        123,
        "A" * 201,
        "Visit Alhambra",
        "visit alhambra",
        " Visit Alhambra ",
    ])
    def test_invalid_activity(self, planned_trip, activity):
        with pytest.raises(TripPlannerError):
            add_activity(
                planned_trip, 1, "region", "ES61", activity
            )

    @pytest.mark.parametrize("index", [
        -1, 1, 100, True, None, "0"
    ])
    def test_invalid_activity_index(self, planned_trip, index):
        with pytest.raises(TripPlannerError):
            remove_activity(
                planned_trip, 1, "region", "ES61", index
            )

    def test_maximum_activities(self):
        activities = [
            f"Activity {i}" for i in range(20)
        ]

        assert validate_activities(activities) == activities

    def test_excessive_activities(self):
        with pytest.raises(TripPlannerError):
            validate_activities([
                f"Activity {i}" for i in range(21)
            ])

    def test_maximum_activity_length(self):
        assert validate_activities(
            ["A" * 200]
        ) == ["A" * 200]

    @pytest.mark.parametrize("value", [
        None, "Activity", {}, 123
    ])
    def test_invalid_activity_collection(self, value):
        with pytest.raises(TripPlannerError):
            validate_activities(value)


# ---------- Notes and trip editing ----------

class TestTripEditing:

    def test_rename_trip(self, trip):
        updated = rename_trip(trip, "Summer in Europe")
        assert updated["name"] == "Summer in Europe"

    def test_trip_notes(self, trip):
        updated = update_trip_notes(trip, "Summer holiday")
        assert updated["notes"] == "Summer holiday"

    def test_day_notes(self, trip):
        updated = update_day_notes(trip, 1, "Rest day")
        assert updated["days"][0]["notes"] == "Rest day"

    def test_destination_notes(self, planned_trip):
        updated = update_destination_notes(
            planned_trip, 1, "region", "ES61", "Book tickets"
        )

        assert updated["days"][0]["destinations"][0]["notes"] == "Book tickets"

    def test_clear_notes(self, trip):
        updated = update_trip_notes(trip, "Holiday")
        updated = update_trip_notes(updated, "")
        assert updated["notes"] == ""

    def test_maximum_notes_length(self, trip):
        updated = update_trip_notes(trip, "A" * 2000)
        assert len(updated["notes"]) == 2000

    def test_excessive_trip_notes(self, trip):
        with pytest.raises(TripPlannerError):
            update_trip_notes(trip, "A" * 2001)

    def test_excessive_day_notes(self, trip):
        with pytest.raises(TripPlannerError):
            update_day_notes(trip, 1, "A" * 2001)

    def test_excessive_destination_notes(self, planned_trip):
        with pytest.raises(TripPlannerError):
            update_destination_notes(
                planned_trip, 1, "region", "ES61", "A" * 2001
            )

    def test_extend_trip(self, planned_trip):
        updated = update_trip_dates(
            planned_trip, "2027-07-12", "2027-07-20"
        )

        assert updated["duration"] == 9
        assert updated["days"][0] == planned_trip["days"][0]

    def test_shorten_empty_days(self, planned_trip):
        updated = update_trip_dates(
            planned_trip, "2027-07-12", "2027-07-14"
        )

        assert updated["duration"] == 3

    def test_preserve_calendar_date(self, planned_trip):
        updated = update_trip_dates(
            planned_trip, "2027-07-11", "2027-07-18"
        )

        assert updated["days"][1]["date"] == "2027-07-12"
        assert updated["days"][1]["day_number"] == 2
        assert updated["days"][1]["destinations"][0]["id"] == "ES61"

    def test_prevent_destination_loss(self, planned_trip):
        with pytest.raises(TripPlannerError):
            update_trip_dates(
                planned_trip, "2027-07-14", "2027-07-18"
            )

    def test_prevent_note_loss(self, trip):
        trip = update_day_notes(trip, 1, "Rest day")

        with pytest.raises(TripPlannerError):
            update_trip_dates(
                trip, "2027-07-13", "2027-07-18"
            )

    def test_confirm_data_discard(self, planned_trip):
        updated = update_trip_dates(
            planned_trip,
            "2027-07-14",
            "2027-07-18",
            allow_discard=True,
        )

        assert updated["duration"] == 5
        assert all(
            not day["destinations"]
            for day in updated["days"]
        )

    @pytest.mark.parametrize("value", [
        1, 0, None, "true"
    ])
    def test_invalid_discard_flag(self, trip, value):
        with pytest.raises(TripPlannerError):
            update_trip_dates(
                trip,
                "2027-07-12",
                "2027-07-18",
                allow_discard=value,
            )


# ---------- Trip statistics ----------

class TestTripStatistics:

    def test_empty_trip(self, trip):
        summary = get_trip_summary(trip)

        assert summary["total_days"] == 7
        assert summary["planned_days"] == 0
        assert summary["empty_days"] == 7
        assert summary["completion_percentage"] == 0

    def test_country_count(self, planned_trip):
        summary = get_trip_summary(planned_trip)
        assert summary["country_count"] == 2
        assert summary["countries"] == ["Italy", "Spain"]

    def test_region_count(self, planned_trip):
        assert get_trip_summary(planned_trip)["region_count"] == 2

    def test_city_count(self, store, trip):
        updated = add_destination(
            store, trip, 1, "city", store.cities[0]["id"]
        )

        assert get_trip_summary(updated)["city_count"] == 1

    def test_repeated_destination(self, store, planned_trip):
        updated = add_destination(
            store, planned_trip, 3, "region", "ES61"
        )

        summary = get_trip_summary(updated)

        assert summary["total_destinations"] == 3
        assert summary["unique_destinations"] == 2

    def test_activity_count(self, planned_trip):
        assert get_trip_summary(planned_trip)["total_activities"] == 1

    def test_note_only_day(self, trip):
        updated = update_day_notes(trip, 1, "Rest day")
        summary = get_trip_summary(updated)

        assert summary["planned_days"] == 1
        assert summary["days_with_notes"] == 1

    def test_completion_percentage(self, planned_trip):
        summary = get_trip_summary(planned_trip)
        assert summary["completion_percentage"] == 28.6

    def test_fully_planned_trip(self, trip):
        for day in range(1, 8):
            trip = update_day_notes(trip, day, "Rest day")

        assert get_trip_summary(trip)["completion_percentage"] == 100

    def test_statistics_after_removal(self, planned_trip):
        updated = remove_destination(
            planned_trip, 1, "region", "ES61"
        )

        summary = get_trip_summary(updated)

        assert summary["total_destinations"] == 1
        assert summary["total_activities"] == 0
        assert summary["planned_days"] == 1

    def test_summary_does_not_mutate_trip(self, planned_trip):
        original = deepcopy(planned_trip)
        get_trip_summary(planned_trip)
        assert planned_trip == original


# ---------- Complete trip validation ----------

class TestCompleteValidation:

    def test_valid_trip(self, store, planned_trip):
        assert validate_trip(store, planned_trip) == planned_trip

    @pytest.mark.parametrize("value", [
        None, 123, "", "INVALID", []
    ])
    def test_invalid_trip_id(self, value):
        with pytest.raises(TripPlannerError):
            validate_trip_id(value)

    def test_uuid_normalization(self, trip):
        assert validate_trip_id(
            trip["id"].upper()
        ) == trip["id"]

    @pytest.mark.parametrize("value", [
        None, [], "trip", 123
    ])
    def test_invalid_trip_object(self, store, value):
        with pytest.raises(TripPlannerError):
            validate_trip(store, value)

    @pytest.mark.parametrize("duration", [
        0, 8, True, "7", None
    ])
    def test_invalid_duration(self, store, trip, duration):
        trip["duration"] = duration

        with pytest.raises(TripPlannerError):
            validate_trip(store, trip)

    def test_missing_day(self, store, trip):
        trip["days"].pop()

        with pytest.raises(TripPlannerError):
            validate_trip(store, trip)

    def test_extra_day(self, store, trip):
        trip["days"].append(deepcopy(trip["days"][-1]))

        with pytest.raises(TripPlannerError):
            validate_trip(store, trip)

    def test_invalid_day_number(self, store, trip):
        trip["days"][0]["day_number"] = 2

        with pytest.raises(TripPlannerError):
            validate_trip(store, trip)

    def test_invalid_day_date(self, store, trip):
        trip["days"][0]["date"] = "2027-08-01"

        with pytest.raises(TripPlannerError):
            validate_trip(store, trip)

    def test_invalid_day_object(self, store, trip):
        trip["days"][0] = None

        with pytest.raises(TripPlannerError):
            validate_trip(store, trip)

    def test_invalid_destination_collection(self, store, trip):
        trip["days"][0]["destinations"] = {}

        with pytest.raises(TripPlannerError):
            validate_trip(store, trip)

    def test_duplicate_destination(self, store, planned_trip):
        destination = planned_trip["days"][0]["destinations"][0]

        planned_trip["days"][0]["destinations"].append(
            deepcopy(destination)
        )

        with pytest.raises(TripPlannerError):
            validate_trip(store, planned_trip)

    def test_duplicate_activity(self, store, planned_trip):
        planned_trip["days"][0]["destinations"][0]["activities"].append(
            "Visit Alhambra"
        )

        with pytest.raises(TripPlannerError):
            validate_trip(store, planned_trip)

    def test_unknown_destination(self, store, planned_trip):
        planned_trip["days"][0]["destinations"][0]["id"] = "INVALID"

        with pytest.raises(TripPlannerError):
            validate_trip(store, planned_trip)

    def test_canonical_metadata(self, store, planned_trip):
        destination = planned_trip["days"][0]["destinations"][0]

        destination["name"] = "Fake name"
        destination["country"] = "Fake country"

        validated = validate_trip(store, planned_trip)

        result = validated["days"][0]["destinations"][0]

        assert result["name"] == "Andalusia"
        assert result["country"] == "Spain"

    def test_original_data_preserved(self, store, planned_trip):
        original = deepcopy(planned_trip)
        validate_trip(store, planned_trip)
        assert planned_trip == original


# ---------- Saved trips ----------

class TestSavedTrips:

    def test_empty_collection(self, store):
        assert validate_saved_trips(store, []) == []

    def test_multiple_trips(self, store, trip):
        second = create_trip(
            "Italy Holiday",
            "2027-08-01",
            "2027-08-07",
        )

        assert validate_saved_trips(
            store, [trip, second]
        ) == [trip, second]

    def test_duplicate_ids(self, store, trip):
        with pytest.raises(TripPlannerError):
            validate_saved_trips(store, [trip, trip])

    def test_maximum_saved_trips(self, store):
        trips = [
            create_trip(
                f"Trip {i}", "2027-07-12", "2027-07-12"
            )
            for i in range(30)
        ]

        assert len(validate_saved_trips(store, trips)) == 30

    def test_excessive_saved_trips(self, store, trip):
        with pytest.raises(TripPlannerError):
            validate_saved_trips(store, [trip] * 31)

    @pytest.mark.parametrize("value", [
        None, {}, "trips", 123
    ])
    def test_invalid_collection(self, store, value):
        with pytest.raises(TripPlannerError):
            validate_saved_trips(store, value)

    def test_invalid_trip_in_collection(self, store, trip):
        with pytest.raises(TripPlannerError):
            validate_saved_trips(store, [trip, {}])
