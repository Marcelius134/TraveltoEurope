
"""Integration tests for Personal Trip Planner API."""

from copy import deepcopy

import pytest

from app import create_app
from store import Store
from trip_planner import (
    create_trip,
    add_destination,
    add_activity,
    get_trip_summary,
)


ENDPOINTS = [
    "create",
    "validate",
    "update",
    "destination",
    "activity",
    "notes",
    "summary",
    "validate-saved",
]


# ---------- Fixtures ----------

@pytest.fixture(scope="module")
def store():
    return Store()


@pytest.fixture(scope="module")
def application(store):
    application = create_app(store)
    application.config["TESTING"] = True
    return application


@pytest.fixture
def client(application):
    return application.test_client()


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

    return add_activity(
        trip, 1, "region", "ES61", "Visit Alhambra"
    )


def post(client, endpoint, payload, expected=200):
    response = client.post(
        f"/api/trips/{endpoint}",
        json=payload,
    )

    assert response.status_code == expected, (
        response.get_data(as_text=True)
    )

    assert response.is_json

    data = response.get_json()

    if expected >= 400:
        assert "error" in data
        assert isinstance(data["error"], str)

    return data


# ---------- HTTP request validation ----------

class TestRequestValidation:

    @pytest.mark.parametrize("endpoint", ENDPOINTS)
    def test_get_not_allowed(self, client, endpoint):
        response = client.get(
            f"/api/trips/{endpoint}"
        )

        assert response.status_code == 405
        assert response.is_json

    @pytest.mark.parametrize("endpoint", ENDPOINTS)
    def test_missing_body(self, client, endpoint):
        response = client.post(
            f"/api/trips/{endpoint}"
        )

        assert response.status_code == 400
        assert "error" in response.get_json()

    @pytest.mark.parametrize("endpoint", ENDPOINTS)
    def test_malformed_json(self, client, endpoint):
        response = client.post(
            f"/api/trips/{endpoint}",
            data='{"invalid":',
            content_type="application/json",
        )

        assert response.status_code == 400
        assert "error" in response.get_json()

    @pytest.mark.parametrize("endpoint", ENDPOINTS)
    @pytest.mark.parametrize("payload", [
        [], "invalid", 123, True
    ])
    def test_non_object_json(
        self, client, endpoint, payload
    ):
        post(client, endpoint, payload, 400)

    @pytest.mark.parametrize("endpoint", ENDPOINTS)
    def test_empty_object(self, client, endpoint):
        post(client, endpoint, {}, 400)


# ---------- Create trip ----------

class TestCreateTrip:

    def test_create_trip(self, client):
        data = post(client, "create", {
            "name": "Summer in Europe",
            "start_date": "2027-07-12",
            "end_date": "2027-07-18",
        }, 201)

        assert data["trip"]["name"] == "Summer in Europe"
        assert data["trip"]["duration"] == 7
        assert len(data["trip"]["days"]) == 7
        assert data["summary"]["planned_days"] == 0

    def test_create_with_notes(self, client):
        data = post(client, "create", {
            "name": "Holiday",
            "start_date": "2027-07-12",
            "end_date": "2027-07-18",
            "notes": "Summer holiday",
        }, 201)

        assert data["trip"]["notes"] == "Summer holiday"

    def test_single_day_trip(self, client):
        data = post(client, "create", {
            "name": "Day trip",
            "start_date": "2027-07-12",
            "end_date": "2027-07-12",
        }, 201)

        assert data["trip"]["duration"] == 1

    def test_maximum_duration(self, client):
        data = post(client, "create", {
            "name": "Long holiday",
            "start_date": "2027-01-01",
            "end_date": "2027-03-31",
        }, 201)

        assert data["trip"]["duration"] == 90

    @pytest.mark.parametrize("field, value", [
        ("name", ""),
        ("name", None),
        ("name", 123),
        ("name", "A" * 101),
        ("start_date", "invalid"),
        ("start_date", "2027-02-29"),
        ("end_date", "2027-07-01"),
        ("end_date", "2028-01-01"),
        ("notes", "A" * 2001),
        ("notes", None),
    ])
    def test_invalid_creation(
        self, client, field, value
    ):
        payload = {
            "name": "Holiday",
            "start_date": "2027-07-12",
            "end_date": "2027-07-18",
        }

        payload[field] = value

        post(client, "create", payload, 400)

    def test_unique_trip_ids(self, client):
        payload = {
            "name": "Holiday",
            "start_date": "2027-07-12",
            "end_date": "2027-07-18",
        }

        first = post(client, "create", payload, 201)
        second = post(client, "create", payload, 201)

        assert first["trip"]["id"] != second["trip"]["id"]


