"""EuropeTravel web application.

Run locally with:  flask run   (or: python app.py)
"""
from flask import Flask, jsonify, render_template, request

import matcher
import similar
from store import Store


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
    values = {name: matcher.feature_value(region, name, month) for name in matcher.FILTERS}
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
                "level_label": matcher.FILTERS[name]["levels"].get(matcher.level_of(value)),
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
        return jsonify({"status": "ok", "regions": len(store.regions)})

    @app.get("/api/meta")
    def meta():
        """What the filter panel needs to draw itself."""
        return jsonify({
            "filters": [
                {"name": name, "label": spec["label"], "levels": spec["levels"], "seasonal": spec["seasonal"]}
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
            return jsonify({"error": "Send a JSON object with 'filters' and an optional 'month'."}), 400
        try:
            results = matcher.score_all(
                store.regions,
                body.get("filters", {}),
                body.get("month"),
                origin=body.get("origin"),
                max_km=body.get("max_km"),
                countries=body.get("countries"),
            )
        except matcher.FilterError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"results": results})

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
            return jsonify({"error": f"No region with id '{region_id}'."}), 404
        month = request.args.get("month", type=int)
        if month is not None and not 1 <= month <= 12:
            return jsonify({"error": "'month' must be a number from 1 to 12."}), 400
        return jsonify(region_payload(region, month, store.cities_in(region["id"])))

    @app.post("/api/regions/<region_id>/year")
    def region_year(region_id):
        """How well one region fits the chosen filters in each month."""
        region = store.region(region_id.upper())
        if region is None:
            return jsonify({"error": f"No region with id '{region_id}'."}), 404
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({"error": "Send a JSON object with 'filters'."}), 400
        filters = body.get("filters", {})
        try:
            scores = matcher.score_by_month(region, filters)
        except matcher.FilterError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"id": region["id"], "scores": scores, "seasonal": matcher.is_seasonal(filters)})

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
        return jsonify({"cities": [city_brief(city) for city in store.cities]})

    @app.get("/api/cities/<city_id>")
    def city_detail(city_id):
        city = store.city(city_id.lower())
        if city is None:
            return jsonify({"error": f"No city with id '{city_id}'."}), 404
        region = store.region(city["region_id"]) or {}
        return jsonify({
            **city,
            "region_name": region.get("name", city["region_id"]),
            "country_name": region.get("country_name", ""),
            "places": store.places_in(city["id"]),
        })

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": f"There is no API address '{request.path}'."}), 404
        return error

    @app.errorhandler(405)
    def wrong_method(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": f"'{request.path}' does not accept {request.method} requests."}), 405
        return error

    @app.errorhandler(500)
    def server_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "The server hit a problem. Look at the terminal running Flask for details."}), 500
        return error

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
