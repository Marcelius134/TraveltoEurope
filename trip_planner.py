
"""Personal trip planning and itinerary validation."""

from datetime import date, timedelta
from uuid import uuid4
from copy import deepcopy


MAX_TRIP_DAYS = 90
MAX_TRIP_NAME = 100
MAX_NOTES = 2000
MAX_DESTINATIONS_PER_DAY = 10
MAX_ACTIVITIES_PER_DESTINATION = 20
MAX_ACTIVITY_LENGTH = 200
MAX_SAVED_TRIPS = 30


class TripPlannerError(ValueError):
    """Raised when trip planning data is invalid."""


# ---------- Basic validation ----------

def validate_text(value, field, max_length, required=False):
    """Validate and normalize a text field."""

    if not isinstance(value, str):
        raise TripPlannerError(
            f"{field} must be a string."
        )

    value = value.strip()

    if required and not value:
        raise TripPlannerError(
            f"{field} is required."
        )

    if len(value) > max_length:
        raise TripPlannerError(
            f"{field} must not exceed "
            f"{max_length} characters."
        )

    return value


def parse_date(value, field="Date"):
    """Convert an ISO date string into a date object."""

    if not isinstance(value, str):
        raise TripPlannerError(
            f"{field} must use YYYY-MM-DD format."
        )

    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise TripPlannerError(
            f"{field} must be a valid date "
            "in YYYY-MM-DD format."
        ) from error

    if parsed.isoformat() != value:
        raise TripPlannerError(
            f"{field} must use YYYY-MM-DD format."
        )

    return parsed


def validate_trip_dates(start_date, end_date):
    """Validate dates and calculate inclusive duration."""

    start = parse_date(start_date, "Start date")
    end = parse_date(end_date, "End date")

    if end < start:
        raise TripPlannerError(
            "End date cannot be before start date."
        )

    duration = (end - start).days + 1

    if duration > MAX_TRIP_DAYS:
        raise TripPlannerError(
            f"A trip cannot exceed {MAX_TRIP_DAYS} days."
        )

    return start, end, duration


# ---------- Daily itinerary ----------

def generate_trip_days(start_date, end_date):
    """Generate an empty itinerary for every trip day."""

    start, _, duration = validate_trip_dates(
        start_date,
        end_date,
    )

    return [
        {
            "day_number": index + 1,
            "date": (
                start + timedelta(days=index)
            ).isoformat(),
            "destinations": [],
            "notes": "",
        }
        for index in range(duration)
    ]


# ---------- Trip creation ----------

def create_trip(name, start_date, end_date, notes=""):
    """Create a new personal trip."""

    name = validate_text(
        name,
        "Trip name",
        MAX_TRIP_NAME,
        required=True,
    )

    notes = validate_text(
        notes,
        "Trip notes",
        MAX_NOTES,
    )

    start, end, duration = validate_trip_dates(
        start_date,
        end_date,
    )

    return {
        "id": str(uuid4()),
        "name": name,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "duration": duration,
        "notes": notes,
        "days": generate_trip_days(
            start.isoformat(),
            end.isoformat(),
        ),
    }


# ---------- Destination lookup ----------

def resolve_destination(store, kind, destination_id):
    """Resolve a destination using existing project data."""

    if kind not in ("region", "city"):
        raise TripPlannerError(
            "Destination type must be region or city."
        )

    destination_id = validate_text(
        destination_id,
        "Destination ID",
        100,
        required=True,
    )

    if kind == "region":
        region = store.region(
            destination_id.upper()
        )

        if region is None:
            raise TripPlannerError(
                "Region not found."
            )

        return {
            "kind": "region",
            "id": region["id"],
            "name": region["name"],
            "country": region["country_name"],
            "region_id": region["id"],
            "activities": [],
            "notes": "",
        }

    city = store.city(destination_id.lower())

    if city is None:
        raise TripPlannerError(
            "City not found."
        )

    region = store.region(
        city["region_id"]
    ) or {}

    return {
        "kind": "city",
        "id": city["id"],
        "name": city["name"],
        "country": region.get(
            "country_name", ""
        ),
        "region_id": city["region_id"],
        "activities": [],
        "notes": "",
    }


# ---------- Activity validation ----------

