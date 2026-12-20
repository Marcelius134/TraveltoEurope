import pytest

from app import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config.update(TESTING=True)
    return app.test_client()


def test_index_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"EuropeTravel" in response.data


def test_index_page_offers_both_themes(client):
    page = client.get("/").data
    assert b'data-theme-choice="night"' in page
    assert b'data-theme-choice="warm"' in page


def test_health(client):
    body = client.get("/api/health").get_json()
    assert body["status"] == "ok"
    assert body["regions"] > 300


def test_meta_lists_the_filters_in_panel_order(client):
    body = client.get("/api/meta").get_json()
    assert [f["name"] for f in body["filters"]] == [
        "temperature", "rainfall", "coast", "nature", "historic", "crowd",
    ]
    assert len(body["months"]) == 12
    assert body["default_threshold"] == 70


def test_match_scores_every_region(client):
    response = client.post("/api/match", json={"filters": {"coast": "high"}})
    results = response.get_json()["results"]
    assert response.status_code == 200
    assert len(results) > 300
    scores = [r["score"] for r in results if r["score"] is not None]
    assert scores == sorted(scores, reverse=True)
    assert results[0]["score"] == 100


def test_match_with_no_filters_scores_nothing(client):
    results = client.post("/api/match", json={"filters": {}}).get_json()["results"]
    assert all(r["score"] is None for r in results)


def test_match_rejects_unknown_filter(client):
    response = client.post("/api/match", json={"filters": {"budget": "low"}})
    assert response.status_code == 400
    assert "budget" in response.get_json()["error"]


def test_match_rejects_a_body_that_is_not_json(client):
    assert client.post("/api/match", data="hello").status_code == 400


def test_region_detail(client):
    body = client.get("/api/regions/ITI1").get_json()
    assert body["name"] == "Tuscany"
    assert body["country_name"] == "Italy"
    assert body["levels"]["historic"]["level"] == "high"
    assert len(body["climate"]["temp_max_c"]) == 12


def test_region_detail_uses_the_month(client):
    july = client.get("/api/regions/ITI1?month=7").get_json()
    january = client.get("/api/regions/ITI1?month=1").get_json()
    assert july["levels"]["temperature"]["level"] == "high"
    assert january["levels"]["temperature"]["level"] == "low"


def test_region_without_a_written_summary_gets_a_generated_one(client):
    regions = client.get("/api/regions").get_json()["regions"]
    assert len(regions) > 300
    body = client.get("/api/regions/AL01").get_json()
    assert body["summary"]
    assert body["summary_is_generated"] is True


def test_unknown_region_is_a_404(client):
    response = client.get("/api/regions/ZZ99")
    assert response.status_code == 404
    assert "ZZ99" in response.get_json()["error"]


def test_bad_month_is_rejected(client):
    assert client.get("/api/regions/ITI1?month=13").status_code == 400


def test_region_detail_lists_its_cities(client):
    cities = client.get("/api/regions/ITI4").get_json()["cities"]
    assert "Rome" in [city["name"] for city in cities]
    rome = next(city for city in cities if city["name"] == "Rome")
    assert rome["has_notes"] is True
    assert rome["region_id"] == "ITI4"


def test_city_list_is_brief(client):
    cities = client.get("/api/cities").get_json()["cities"]
    assert len(cities) > 1000
    assert set(cities[0]) == {"id", "name", "region_id", "lat", "lon", "population", "has_notes"}


def test_city_detail(client):
    body = client.get("/api/cities/bari-it").get_json()
    assert body["name"] == "Bari"
    assert body["region_name"] == "Apulia"
    assert body["country_name"] == "Italy"
    assert body["summary"]
    assert len(body["things_to_do"]) >= 3


def test_unknown_city_is_a_404(client):
    assert client.get("/api/cities/atlantis-xx").status_code == 404