# ---------- Validate trip ----------

class TestValidateTrip:

    def test_valid_trip(self, client, planned_trip):
        data = post(client, "validate", {
            "trip": planned_trip
        })

        assert data["trip"] == planned_trip
        assert data["summary"] == get_trip_summary(
            planned_trip
        )

    def test_canonical_destination(
        self, client, planned_trip
    ):
        destination = planned_trip["days"][0]["destinations"][0]

        destination["name"] = "Fake name"
        destination["country"] = "Fake country"

        data = post(client, "validate", {
            "trip": planned_trip
        })

        result = data["trip"]["days"][0]["destinations"][0]

        assert result["name"] == "Andalusia"
        assert result["country"] == "Spain"

    @pytest.mark.parametrize("value", [
        None, [], {}, "invalid", 123
    ])
    def test_invalid_trip(self, client, value):
        post(client, "validate", {
            "trip": value
        }, 400)

    @pytest.mark.parametrize("field, value", [
        ("id", "invalid"),
        ("duration", 100),
        ("duration", True),
        ("days", []),
        ("days", None),
        ("name", ""),
        ("notes", "A" * 2001),
    ])
    def test_invalid_trip_fields(
        self, client, trip, field, value
    ):
        trip[field] = value

        post(client, "validate", {
            "trip": trip
        }, 400)


# ---------- Update trip ----------

class TestUpdateTrip:

    def test_rename(self, client, trip):
        data = post(client, "update", {
            "trip": trip,
            "name": "Italy and Spain",
        })

        assert data["trip"]["name"] == "Italy and Spain"
        assert data["trip"]["id"] == trip["id"]

    def test_update_notes(self, client, trip):
        data = post(client, "update", {
            "trip": trip,
            "notes": "New notes",
        })

        assert data["trip"]["notes"] == "New notes"

    def test_extend_dates(self, client, planned_trip):
        data = post(client, "update", {
            "trip": planned_trip,
            "end_date": "2027-07-20",
        })

        assert data["trip"]["duration"] == 9
        assert data["trip"]["days"][0] == planned_trip["days"][0]

    def test_change_start_date(
        self, client, planned_trip
    ):
        data = post(client, "update", {
            "trip": planned_trip,
            "start_date": "2027-07-11",
        })

        assert data["trip"]["duration"] == 8

        day = data["trip"]["days"][1]

        assert day["date"] == "2027-07-12"
        assert day["destinations"][0]["id"] == "ES61"

    def test_prevent_data_loss(
        self, client, planned_trip
    ):
        post(client, "update", {
            "trip": planned_trip,
            "start_date": "2027-07-14",
        }, 400)

    def test_confirm_discard(
        self, client, planned_trip
    ):
        data = post(client, "update", {
            "trip": planned_trip,
            "start_date": "2027-07-14",
            "allow_discard": True,
        })

        assert data["trip"]["duration"] == 5
        assert data["summary"]["total_destinations"] == 0

    def test_multiple_updates(self, client, trip):
        data = post(client, "update", {
            "trip": trip,
            "name": "Updated holiday",
            "end_date": "2027-07-20",
            "notes": "Updated notes",
        })

        assert data["trip"]["name"] == "Updated holiday"
        assert data["trip"]["duration"] == 9
        assert data["trip"]["notes"] == "Updated notes"

    @pytest.mark.parametrize("field, value", [
        ("name", ""),
        ("name", None),
        ("notes", 123),
        ("start_date", "invalid"),
        ("end_date", "2027-07-01"),
        ("end_date", "2028-01-01"),
    ])
    def test_invalid_update(
        self, client, trip, field, value
    ):
        post(client, "update", {
            "trip": trip,
            field: value,
        }, 400)

    def test_invalid_discard_flag(self, client, trip):
        post(client, "update", {
            "trip": trip,
            "end_date": "2027-07-20",
            "allow_discard": "true",
        }, 400)


