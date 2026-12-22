
"""EuropeTravel web application.

Run locally with: flask run (or: python app.py)
"""
from comparison_pdf import generate_comparison_pdf
from flask import Flask, jsonify, render_template, request, Response
import matcher
import similar
import preset_matcher
import trip_planner as planner
from trip_planner_pdf import generate_trip_pdf
from store import Store
from ai_routes import create_ai_blueprint
from comparison_export import generate_comparison_csv
from search import search_destinations
from presets import (
    get_presets,
    get_preset,
    is_valid_month,
    resolve_preset_month,
    get_season_status,
)

def validate_preset_request(body):
    """Validate filters and the optional travel profile."""

    filters, month = matcher.validate(
        body.get("filters", {}),
        body.get("month"),
    )

    preset_id = body.get("preset_id")

    if preset_id is None:
        return filters, month, None

    if not isinstance(preset_id, str):
        raise matcher.FilterError(
            "'preset_id' must be a string or null."
        )

    preset = get_preset(preset_id)

    if preset is None:
        raise matcher.FilterError(
            f"Unknown travel preset '{preset_id}'."
        )

    if filters != preset["filters"]:
        raise matcher.FilterError(
            "Filters do not match the selected travel preset."
        )

    return filters, month, preset_id

def city_brief(city):
    """The few fields the map and the city lists need."""
    return {
        "id": city["id"],
        "name": city["name"],
        "region_id": city["region_id"],
        "lat": city["lat"],
        "lon": city["lon"],
        "population": city["population"],
        "has_notes": bool(city["summary"]),
    }


def region_payload(region, month=None, cities=()):
    """Everything the region card shows."""
    values = {
        name: matcher.feature_value(region, name, month)
        for name in matcher.FILTERS
    }

    return {
        "id": region["id"],
        "name": region["name"],
        "country_name": region["country_name"],
        "centroid": region["centroid"],
        "summary": region["summary"] or matcher.describe(region),
        "summary_is_generated": region["summary"] is None,
        "highlights": region["highlights"],
        "climate": region["climate"],
        "levels": {
            name: {
                "label": matcher.FILTERS[name]["label"],
                "value": None if value is None else round(value, 2),
                "level": matcher.level_of(value),
                "level_label": matcher.FILTERS[name]["levels"].get(
                    matcher.level_of(value)
                ),
            }
            for name, value in values.items()
        },
        "sources": region["sources"],
        "cities": [city_brief(city) for city in cities],
    }