def test_city_detail_includes_its_places(client):
    places = client.get("/api/cities/rome-it").get_json()["places"]
    assert "Colosseum" in [place["name"] for place in places]
    colosseum = next(place for place in places if place["name"] == "Colosseum")
    assert colosseum["category"] == "historic"
    assert abs(colosseum["lat"] - 41.89) < 0.01 and abs(colosseum["lon"] - 12.49) < 0.01


def test_city_without_places_returns_an_empty_list(client):
    assert client.get("/api/cities/telfs-at").get_json()["places"] == []


def test_unknown_api_address_answers_in_json(client):
    response = client.get("/api/nothing-here")
    assert response.status_code == 404
    assert "no API address" in response.get_json()["error"]


def test_wrong_method_answers_in_json(client):
    response = client.get("/api/match")
    assert response.status_code == 405
    assert "does not accept GET" in response.get_json()["error"]


def test_unknown_page_is_a_plain_404(client):
    response = client.get("/nothing-here")
    assert response.status_code == 404
    assert response.get_json(silent=True) is None


def test_a_damaged_data_file_is_reported_clearly(tmp_path):
    from store import Store

    (tmp_path / "regions.json").write_text("[{", encoding="utf-8")
    with pytest.raises(RuntimeError, match="is damaged"):
        Store(tmp_path)


def test_the_app_starts_without_any_data(tmp_path):
    from app import create_app
    from store import Store

    empty = create_app(Store(tmp_path)).test_client()
    assert empty.get("/api/meta").get_json()["region_count"] == 0
    assert empty.post("/api/match", json={"filters": {"coast": "high"}}).get_json() == {"results": []}


def test_region_year_scores_every_month(client):
    response = client.post("/api/regions/ES61/year", json={"filters": {"temperature": "high"}})
    body = response.get_json()
    assert response.status_code == 200
    assert body["id"] == "ES61" and body["seasonal"] is True
    assert len(body["scores"]) == 12
    assert body["scores"][6] > body["scores"][0]  # Andalusia is hotter in July than in January


def test_region_year_reports_bad_requests(client):
    assert client.post("/api/regions/ZZ99/year", json={"filters": {}}).status_code == 404
    assert client.post("/api/regions/ES61/year", json={"filters": {"weather": "high"}}).status_code == 400
    assert client.post("/api/regions/ES61/year", data="nonsense").status_code == 400


def test_region_list_gives_each_region_a_centre(client):
    regions = client.get("/api/regions").get_json()["regions"]
    andalusia = next(region for region in regions if region["id"] == "ES61")
    lat, lon = andalusia["centroid"]
    assert 36 < lat < 39 and -8 < lon < -1


def test_meta_lists_the_starting_cities_and_the_distance_range(client):
    body = client.get("/api/meta").get_json()
    assert [origin["name"] for origin in body["origins"]] == ["istanbul", "ankara", "izmir"]
    assert body["distance"]["min"] < body["distance"]["default"] < body["distance"]["max"]


def test_match_with_a_distance_limit(client):
    response = client.post("/api/match", json={"filters": {"coast": "high"}, "origin": "istanbul", "max_km": 1000})
    results = response.get_json()["results"]
    by_id = {r["id"]: r for r in results}
    assert by_id["TR10"]["distance_km"] < 100  # the Istanbul region itself
    assert by_id["TR10"]["outside"] == []
    assert by_id["ES61"]["outside"] == ["distance"]  # Andalusia is about 2,800 km away
    inside = [r["outside"] == [] for r in results]
    assert inside == sorted(inside, reverse=True)  # every region inside comes before any outside


def test_match_rejects_an_unknown_origin(client):
    response = client.post("/api/match", json={"filters": {}, "origin": "paris", "max_km": 1000})
    assert response.status_code == 400
    assert "paris" in response.get_json()["error"]


def test_meta_lists_every_country(client):
    countries = client.get("/api/meta").get_json()["countries"]
    names = [country["name"] for country in countries]
    assert names == sorted(names)
    assert {"code": "IT", "name": "Italy", "regions": 21} in countries
    assert sum(country["regions"] for country in countries) > 300