# ---------- Destination management ----------

class TestDestinations:

    def test_add_region(self, client, trip):
        data = post(client, "destination", {
            "trip": trip,
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
        })

        assert data["summary"]["total_destinations"] == 1
        assert data["summary"]["countries"] == ["Spain"]

    def test_add_city(self, client, store, trip):
        city = store.cities[0]

        data = post(client, "destination", {
            "trip": trip,
            "action": "add",
            "day_number": 1,
            "kind": "city",
            "destination_id": city["id"],
        })

        assert data["summary"]["city_count"] == 1

        destination = data["trip"]["days"][0]["destinations"][0]

        assert destination["name"] == city["name"]

    def test_remove_region(self, client, planned_trip):
        data = post(client, "destination", {
            "trip": planned_trip,
            "action": "remove",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
        })

        assert data["trip"]["days"][0]["destinations"] == []
        assert data["summary"]["total_destinations"] == 1
        assert data["summary"]["total_activities"] == 0

    def test_move_region(self, client, planned_trip):
        data = post(client, "destination", {
            "trip": planned_trip,
            "action": "move",
            "from_day": 1,
            "to_day": 3,
            "kind": "region",
            "destination_id": "ES61",
        })

        assert data["trip"]["days"][0]["destinations"] == []

        destination = data["trip"]["days"][2]["destinations"][0]

        assert destination["id"] == "ES61"
        assert destination["activities"] == [
            "Visit Alhambra"
        ]

    def test_reorder(self, client, store, planned_trip):
        planned_trip = add_destination(
            store, planned_trip, 1, "region", "ITI1"
        )

        data = post(client, "destination", {
            "trip": planned_trip,
            "action": "reorder",
            "day_number": 1,
            "old_position": 0,
            "new_position": 1,
        })

        destinations = data["trip"]["days"][0]["destinations"]

        assert [
            destination["id"]
            for destination in destinations
        ] == ["ITI1", "ES61"]

    def test_duplicate_destination(
        self, client, planned_trip
    ):
        post(client, "destination", {
            "trip": planned_trip,
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
        }, 400)

    def test_same_destination_different_days(
        self, client, planned_trip
    ):
        data = post(client, "destination", {
            "trip": planned_trip,
            "action": "add",
            "day_number": 3,
            "kind": "region",
            "destination_id": "ES61",
        })

        assert data["summary"]["total_destinations"] == 3
        assert data["summary"]["unique_destinations"] == 2

    @pytest.mark.parametrize("field, value", [
        ("action", "unknown"),
        ("action", None),
        ("day_number", 0),
        ("day_number", 8),
        ("day_number", True),
        ("day_number", "1"),
        ("kind", "country"),
        ("kind", None),
        ("destination_id", "INVALID"),
        ("destination_id", None),
    ])
    def test_invalid_destination_request(
        self, client, trip, field, value
    ):
        payload = {
            "trip": trip,
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
        }

        payload[field] = value

        post(client, "destination", payload, 400)

    def test_remove_missing_destination(self, client, trip):
        post(client, "destination", {
            "trip": trip,
            "action": "remove",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
        }, 400)

    def test_move_to_invalid_day(
        self, client, planned_trip
    ):
        post(client, "destination", {
            "trip": planned_trip,
            "action": "move",
            "from_day": 1,
            "to_day": 100,
            "kind": "region",
            "destination_id": "ES61",
        }, 400)

    def test_move_duplicate(
        self, client, store, planned_trip
    ):
        planned_trip = add_destination(
            store, planned_trip, 3, "region", "ES61"
        )

        post(client, "destination", {
            "trip": planned_trip,
            "action": "move",
            "from_day": 1,
            "to_day": 3,
            "kind": "region",
            "destination_id": "ES61",
        }, 400)

    @pytest.mark.parametrize("position", [
        -1, 1, 100, True, "0"
    ])
    def test_invalid_reorder(
        self, client, planned_trip, position
    ):
        post(client, "destination", {
            "trip": planned_trip,
            "action": "reorder",
            "day_number": 1,
            "old_position": 0,
            "new_position": position,
        }, 400)