def validate_activities(activities):
    """Validate and normalize destination activities."""

    if not isinstance(activities, list):
        raise TripPlannerError(
            "Activities must be a list."
        )

    if len(activities) > MAX_ACTIVITIES_PER_DESTINATION:
        raise TripPlannerError(
            "Too many activities for one destination."
        )

    normalized = []
    seen = set()

    for activity in activities:
        activity = validate_text(
            activity,
            "Activity",
            MAX_ACTIVITY_LENGTH,
            required=True,
        )

        key = activity.casefold()

        if key in seen:
            raise TripPlannerError(
                "Duplicate activities are not allowed."
            )

        seen.add(key)
        normalized.append(activity)

    return normalized


# ---------- Destination validation ----------

def validate_destination(store, destination):
    """Validate destination details against the store."""

    if not isinstance(destination, dict):
        raise TripPlannerError(
            "Destination must be an object."
        )

    resolved = resolve_destination(
        store,
        destination.get("kind"),
        destination.get("id"),
    )

    resolved["activities"] = validate_activities(
        destination.get("activities", [])
    )

    resolved["notes"] = validate_text(
        destination.get("notes", ""),
        "Destination notes",
        MAX_NOTES,
    )

    return resolved


def validate_day_destinations(store, destinations):
    """Validate all destinations assigned to one day."""

    if not isinstance(destinations, list):
        raise TripPlannerError(
            "Destinations must be a list."
        )

    if len(destinations) > MAX_DESTINATIONS_PER_DAY:
        raise TripPlannerError(
            "Too many destinations for one day."
        )

    normalized = []
    seen = set()

    for destination in destinations:
        resolved = validate_destination(
            store,
            destination,
        )

        key = (
            resolved["kind"],
            resolved["id"],
        )

        if key in seen:
            raise TripPlannerError(
                "Duplicate destinations are not "
                "allowed on the same day."
            )

        seen.add(key)
        normalized.append(resolved)

    return normalized

# ---------- Itinerary management ----------

def get_trip_day(trip, day_number):
    """Return a day using its one-based day number."""

    if type(day_number) is not int:
        raise TripPlannerError(
            "Day number must be an integer."
        )

    if not 1 <= day_number <= len(trip["days"]):
        raise TripPlannerError(
            "Day number is outside the trip."
        )

    return trip["days"][day_number - 1]


def get_destination_index(day, kind, destination_id):
    """Find a destination inside a daily itinerary."""

    if kind not in ("region", "city"):
        raise TripPlannerError(
            "Invalid destination type."
        )

    destination_id = validate_text(
        destination_id,
        "Destination ID",
        100,
        required=True,
    )

    destination_id = (
        destination_id.upper()
        if kind == "region"
        else destination_id.lower()
    )

    for index, destination in enumerate(
        day["destinations"]
    ):
        if (
            destination["kind"] == kind
            and destination["id"] == destination_id
        ):
            return index

    raise TripPlannerError(
        "Destination not found in this day."
    )


def add_destination(
    store,
    trip,
    day_number,
    kind,
    destination_id,
):
    """Add a destination to a selected trip day."""

    updated = deepcopy(trip)
    day = get_trip_day(updated, day_number)

    destination = resolve_destination(
        store,
        kind,
        destination_id,
    )

    day["destinations"] = validate_day_destinations(
        store,
        day["destinations"] + [destination],
    )

    return updated


def remove_destination(
    trip,
    day_number,
    kind,
    destination_id,
):
    """Remove a destination from a selected day."""

    updated = deepcopy(trip)
    day = get_trip_day(updated, day_number)

    index = get_destination_index(
        day,
        kind,
        destination_id,
    )

    day["destinations"].pop(index)

    return updated


def move_destination(
    store,
    trip,
    from_day,
    to_day,
    kind,
    destination_id,
):
    """Move a destination between itinerary days."""

    updated = deepcopy(trip)

    source = get_trip_day(updated, from_day)
    target = get_trip_day(updated, to_day)

    index = get_destination_index(
        source,
        kind,
        destination_id,
    )

    if from_day == to_day:
        return updated

    destination = source["destinations"][index]

    target["destinations"] = validate_day_destinations(
        store,
        target["destinations"] + [destination],
    )

    source["destinations"].pop(index)

    return updated