def test_match_with_countries(client):
    results = client.post("/api/match", json={"filters": {"coast": "high"}, "countries": ["IT", "HR"]}).get_json()["results"]
    inside = [r["id"] for r in results if r["outside"] == []]
    assert len(inside) == 21 + 4
    assert all(region_id[:2] in ("IT", "HR") for region_id in inside)


def test_match_rejects_an_unknown_country(client):
    response = client.post("/api/match", json={"filters": {}, "countries": ["XX"]})
    assert response.status_code == 400
    assert "XX" in response.get_json()["error"]


def test_similar_regions(client):
    body = client.get("/api/regions/es61/similar").get_json()
    assert body["id"] == "ES61"
    assert len(body["similar"]) == 5
    assert "ES61" not in [entry["id"] for entry in body["similar"]]
    scores = [entry["similarity"] for entry in body["similar"]]
    assert scores == sorted(scores, reverse=True)
    assert set(body["similar"][0]) == {"id", "name", "country_name", "similarity", "compared_on"}


def test_similar_regions_count_and_errors(client):
    assert len(client.get("/api/regions/ES61/similar?count=2").get_json()["similar"]) == 2
    assert client.get("/api/regions/ES61/similar?count=50").status_code == 400
    assert client.get("/api/regions/ZZ99/similar").status_code == 404


def test_search_api_returns_cities(client):
    response = client.get("/api/search?q=Paris")
    body = response.get_json()

    assert response.status_code == 200
    assert body["query"] == "Paris"
    assert body["results"][0]["name"] == "Paris"
    assert body["results"][0]["type"] == "city"
    assert body["results"][0]["country"] == "France"


def test_search_api_returns_regions(client):
    response = client.get("/api/search?q=Tuscany")
    body = response.get_json()

    assert response.status_code == 200
    assert body["results"][0]["name"] == "Tuscany"
    assert body["results"][0]["type"] == "region"


def test_search_api_supports_alternative_names(client):
    response = client.get("/api/search?q=Sevilla")

    assert response.status_code == 200
    assert response.get_json()["results"][0]["name"] == "Seville"


def test_search_api_is_case_insensitive(client):
    upper = client.get("/api/search?q=PARIS").get_json()
    lower = client.get("/api/search?q=paris").get_json()

    assert upper["results"] == lower["results"]


def test_search_api_supports_accents(client):
    response = client.get(
        "/api/search",
        query_string={"q": "München"}
    )

    assert response.status_code == 200
    assert response.get_json()["results"][0]["name"] == "Munich"


def test_search_api_empty_query(client):
    response = client.get("/api/search")

    assert response.status_code == 200
    assert response.get_json()["results"] == []


def test_search_api_unknown_destination(client):
    response = client.get("/api/search?q=xyz123")

    assert response.status_code == 200
    assert response.get_json()["results"] == []


def test_search_api_limits_results(client):
    response = client.get("/api/search?q=a")

    assert response.status_code == 200
    assert len(response.get_json()["results"]) == 8