def create_app(store=None):
    app = Flask(__name__)
    app.json.sort_keys = False
    store = store or Store()
            app.register_blueprint(create_ai_blueprint(store))

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify({
            "status": "ok",
            "regions": len(store.regions),
        })

    @app.get("/api/meta")
    def meta():
        """What the filter panel needs to draw itself."""
        return jsonify({
            "filters": [
                {
                    "name": name,
                    "label": spec["label"],
                    "levels": spec["levels"],
                    "seasonal": spec["seasonal"],
                }
                for name, spec in matcher.FILTERS.items()
            ],
            "months": matcher.MONTH_NAMES,
            "default_threshold": matcher.DEFAULT_THRESHOLD,
            "origins": [{"name": name, "label": spec["label"]} for name, spec in matcher.ORIGINS.items()],
            "distance": {
                "min": matcher.DISTANCE_MIN_KM,
                "max": matcher.DISTANCE_MAX_KM,
                "step": matcher.DISTANCE_STEP_KM,
                "default": matcher.DISTANCE_DEFAULT_KM,
            },
            "region_count": len(store.regions),
            "countries": matcher.country_list(store.regions),
        })


    @app.post("/api/match")
    def match():
        body = request.get_json(silent=True)

        if not isinstance(body, dict):
            return jsonify({
                "error": "Send a JSON object with 'filters' and an optional 'month'."
            }), 400

        try:
            filters, month, preset_id = (
                validate_preset_request(body)
            )

            origin = body.get("origin")
            max_km = body.get("max_km")
            countries = body.get("countries")

            if preset_id is not None:
                results = preset_matcher.score_preset_all(
                    store.regions,
                    preset_id,
                    month,
                )
                results = matcher.apply_limits(
                    results,
                    store.regions,
                    origin=origin,
                    max_km=max_km,
                    countries=countries,
                )

            else:
                results = matcher.score_all(
                    store.regions,
                    filters,
                    month,
                    origin=origin,
                    max_km=max_km,
                    countries=countries,
                )

        except matcher.FilterError as error:
            return jsonify({
                "error": str(error)
            }), 400

        return jsonify({"results": results})

    # ---------- Comparison CSV export ----------

    @app.post("/api/compare/export")
    def compare_export():
        """Download selected destination comparisons as CSV."""

        body = request.get_json(silent=True)

        if not isinstance(body, dict):
            return jsonify({
                "error": "Send a valid JSON object."
            }), 400

        try:
            filters, month, preset_id = (
                validate_preset_request(body)
            )

            content = generate_comparison_csv(
                store=store,
                region_ids=body.get("region_ids"),
                filters=filters,
                month=month,
                threshold=body.get(
                    "threshold",
                    matcher.DEFAULT_THRESHOLD,
                ),
                preset_id=preset_id,
                origin=body.get("origin"),
                max_km=body.get("max_km"),
                countries=body.get("countries"),
            )

        except (ValueError, TypeError) as error:
            return jsonify({
                "error": str(error)
            }), 400

        return Response(
            content.encode("utf-8"),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": (
                    'attachment; '
                    'filename="europe-travel-comparison.csv"'
                ),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.post("/api/compare/export/pdf")
    def compare_export_pdf():
        body = request.get_json(silent=True)

        if not isinstance(body, dict):
            return jsonify({
                "error": "Send a valid JSON object."
            }), 400

        try:
            filters, month, preset_id = validate_preset_request(body)

            content = generate_comparison_pdf(
                store=store,
                region_ids=body.get("region_ids"),
                filters=filters,
                month=month,
                threshold=body.get(
                    "threshold",
                    matcher.DEFAULT_THRESHOLD,
                ),
                preset_id=preset_id,
                origin=body.get("origin"),
                max_km=body.get("max_km"),
                countries=body.get("countries"),
            )

        except (ValueError, TypeError) as error:
            return jsonify({
                "error": str(error)
            }), 400

        return Response(
            content,
            content_type="application/pdf",
            headers={
                "Content-Disposition":
                    'attachment; filename="europe-travel-comparison.pdf"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    # ---------- Travel preference presets ----------

    @app.get("/api/presets")
    def preset_list():
        """Return all predefined travel preference profiles."""
        return jsonify({"presets": get_presets()})

    @app.get("/api/presets/<preset_id>")
    def preset_detail(preset_id):
        """Return a travel preference profile by ID."""
        preset = get_preset(preset_id)

        if preset is None:
            return jsonify({
                "error": "Preset not found."
            }), 404

        return jsonify(preset)

    @app.post("/api/presets/<preset_id>/season")
    def preset_season(preset_id):
        """Evaluate seasonal compatibility and recommend a month."""
        preset = get_preset(preset_id)

        if preset is None:
            return jsonify({
                "error": "Preset not found."
            }), 404

        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify({
                "error": "Invalid JSON body."
            }), 400

        month = data.get("month")

        if month is not None and not is_valid_month(month):
            return jsonify({
                "error": "Invalid month."
            }), 400

        return jsonify({
            "preset_id": preset_id,
            "selected_month": month,
            "resolved_month": resolve_preset_month(
                preset_id, month
            ),
            "season_status": get_season_status(
                preset_id, month
            ),
            "recommended_months": preset["recommended_months"],
            "season_label": preset["season_label"],
        })

    # ---------- Destination search ----------

    @app.get("/api/search")
    def search():
        """Search European regions and cities by name."""
        query = request.args.get("q", "").strip()

        if len(query) > 100:
            return jsonify({
                "error": "Search query must not exceed 100 characters."
            }), 400

        results = search_destinations(store, query)

        return jsonify({
            "query": query,
            "results": results,
        })

    # ---------- Regions ----------

    @app.get("/api/regions")
    def region_list():
        """Names for tooltips and the results list, and where to pin a saved region."""
        return jsonify({
            "regions": [
                {
                    "id": region["id"],
                    "name": region["name"],
                    "country_name": region["country_name"],
                    "centroid": region["centroid"],
                }
                for region in store.regions
            ]
        })

    @app.get("/api/regions/<region_id>")
    def region_detail(region_id):
        region = store.region(region_id.upper())

        if region is None:
            return jsonify({
                "error": f"No region with id '{region_id}'."
            }), 404

        month = request.args.get("month", type=int)

        if month is not None and not 1 <= month <= 12:
            return jsonify({
                "error": "'month' must be a number from 1 to 12."
            }), 400

        return jsonify(
            region_payload(
                region,
                month,
                store.cities_in(region["id"]),
            )
        )


    @app.post("/api/regions/<region_id>/year")
    def region_year(region_id):
        """Calculate monthly suitability for filters or a preset."""

        region = store.region(region_id.upper())

        if region is None:
            return jsonify({
                "error": f"No region with id '{region_id}'."
            }), 404

        body = request.get_json(silent=True)

        if not isinstance(body, dict):
            return jsonify({
                "error": "Send a JSON object with 'filters'."
            }), 400

        try:
            filters, _, preset_id = (
                validate_preset_request(body)
            )

            if preset_id is not None:
                scores = (
                    preset_matcher.score_preset_by_month(
                        region,
                        preset_id,
                    )
                )

            else:
                scores = matcher.score_by_month(
                    region,
                    filters,
                )

        except matcher.FilterError as error:
            return jsonify({
                "error": str(error)
            }), 400

        return jsonify({
            "id": region["id"],
            "scores": scores,
            "seasonal": matcher.is_seasonal(filters),
        })

    # ---------- Cities ----------

    @app.get("/api/regions/<region_id>/similar")
    def region_similar(region_id):
        """The regions most like this one, for "Regions like this" in the card."""
        region = store.region(region_id.upper())
        if region is None:
            return jsonify({"error": f"No region with id '{region_id}'."}), 404
        count = request.args.get("count", similar.DEFAULT_COUNT, type=int)
        if not 1 <= count <= similar.MAX_COUNT:
            return jsonify({"error": f"'count' must be a number from 1 to {similar.MAX_COUNT}."}), 400
        return jsonify({"id": region["id"], "similar": similar.most_similar(region, store.regions, count)})

    @app.get("/api/cities")
    def city_list():
        """Every city, briefly, for the dots on the map."""
        return jsonify({
            "cities": [
                city_brief(city)
                for city in store.cities
            ]
        })

    @app.get("/api/cities/<city_id>")
    def city_detail(city_id):
        city = store.city(city_id.lower())

        if city is None:
            return jsonify({
                "error": f"No city with id '{city_id}'."
            }), 404

        region = store.region(city["region_id"]) or {}

        return jsonify({
            **city,
            "region_name": region.get(
                "name", city["region_id"]
            ),
            "country_name": region.get("country_name", ""),
            "places": store.places_in(city["id"]),
        })

    # ---------- Personal Trip Planner ----------

    def trip_request():
        """Read and validate a JSON request body."""

        body = request.get_json(silent=True)

        if not isinstance(body, dict):
            raise planner.TripPlannerError(
                "Send a valid JSON object."
            )

        return body

    def trip_response(trip, status=200):
        """Return a validated trip and its current statistics."""

        validated = planner.validate_trip(store, trip)

        return jsonify({
            "trip": validated,
            "summary": planner.get_trip_summary(validated),
        }), status

    def trip_error(error):
        return jsonify({
            "error": str(error)
        }), 400

    # ---------- Create trip ----------

    @app.post("/api/trips/create")
    def trip_create():

        try:
            body = trip_request()

            trip = planner.create_trip(
                name=body.get("name"),
                start_date=body.get("start_date"),
                end_date=body.get("end_date"),
                notes=body.get("notes", ""),
            )

            return trip_response(trip, 201)

        except planner.TripPlannerError as error:
            return trip_error(error)

    # ---------- Validate trip ----------

    @app.post("/api/trips/validate")
    def trip_validate():

        try:
            body = trip_request()

            return trip_response(
                body.get("trip")
            )

        except planner.TripPlannerError as error:
            return trip_error(error)

    # ---------- Update trip ----------

    @app.post("/api/trips/update")
    def trip_update():

        try:
            body = trip_request()

            trip = planner.validate_trip(
                store, body.get("trip")
            )

            if "name" in body:
                trip = planner.rename_trip(
                    trip, body["name"]
                )

            if "start_date" in body or "end_date" in body:

                trip = planner.update_trip_dates(
                    trip,
                    body.get(
                        "start_date", trip["start_date"]
                    ),
                    body.get(
                        "end_date", trip["end_date"]
                    ),
                    allow_discard=body.get(
                        "allow_discard", False
                    ),
                )

            if "notes" in body:
                trip = planner.update_trip_notes(
                    trip, body["notes"]
                )

            return trip_response(trip)

        except planner.TripPlannerError as error:
            return trip_error(error)

    # ---------- Destination management ----------

    @app.post("/api/trips/destination")
    def trip_destination():

        try:
            body = trip_request()

            trip = planner.validate_trip(
                store, body.get("trip")
            )

            action = body.get("action")
            day = body.get("day_number")
            kind = body.get("kind")
            destination_id = body.get("destination_id")

            if action == "add":

                trip = planner.add_destination(
                    store,
                    trip,
                    day,
                    kind,
                    destination_id,
                )

            elif action == "remove":

                trip = planner.remove_destination(
                    trip,
                    day,
                    kind,
                    destination_id,
                )

            elif action == "move":

                trip = planner.move_destination(
                    store,
                    trip,
                    body.get("from_day"),
                    body.get("to_day"),
                    kind,
                    destination_id,
                )

            elif action == "reorder":

                trip = planner.reorder_destination(
                    trip,
                    day,
                    body.get("old_position"),
                    body.get("new_position"),
                )

            else:
                raise planner.TripPlannerError(
                    "Unknown destination action."
                )

            return trip_response(trip)

        except planner.TripPlannerError as error:
            return trip_error(error)

    # ---------- Activity management ----------

    @app.post("/api/trips/activity")
    def trip_activity():

        try:
            body = trip_request()

            trip = planner.validate_trip(
                store, body.get("trip")
            )

            action = body.get("action")
            day = body.get("day_number")
            kind = body.get("kind")
            destination_id = body.get("destination_id")

            if action == "add":

                trip = planner.add_activity(
                    trip,
                    day,
                    kind,
                    destination_id,
                    body.get("activity"),
                )

            elif action == "remove":

                trip = planner.remove_activity(
                    trip,
                    day,
                    kind,
                    destination_id,
                    body.get("activity_index"),
                )

            else:
                raise planner.TripPlannerError(
                    "Unknown activity action."
                )

            return trip_response(trip)

        except planner.TripPlannerError as error:
            return trip_error(error)

    # ---------- Notes management ----------

    @app.post("/api/trips/notes")
    def trip_notes():

        try:
            body = trip_request()

            trip = planner.validate_trip(
                store, body.get("trip")
            )

            scope = body.get("scope")
            notes = body.get("notes")

            if scope == "trip":

                trip = planner.update_trip_notes(
                    trip, notes
                )

            elif scope == "day":

                trip = planner.update_day_notes(
                    trip,
                    body.get("day_number"),
                    notes,
                )

            elif scope == "destination":

                trip = planner.update_destination_notes(
                    trip,
                    body.get("day_number"),
                    body.get("kind"),
                    body.get("destination_id"),
                    notes,
                )

            else:
                raise planner.TripPlannerError(
                    "Unknown notes scope."
                )

            return trip_response(trip)

        except planner.TripPlannerError as error:
            return trip_error(error)

    # ---------- Trip statistics ----------

    @app.post("/api/trips/summary")
    def trip_summary():

        try:
            body = trip_request()

            trip = planner.validate_trip(
                store, body.get("trip")
            )

            return jsonify({
                "summary": planner.get_trip_summary(trip)
            })

        except planner.TripPlannerError as error:
            return trip_error(error)

    # ---------- Validate saved trips ----------


    @app.post("/api/trips/export/pdf")
    def export_trip_pdf():
        """Download a personal travel itinerary as PDF."""

        try:
            body = trip_request()

            pdf = generate_trip_pdf(
                store,
                body.get("trip")
            )

            return Response(
                pdf,
                mimetype="application/pdf",
                headers={
                    "Content-Disposition":
                        'attachment; filename="europe-travel-itinerary.pdf"',
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                },
            )

        except planner.TripPlannerError as error:
            return trip_error(error)

    @app.post("/api/trips/validate-saved")
    def trip_validate_saved():

        try:
            body = trip_request()

            trips = planner.validate_saved_trips(
                store, body.get("trips")
            )

            return jsonify({
                "trips": trips,
                "count": len(trips),
            })

        except planner.TripPlannerError as error:
            return trip_error(error)


    # ---------- Error handlers ----------

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({
                "error": f"There is no API address '{request.path}'."
            }), 404

        return error

    @app.errorhandler(405)
    def wrong_method(error):
        if request.path.startswith("/api/"):
            return jsonify({
                "error": f"'{request.path}' does not accept {request.method} requests."
            }), 405

        return error

    @app.errorhandler(500)
    def server_error(error):
        if request.path.startswith("/api/"):
            return jsonify({
                "error": "The server hit a problem. Look at the terminal running Flask for details."
            }), 500

        return error

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