def reorder_destination(
    trip,
    day_number,
    old_position,
    new_position,
):
    """Change the destination order within a day.

    Positions are zero-based.
    """

    updated = deepcopy(trip)
    day = get_trip_day(updated, day_number)

    destinations = day["destinations"]
    count = len(destinations)

    for position in (old_position, new_position):
        if (
            type(position) is not int
            or not 0 <= position < count
        ):
            raise TripPlannerError(
                "Invalid destination position."
            )

    destination = destinations.pop(old_position)
    destinations.insert(new_position, destination)

    return updated

# ---------- Trip editing ----------

def rename_trip(trip, name):
    """Change the trip name."""

    updated = deepcopy(trip)

    updated["name"] = validate_text(
        name,
        "Trip name",
        MAX_TRIP_NAME,
        required=True,
    )

    return updated


def update_trip_dates(
    trip,
    start_date,
    end_date,
    allow_discard=False,
):
    """Update trip dates while preserving overlapping days."""

    if type(allow_discard) is not bool:
        raise TripPlannerError(
            "allow_discard must be a boolean."
        )

    start, end, duration = validate_trip_dates(
        start_date,
        end_date,
    )

    updated = deepcopy(trip)

    previous_days = {
        day["date"]: day
        for day in updated["days"]
    }

    new_days = generate_trip_days(
        start.isoformat(),
        end.isoformat(),
    )

    new_dates = {
        day["date"]
        for day in new_days
    }

    removed_days = [
        day
        for day in updated["days"]
        if day["date"] not in new_dates
        and (
            day["destinations"]
            or day["notes"]
        )
    ]

    if removed_days and not allow_discard:
        raise TripPlannerError(
            "Changing these dates would remove "
            "planned destinations or notes."
        )

    for day in new_days:
        previous = previous_days.get(day["date"])

        if previous is not None:
            day["destinations"] = previous["destinations"]
            day["notes"] = previous["notes"]

    updated["start_date"] = start.isoformat()
    updated["end_date"] = end.isoformat()
    updated["duration"] = duration
    updated["days"] = new_days

    return updated



# ---------- Activities and notes ----------

def add_activity(trip, day_number, kind, destination_id, activity):
    """Add an activity to a destination."""
    updated = deepcopy(trip)
    day = get_trip_day(updated, day_number)
    index = get_destination_index(day, kind, destination_id)
    destination = day["destinations"][index]

    destination["activities"] = validate_activities(
        destination["activities"] + [activity]
    )

    return updated


def remove_activity(trip, day_number, kind, destination_id, activity_index):
    """Remove an activity by its zero-based index."""
    updated = deepcopy(trip)
    day = get_trip_day(updated, day_number)
    index = get_destination_index(day, kind, destination_id)
    activities = day["destinations"][index]["activities"]

    if type(activity_index) is not int or not 0 <= activity_index < len(activities):
        raise TripPlannerError("Invalid activity index.")

    activities.pop(activity_index)
    return updated


def update_trip_notes(trip, notes):
    """Update general trip notes."""
    updated = deepcopy(trip)
    updated["notes"] = validate_text(notes, "Trip notes", MAX_NOTES)
    return updated


def update_day_notes(trip, day_number, notes):
    """Update notes for a specific itinerary day."""
    updated = deepcopy(trip)
    day = get_trip_day(updated, day_number)
    day["notes"] = validate_text(notes, "Day notes", MAX_NOTES)
    return updated


def update_destination_notes(trip, day_number, kind, destination_id, notes):
    """Update notes for a selected destination."""
    updated = deepcopy(trip)
    day = get_trip_day(updated, day_number)
    index = get_destination_index(day, kind, destination_id)

    day["destinations"][index]["notes"] = validate_text(
        notes, "Destination notes", MAX_NOTES
    )

    return updated


# ---------- Trip statistics ----------

