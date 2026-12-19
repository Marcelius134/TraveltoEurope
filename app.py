
"""EuropeTravel web application.

Run locally with: flask run (or: python app.py)
"""
from comparison_pdf import generate_comparison_pdf
from flask import Flask, jsonify, render_template, request, Response
import matcher
import preset_matcher
from store import Store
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
            "region_count": len(store.regions),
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

            if preset_id is not None:
                results = preset_matcher.score_preset_all(
                    store.regions,
                    preset_id,
                    month,
                )

            else:
                results = matcher.score_all(
                    store.regions,
                    filters,
                    month,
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
        """Names for tooltips and the results list."""
        return jsonify({
            "regions": [
                {
                    "id": region["id"],
                    "name": region["name"],
                    "country_name": region["country_name"],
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