# ---------- Activity management ----------

class TestActivities:

    def test_add_activity(self, client, planned_trip):
        data = post(client, "activity", {
            "trip": planned_trip,
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "activity": "Explore Seville",
        })

        assert data["summary"]["total_activities"] == 2

    def test_remove_activity(self, client, planned_trip):
        data = post(client, "activity", {
            "trip": planned_trip,
            "action": "remove",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "activity_index": 0,
        })

        assert data["summary"]["total_activities"] == 0

    @pytest.mark.parametrize("activity", [
        "",
        " ",
        None,
        123,
        "A" * 201,
        "Visit Alhambra",
        "visit alhambra",
    ])
    def test_invalid_activity(
        self, client, planned_trip, activity
    ):
        post(client, "activity", {
            "trip": planned_trip,
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "activity": activity,
        }, 400)

    @pytest.mark.parametrize("index", [
        -1, 1, 100, True, None, "0"
    ])
    def test_invalid_activity_index(
        self, client, planned_trip, index
    ):
        post(client, "activity", {
            "trip": planned_trip,
            "action": "remove",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "activity_index": index,
        }, 400)

    def test_unknown_activity_action(
        self, client, planned_trip
    ):
        post(client, "activity", {
            "trip": planned_trip,
            "action": "unknown",
        }, 400)

    def test_missing_destination(self, client, trip):
        post(client, "activity", {
            "trip": trip,
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "activity": "Visit Alhambra",
        }, 400)


# ---------- Notes management ----------

class TestNotes:

    def test_trip_notes(self, client, trip):
        data = post(client, "notes", {
            "trip": trip,
            "scope": "trip",
            "notes": "Summer holiday",
        })

        assert data["trip"]["notes"] == "Summer holiday"

    def test_day_notes(self, client, trip):
        data = post(client, "notes", {
            "trip": trip,
            "scope": "day",
            "day_number": 1,
            "notes": "Rest day",
        })

        assert data["trip"]["days"][0]["notes"] == "Rest day"
        assert data["summary"]["planned_days"] == 1

    def test_destination_notes(
        self, client, planned_trip
    ):
        data = post(client, "notes", {
            "trip": planned_trip,
            "scope": "destination",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "notes": "Book tickets",
        })

        destination = data["trip"]["days"][0]["destinations"][0]

        assert destination["notes"] == "Book tickets"

    def test_clear_notes(self, client, trip):
        trip["notes"] = "Previous notes"

        data = post(client, "notes", {
            "trip": trip,
            "scope": "trip",
            "notes": "",
        })

        assert data["trip"]["notes"] == ""

    @pytest.mark.parametrize("scope", [
        "trip", "day", "destination"
    ])
    @pytest.mark.parametrize("notes", [
        None, 123, "A" * 2001
    ])
    def test_invalid_notes(
        self, client, planned_trip, scope, notes
    ):
        post(client, "notes", {
            "trip": planned_trip,
            "scope": scope,
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "notes": notes,
        }, 400)

    def test_unknown_scope(self, client, trip):
        post(client, "notes", {
            "trip": trip,
            "scope": "unknown",
            "notes": "Test",
        }, 400)

    def test_invalid_day(self, client, trip):
        post(client, "notes", {
            "trip": trip,
            "scope": "day",
            "day_number": 100,
            "notes": "Test",
        }, 400)

    def test_missing_destination(self, client, trip):
        post(client, "notes", {
            "trip": trip,
            "scope": "destination",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "notes": "Test",
        }, 400)


# ---------- Statistics ----------