def get_trip_summary(trip):
    """Calculate itinerary statistics without modifying the trip."""

    countries = set()
    regions = set()
    cities = set()
    unique_destinations = set()

    total_destinations = 0
    total_activities = 0
    planned_days = 0
    days_with_notes = 0

    for day in trip["days"]:
        destinations = day["destinations"]

        if destinations or day["notes"].strip():
            planned_days += 1

        if day["notes"].strip():
            days_with_notes += 1

        for destination in destinations:
            total_destinations += 1

            unique_destinations.add(
                (destination["kind"], destination["id"])
            )

            if destination["country"]:
                countries.add(destination["country"])

            if destination["region_id"]:
                regions.add(destination["region_id"])

            if destination["kind"] == "city":
                cities.add(destination["id"])

            total_activities += len(
                destination["activities"]
            )

    total_days = len(trip["days"])
    empty_days = total_days - planned_days

    completion_percentage = (
        round(planned_days / total_days * 100, 1)
        if total_days else 0.0
    )

    return {
        "total_days": total_days,
        "country_count": len(countries),
        "countries": sorted(countries),
        "region_count": len(regions),
        "city_count": len(cities),
        "total_destinations": total_destinations,
        "unique_destinations": len(unique_destinations),
        "total_activities": total_activities,
        "planned_days": planned_days,
        "empty_days": empty_days,
        "days_with_notes": days_with_notes,
        "completion_percentage": completion_percentage,
    }


# ---------- Complete trip validation ----------

def validate_trip_id(value):
    """Validate and normalize a trip UUID."""

    from uuid import UUID

    if not isinstance(value, str):
        raise TripPlannerError("Trip ID must be a string.")

    try:
        parsed = UUID(value)
    except ValueError as error:
        raise TripPlannerError(
            "Trip ID must be a valid UUID."
        ) from error

    return str(parsed)


def validate_trip(store, trip):
    """Validate and normalize a complete trip object."""

    if not isinstance(trip, dict):
        raise TripPlannerError(
            "Trip must be an object."
        )

    trip_id = validate_trip_id(
        trip.get("id")
    )

    name = validate_text(
        trip.get("name"),
        "Trip name",
        MAX_TRIP_NAME,
        required=True,
    )

    notes = validate_text(
        trip.get("notes", ""),
        "Trip notes",
        MAX_NOTES,
    )

    start, end, duration = validate_trip_dates(
        trip.get("start_date"),
        trip.get("end_date"),
    )

    supplied_duration = trip.get("duration")

    if (
        type(supplied_duration) is not int
        or supplied_duration != duration
    ):
        raise TripPlannerError(
            "Trip duration does not match its dates."
        )

    days = trip.get("days")

    if not isinstance(days, list):
        raise TripPlannerError(
            "Trip days must be a list."
        )

    if len(days) != duration:
        raise TripPlannerError(
            "Number of days does not match trip duration."
        )

    expected_days = generate_trip_days(
        start.isoformat(),
        end.isoformat(),
    )

    normalized_days = []

    for expected, supplied in zip(expected_days, days):

        if not isinstance(supplied, dict):
            raise TripPlannerError(
                "Each trip day must be an object."
            )

        day_number = supplied.get("day_number")

        if (
            type(day_number) is not int
            or day_number != expected["day_number"]
        ):
            raise TripPlannerError(
                "Trip day numbers must be sequential."
            )

        if supplied.get("date") != expected["date"]:
            raise TripPlannerError(
                "Trip day date does not match its position."
            )

        day_notes = validate_text(
            supplied.get("notes", ""),
            "Day notes",
            MAX_NOTES,
        )

        destinations = validate_day_destinations(
            store,
            supplied.get("destinations"),
        )

        normalized_days.append({
            "day_number": expected["day_number"],
            "date": expected["date"],
            "destinations": destinations,
            "notes": day_notes,
        })

    return {
        "id": trip_id,
        "name": name,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "duration": duration,
        "notes": notes,
        "days": normalized_days,
    }


def validate_saved_trips(store, trips):
    """Validate a collection of locally saved trips."""

    if not isinstance(trips, list):
        raise TripPlannerError(
            "Saved trips must be a list."
        )

    if len(trips) > MAX_SAVED_TRIPS:
        raise TripPlannerError(
            f"Cannot save more than {MAX_SAVED_TRIPS} trips."
        )

    normalized = []
    seen_ids = set()

    for trip in trips:

        validated = validate_trip(store, trip)

        if validated["id"] in seen_ids:
            raise TripPlannerError(
                "Duplicate trip IDs are not allowed."
            )

        seen_ids.add(validated["id"])
        normalized.append(validated)

    return normalized