def test_search_api_rejects_long_queries(client):
    response = client.get(
        "/api/search",
        query_string={"q": "a" * 101}
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_search_api_trims_whitespace(client):
    response = client.get(
        "/api/search",
        query_string={"q": "  Paris  "}
    )

    assert response.status_code == 200
    assert response.get_json()["query"] == "Paris"
    assert response.get_json()["results"][0]["name"] == "Paris"


# ---------- Travel preference preset tests ----------


def test_presets_list(client):
    response = client.get("/api/presets")

    assert response.status_code == 200
    assert len(response.get_json()["presets"]) == 6


def test_presets_list_structure(client):
    response = client.get("/api/presets")
    presets = response.get_json()["presets"]

    for preset in presets:
        assert "id" in preset
        assert "name" in preset
        assert "description" in preset
        assert "icon" in preset
        assert "filters" in preset


def test_preset_beach_detail(client):
    response = client.get("/api/presets/beach")

    assert response.status_code == 200

    data = response.get_json()

    assert data["id"] == "beach"
    assert data["name"] == "Beach Holiday"
    assert data["filters"] == {
        "temperature": "high",
        "rainfall": "low",
        "coast": "high",
    }


def test_preset_winter_detail(client):
    response = client.get("/api/presets/winter")

    assert response.status_code == 200
    assert response.get_json()["filters"] == {
        "temperature": "low",
        "nature": "high",
    }


def test_preset_unknown_returns_404(client):
    response = client.get("/api/presets/unknown")

    assert response.status_code == 404
    assert response.get_json()["error"] == "Preset not found."


def test_all_preset_details(client):
    presets = client.get("/api/presets").get_json()["presets"]

    for preset in presets:
        response = client.get("/api/presets/" + preset["id"])

        assert response.status_code == 200
        assert response.get_json() == preset


def test_presets_compatible_with_match_api(client):
    presets = client.get("/api/presets").get_json()["presets"]

    for preset in presets:
        response = client.post(
            "/api/match",
            json={
                "filters": preset["filters"],
                "month": 1 if preset["id"] == "winter" else None,
            },
        )

        assert response.status_code == 200
        assert "results" in response.get_json()
        assert len(response.get_json()["results"]) > 0


# ---------- Preset seasonal API tests ----------


def test_winter_season_incompatible_month(client):
    response = client.post(
        "/api/presets/winter/season",
        json={"month": 8},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["selected_month"] == 8
    assert data["resolved_month"] == 1
    assert data["season_status"] == "outside_season"


def test_winter_season_compatible_month(client):
    response = client.post(
        "/api/presets/winter/season",
        json={"month": 2},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["resolved_month"] == 2
    assert data["season_status"] == "compatible"


def test_beach_season_incompatible_month(client):
    response = client.post(
        "/api/presets/beach/season",
        json={"month": 1},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["resolved_month"] == 7
    assert data["season_status"] == "outside_season"


def test_nature_season_without_month(client):
    response = client.post(
        "/api/presets/nature/season",
        json={"month": None},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["resolved_month"] == 5
    assert data["season_status"] == "no_month"


def test_cultural_season_preserves_month(client):
    response = client.post(
        "/api/presets/cultural/season",
        json={"month": 10},
    )

    assert response.status_code == 200
    assert response.get_json()["resolved_month"] == 10


def test_balanced_season_without_month(client):
    response = client.post(
        "/api/presets/balanced/season",
        json={"month": None},
    )

    assert response.status_code == 200
    assert response.get_json()["resolved_month"] is None


def test_season_recommended_months(client):
    response = client.post(
        "/api/presets/winter/season",
        json={"month": 1},
    )

    data = response.get_json()

    assert response.status_code == 200
    assert data["recommended_months"] == [12, 1, 2]
    assert data["season_label"] == "December - February"


def test_season_unknown_preset(client):
    response = client.post(
        "/api/presets/unknown/season",
        json={"month": 1},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "month", [0, 13, -1, "August", 1.5, True]
)
def test_season_invalid_month(client, month):
    response = client.post(
        "/api/presets/winter/season",
        json={"month": month},
    )

    assert response.status_code == 400


def test_season_invalid_json(client):
    response = client.post(
        "/api/presets/winter/season",
        data="invalid",
        content_type="application/json",
    )

    assert response.status_code == 400


def test_season_invalid_json_structure(client):
    response = client.post(
        "/api/presets/winter/season",
        json=[1, 2, 3],
    )

    assert response.status_code == 400

# ---------- Profile matching integration tests ----------

PRESET_IDS = [
    "beach",
    "nature",
    "cultural",
    "quiet",
    "winter",
    "balanced",
]


def preset_request(client, preset_id, month=1):
    response = client.get(f"/api/presets/{preset_id}")
    assert response.status_code == 200

    return {
        "preset_id": preset_id,
        "filters": response.get_json()["filters"],
        "month": month,
    }


def find_region_id(client, name):
    regions = client.get("/api/regions").get_json()["regions"]

    return next(
        region["id"]
        for region in regions
        if region["name"] == name
    )


def find_result(results, region_id):
    return next(
        result for result in results
        if result["id"] == region_id
    )


# ---------- All travel profiles ----------

@pytest.mark.parametrize("preset_id", PRESET_IDS)
def test_profile_matching_api(client, preset_id):
    payload = preset_request(client, preset_id, 7)

    response = client.post("/api/match", json=payload)

    assert response.status_code == 200

    results = response.get_json()["results"]
    region_count = client.get("/api/health").get_json()["regions"]

    assert len(results) == region_count

    for result in results:
        assert "eligible" in result
        assert "reasons" in result
        assert "matches" in result
        assert "missing" in result

        if result["score"] is not None:
            assert 0 <= result["score"] <= 100

        if result["eligible"] is False:
            assert result["score"] == 0


# ---------- Winter Escape ----------

def test_winter_profile_rejects_antalya(client):
    region_id = find_region_id(client, "Antalya")
    payload = preset_request(client, "winter", 1)

    response = client.post("/api/match", json=payload)

    assert response.status_code == 200

    result = find_result(
        response.get_json()["results"], region_id
    )

    assert result["score"] == 0
    assert result["eligible"] is False
    assert result["reasons"]


def test_winter_profile_accepts_finland(client):
    region_id = find_region_id(
        client, "North and East Finland"
    )

    payload = preset_request(client, "winter", 1)

    response = client.post("/api/match", json=payload)

    assert response.status_code == 200

    result = find_result(
        response.get_json()["results"], region_id
    )

    assert result["eligible"] is True
    assert result["score"] >= 90


def test_winter_profile_finland_seasonality(client):
    region_id = find_region_id(
        client, "North and East Finland"
    )

    winter = client.post(
        "/api/match",
        json=preset_request(client, "winter", 1),
    )

    summer = client.post(
        "/api/match",
        json=preset_request(client, "winter", 7),
    )

    assert winter.status_code == 200
    assert summer.status_code == 200

    winter_result = find_result(
        winter.get_json()["results"], region_id
    )

    summer_result = find_result(
        summer.get_json()["results"], region_id
    )

    assert winter_result["score"] > summer_result["score"]


# ---------- Beach Holiday ----------

def test_beach_profile_antalya_in_summer(client):
    region_id = find_region_id(client, "Antalya")

    response = client.post(
        "/api/match",
        json=preset_request(client, "beach", 7),
    )

    assert response.status_code == 200

    result = find_result(
        response.get_json()["results"], region_id
    )

    assert result["eligible"] is True
    assert result["score"] > 0


def test_beach_profile_antalya_in_winter(client):
    region_id = find_region_id(client, "Antalya")

    response = client.post(
        "/api/match",
        json=preset_request(client, "beach", 1),
    )

    assert response.status_code == 200

    result = find_result(
        response.get_json()["results"], region_id
    )

    assert result["eligible"] is False
    assert result["score"] == 0


# ---------- Request validation ----------

@pytest.mark.parametrize(
    "endpoint",
    ["/api/match", "/api/regions/ES61/year"],
)
def test_profile_api_rejects_unknown_preset(client, endpoint):
    response = client.post(
        endpoint,
        json={
            "preset_id": "unknown",
            "filters": {},
            "month": 1,
        },
    )

    assert response.status_code == 400
    assert "Unknown travel preset" in response.get_json()["error"]


@pytest.mark.parametrize(
    "endpoint",
    ["/api/match", "/api/regions/ES61/year"],
)
@pytest.mark.parametrize(
    "invalid_id",
    [123, True, [], {}],
)
def test_profile_api_rejects_invalid_id_type(
    client, endpoint, invalid_id
):
    response = client.post(
        endpoint,
        json={
            "preset_id": invalid_id,
            "filters": {},
        },
    )

    assert response.status_code == 400
    assert "preset_id" in response.get_json()["error"]


@pytest.mark.parametrize(
    "endpoint",
    ["/api/match", "/api/regions/ES61/year"],
)
def test_profile_api_rejects_filter_mismatch(client, endpoint):
    response = client.post(
        endpoint,
        json={
            "preset_id": "winter",
            "filters": {"temperature": "high"},
            "month": 1,
        },
    )

    assert response.status_code == 400
    assert "Filters do not match" in response.get_json()["error"]


@pytest.mark.parametrize(
    "endpoint",
    ["/api/match", "/api/regions/ES61/year"],
)
def test_profile_api_rejects_invalid_month(client, endpoint):
    payload = preset_request(client, "winter", 13)

    response = client.post(endpoint, json=payload)

    assert response.status_code == 400


# ---------- Backward compatibility ----------

@pytest.mark.parametrize(
    "endpoint",
    ["/api/match", "/api/regions/ES61/year"],
)
def test_null_preset_preserves_manual_matching(client, endpoint):
    payload = {
        "filters": {
            "temperature": "low",
            "nature": "high",
        },
        "month": 1,
    }

    original = client.post(endpoint, json=payload)

    explicit_null = client.post(
        endpoint,
        json={**payload, "preset_id": None},
    )

    assert original.status_code == 200
    assert explicit_null.status_code == 200

    assert original.get_json() == explicit_null.get_json()


def test_profile_matching_differs_from_manual_matching(client):
    region_id = find_region_id(client, "Antalya")

    payload = preset_request(client, "winter", 1)

    profile_response = client.post(
        "/api/match", json=payload
    )

    manual_response = client.post(
        "/api/match",
        json={
            "filters": payload["filters"],
            "month": 1,
        },
    )

    assert profile_response.status_code == 200
    assert manual_response.status_code == 200

    profile = find_result(
        profile_response.get_json()["results"], region_id
    )

    manual = find_result(
        manual_response.get_json()["results"], region_id
    )

    assert profile["score"] == 0
    assert manual["score"] > profile["score"]


# ---------- Annual profile matching ----------

@pytest.mark.parametrize("preset_id", PRESET_IDS)
def test_profile_year_returns_twelve_scores(client, preset_id):
    payload = preset_request(client, preset_id)

    response = client.post(
        "/api/regions/ES61/year",
        json=payload,
    )

    assert response.status_code == 200

    body = response.get_json()

    assert body["id"] == "ES61"
    assert len(body["scores"]) == 12
    assert body["seasonal"] is True

    assert all(
        score is None or 0 <= score <= 100
        for score in body["scores"]
    )


@pytest.mark.parametrize("preset_id", PRESET_IDS)
def test_profile_monthly_and_yearly_consistency(client, preset_id):
    region_id = "ES61"
    payload = preset_request(client, preset_id)

    annual_response = client.post(
        f"/api/regions/{region_id}/year",
        json=payload,
    )

    assert annual_response.status_code == 200

    annual_scores = annual_response.get_json()["scores"]

    for month in range(1, 13):
        response = client.post(
            "/api/match",
            json={**payload, "month": month},
        )

        assert response.status_code == 200

        result = find_result(
            response.get_json()["results"],
            region_id,
        )

        assert result["score"] == annual_scores[month - 1]


def test_winter_antalya_year_scores(client):
    region_id = find_region_id(client, "Antalya")

    response = client.post(
        f"/api/regions/{region_id}/year",
        json=preset_request(client, "winter"),
    )

    assert response.status_code == 200
    assert response.get_json()["scores"] == [0] * 12


# ---------- Missing data ----------

def test_profile_missing_climate_is_not_fabricated(client):
    response = client.post(
        "/api/match",
        json=preset_request(client, "balanced", 1),
    )

    assert response.status_code == 200

    results = response.get_json()["results"]

    missing_climate = [
        result for result in results
        if "temperature" in result["missing"]
    ]

    assert missing_climate

    assert all(
        result["score"] is None
        for result in missing_climate
    )


def test_profile_unknown_region_year_returns_404(client):
    response = client.post(
        "/api/regions/ZZ99/year",
        json=preset_request(client, "winter"),
    )

    assert response.status_code == 404