class TestSummary:

    def test_empty_trip_summary(self, client, trip):
        data = post(client, "summary", {
            "trip": trip
        })

        summary = data["summary"]

        assert summary["total_days"] == 7
        assert summary["planned_days"] == 0
        assert summary["empty_days"] == 7
        assert summary["completion_percentage"] == 0

    def test_planned_trip_summary(
        self, client, planned_trip
    ):
        data = post(client, "summary", {
            "trip": planned_trip
        })

        summary = data["summary"]

        assert summary["country_count"] == 2
        assert summary["countries"] == ["Italy", "Spain"]
        assert summary["total_destinations"] == 2
        assert summary["total_activities"] == 1
        assert summary["planned_days"] == 2
        assert summary["completion_percentage"] == 28.6

    def test_python_api_consistency(
        self, client, planned_trip
    ):
        data = post(client, "summary", {
            "trip": planned_trip
        })

        assert data["summary"] == get_trip_summary(
            planned_trip
        )

    def test_invalid_trip_summary(self, client):
        post(client, "summary", {
            "trip": {}
        }, 400)


# ---------- Saved trip validation ----------

class TestSavedTrips:

    def test_empty_collection(self, client):
        data = post(client, "validate-saved", {
            "trips": []
        })

        assert data["count"] == 0
        assert data["trips"] == []

    def test_single_trip(self, client, planned_trip):
        data = post(client, "validate-saved", {
            "trips": [planned_trip]
        })

        assert data["count"] == 1
        assert data["trips"] == [planned_trip]

    def test_multiple_trips(self, client, trip):
        second = create_trip(
            "Italy Holiday",
            "2027-08-01",
            "2027-08-07",
        )

        data = post(client, "validate-saved", {
            "trips": [trip, second]
        })

        assert data["count"] == 2
        assert data["trips"] == [trip, second]

    def test_duplicate_ids(self, client, trip):
        post(client, "validate-saved", {
            "trips": [trip, trip]
        }, 400)

    def test_maximum_saved_trips(self, client):
        trips = [
            create_trip(
                f"Trip {i}",
                "2027-07-12",
                "2027-07-12",
            )
            for i in range(30)
        ]

        data = post(client, "validate-saved", {
            "trips": trips
        })

        assert data["count"] == 30

    def test_excessive_saved_trips(self, client, trip):
        post(client, "validate-saved", {
            "trips": [trip] * 31
        }, 400)

    @pytest.mark.parametrize("value", [
        None, {}, "invalid", 123
    ])
    def test_invalid_collection(self, client, value):
        post(client, "validate-saved", {
            "trips": value
        }, 400)

    def test_invalid_trip_in_collection(self, client, trip):
        post(client, "validate-saved", {
            "trips": [trip, {}]
        }, 400)


# ---------- Cross-endpoint consistency ----------

class TestIntegrationConsistency:

    @pytest.mark.parametrize("endpoint", [
        "validate",
        "update",
        "destination",
        "activity",
        "notes",
        "summary",
    ])
    def test_invalid_trip_rejected(
        self, client, endpoint
    ):
        post(client, endpoint, {
            "trip": {"id": "invalid"}
        }, 400)

    def test_stateless_api(self, client, trip):
        original = deepcopy(trip)

        updated = post(client, "destination", {
            "trip": trip,
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
        })

        assert updated["summary"]["total_destinations"] == 1

        unchanged = post(client, "validate", {
            "trip": original
        })

        assert unchanged["trip"] == original
        assert unchanged["summary"]["total_destinations"] == 0

    def test_complete_trip_workflow(self, client):
        data = post(client, "create", {
            "name": "European Adventure",
            "start_date": "2027-07-12",
            "end_date": "2027-07-18",
        }, 201)

        data = post(client, "destination", {
            "trip": data["trip"],
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
        })

        data = post(client, "activity", {
            "trip": data["trip"],
            "action": "add",
            "day_number": 1,
            "kind": "region",
            "destination_id": "ES61",
            "activity": "Visit Alhambra",
        })

        data = post(client, "notes", {
            "trip": data["trip"],
            "scope": "day",
            "day_number": 2,
            "notes": "Rest day",
        })

        data = post(client, "update", {
            "trip": data["trip"],
            "name": "Summer in Europe",
        })

        trip = data["trip"]

        assert trip["name"] == "Summer in Europe"
        assert data["summary"]["total_destinations"] == 1
        assert data["summary"]["total_activities"] == 1
        assert data["summary"]["planned_days"] == 2

        summary = post(client, "summary", {
            "trip": trip
        })

        assert summary["summary"] == data["summary"]

        saved = post(client, "validate-saved", {
            "trips": [trip]
        })

        assert saved["trips"][0] == trip
