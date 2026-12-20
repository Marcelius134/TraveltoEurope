import pytest

import matcher


def make_region(**overrides):
    region = {
        "id": "XX00",
        "name": "Testland",
        "country": "XX",
        "country_name": "Nowhere",
        "climate": {
            # January .. December
            "temp_max_c": [10, 12, 15, 18, 22, 28, 32, 32, 27, 21, 15, 11],
            "precip_mm": [90, 80, 60, 50, 40, 20, 5, 5, 30, 70, 100, 110],
        },
        "features": {"coast": 1.0, "nature": 0.5, "historic": 0.9, "crowd": 0.1},
        "centroid": [41.0, 29.0],
    }
    region.update(overrides)
    return region


def test_value_inside_the_wanted_third_is_a_full_match():
    assert matcher.match_one(0.9, "high") == 1.0
    assert matcher.match_one(0.5, "medium") == 1.0
    assert matcher.match_one(0.0, "low") == 1.0


def test_match_falls_off_outside_the_wanted_third():
    just_outside = matcher.match_one(2 / 3 - 0.1, "high")
    assert just_outside == pytest.approx(0.5)
    assert matcher.match_one(0.1, "high") == 0.0


def test_summer_is_used_when_no_month_is_given():
    region = make_region()
    assert matcher.climate_value(region, "temperature") == pytest.approx((28 + 32 + 32) / 3)
    assert matcher.climate_value(region, "temperature", month=1) == 10


def test_temperature_and_rainfall_are_scaled_to_zero_one():
    region = make_region()
    assert matcher.feature_value(region, "temperature", month=1) == 0.0
    assert matcher.feature_value(region, "temperature", month=7) == pytest.approx((32 - 10) / 24)
    assert matcher.feature_value(region, "rainfall", month=12) == pytest.approx(110 / 120)


def test_score_is_the_average_of_the_filter_matches():
    region = make_region()
    result = matcher.score_region(region, {"coast": "high", "crowd": "high"})
    assert result["matches"] == {"coast": 100, "crowd": 0}
    assert result["score"] == 50


def test_month_changes_the_score():
    region = make_region()
    assert matcher.score_region(region, {"temperature": "high"}, month=7)["score"] == 100
    assert matcher.score_region(region, {"temperature": "high"}, month=1)["score"] == 0


def test_region_without_data_is_not_scored():
    region = make_region(climate=None)
    result = matcher.score_region(region, {"temperature": "high", "coast": "high"})
    assert result["score"] is None
    assert result["missing"] == ["temperature"]


def test_unknown_feature_value_is_not_scored():
    region = make_region(features={"coast": 1.0, "nature": 0.5, "historic": None, "crowd": 0.1})
    assert matcher.score_region(region, {"historic": "high"})["score"] is None


def test_results_are_ordered_best_first_with_unknown_last():
    hot = make_region(id="AA01")
    cold = make_region(id="AA02", climate={"temp_max_c": [5] * 12, "precip_mm": [50] * 12})
    unknown = make_region(id="AA03", climate=None)
    results = matcher.score_all([unknown, cold, hot], {"temperature": "high"})
    assert [r["id"] for r in results] == ["AA01", "AA02", "AA03"]
    assert "_depth" not in results[0]


def test_equal_scores_put_the_firmer_match_first():
    barely = make_region(id="AA01", features={"coast": 0.7, "nature": 0, "historic": 0, "crowd": 0})
    firmly = make_region(id="AA02", features={"coast": 1.0, "nature": 0, "historic": 0, "crowd": 0})
    results = matcher.score_all([barely, firmly], {"coast": "high"})
    assert [r["id"] for r in results] == ["AA02", "AA01"]


@pytest.mark.parametrize(
    "filters, month",
    [({"weather": "high"}, None), ({"coast": "very"}, None), ({"coast": "high"}, 13), ({"coast": "high"}, "7"), ("coast", None)],
)
def test_bad_requests_are_rejected(filters, month):
    with pytest.raises(matcher.FilterError):
        matcher.score_all([make_region()], filters, month)


def test_empty_level_is_ignored():
    filters, _ = matcher.validate({"coast": None, "crowd": "low"}, None)
    assert filters == {"crowd": "low"}


def test_level_names():
    assert matcher.level_of(0.1) == "low"
    assert matcher.level_of(0.5) == "medium"
    assert matcher.level_of(0.9) == "high"
    assert matcher.level_of(None) is None


def test_generated_description_mentions_what_is_known():
    text = matcher.describe(make_region())
    assert "Nowhere" in text and "coastline" in text and "few crowds" in text
    assert "31 °C" in text


def test_score_by_month_follows_the_seasons():
    scores = matcher.score_by_month(make_region(), {"temperature": "high", "rainfall": "low"})
    assert len(scores) == 12
    assert scores[6] == 100 and scores[7] == 100  # July and August are hot and dry
    assert scores[0] == 0  # January is neither
    assert scores[5] > scores[4] > scores[3]  # it gets better towards summer


def test_score_by_month_is_flat_without_a_seasonal_filter():
    scores = matcher.score_by_month(make_region(), {"coast": "high"})
    assert scores == [100] * 12
    assert not matcher.is_seasonal({"coast": "high"})
    assert matcher.is_seasonal({"coast": "high", "rainfall": "low"})


def test_score_by_month_is_unknown_without_climate():
    scores = matcher.score_by_month(make_region(climate=None), {"temperature": "high"})
    assert scores == [None] * 12


def test_score_by_month_rejects_an_unknown_filter():
    with pytest.raises(matcher.FilterError):
        matcher.score_by_month(make_region(), {"weather": "high"})


# ---------- Distance from Turkey ----------

def test_distance_between_two_cities():
    istanbul, ankara = matcher.ORIGINS["istanbul"], matcher.ORIGINS["ankara"]
    km = matcher.distance_km(istanbul["lat"], istanbul["lon"], ankara["lat"], ankara["lon"])
    assert 340 < km < 360  # about 350 km in a straight line
    assert matcher.distance_km(41, 29, 41, 29) == 0


def test_an_origin_alone_adds_distances_without_leaving_anything_out():
    near = make_region(id="AA01", centroid=[41.0, 29.0])
    far = make_region(id="AA02", centroid=[38.7, -9.1])  # Lisbon
    results = matcher.score_all([far, near], {"coast": "high"}, origin="istanbul")
    by_id = {r["id"]: r for r in results}
    assert by_id["AA01"]["distance_km"] < 10
    assert 3000 < by_id["AA02"]["distance_km"] < 3300
    assert all(r["outside"] == [] for r in results)


def test_regions_past_the_limit_are_outside_and_last():
    near = make_region(id="AA01", centroid=[42.7, 23.3])  # Sofia, about 500 km
    far = make_region(id="AA02", centroid=[38.7, -9.1])
    results = matcher.score_all([far, near], {"coast": "high"}, origin="istanbul", max_km=1000)
    assert [r["id"] for r in results] == ["AA01", "AA02"]
    assert results[0]["outside"] == []
    assert results[1]["outside"] == ["distance"]
    assert results[1]["score"] == 100  # the score is kept; the region just doesn't light


def test_a_limit_alone_fits_every_region_inside_it_closest_first():
    sofia = make_region(id="AA01", centroid=[42.7, 23.3])
    athens = make_region(id="AA02", centroid=[38.0, 23.7])
    results = matcher.score_all([athens, sofia], {}, origin="istanbul", max_km=2000)
    assert [r["score"] for r in results] == [100, 100]
    assert [r["id"] for r in results] == ["AA01", "AA02"]


def test_without_a_limit_results_carry_no_distance():
    result = matcher.score_all([make_region()], {"coast": "high"})[0]
    assert result["outside"] == []
    assert "distance_km" not in result


@pytest.mark.parametrize(
    "origin, max_km",
    [("london", None), (None, 1000), ("istanbul", 100), ("istanbul", 99999), ("istanbul", "1000"), ("istanbul", True)],
)
def test_bad_distance_requests_are_rejected(origin, max_km):
    with pytest.raises(matcher.FilterError):
        matcher.score_all([make_region()], {}, origin=origin, max_km=max_km)


# ---------- Countries ----------

def test_regions_of_other_countries_are_outside():
    italy = make_region(id="IT01", country="IT", country_name="Italy")
    spain = make_region(id="ES01", country="ES", country_name="Spain")
    greece = make_region(id="EL01", country="EL", country_name="Greece")
    results = matcher.score_all([greece, spain, italy], {"coast": "high"}, countries=["IT", "ES"])
    outside = {r["id"]: r["outside"] for r in results}
    assert outside == {"IT01": [], "ES01": [], "EL01": ["country"]}
    assert results[-1]["id"] == "EL01"


def test_no_countries_means_every_country():
    regions = [make_region(id="IT01", country="IT"), make_region(id="ES01", country="ES")]
    for countries in (None, []):
        results = matcher.score_all(regions, {"coast": "high"}, countries=countries)
        assert all(r["outside"] == [] for r in results)


def test_a_country_alone_fits_its_regions():
    regions = [make_region(id="IT01", country="IT"), make_region(id="ES01", country="ES")]
    results = matcher.score_all(regions, {}, countries=["IT"])
    assert [(r["id"], r["score"], r["outside"]) for r in results] == [("IT01", 100, []), ("ES01", 100, ["country"])]


def test_a_region_can_be_outside_for_two_reasons():
    lisbon = make_region(id="PT01", country="PT", centroid=[38.7, -9.1])
    result = matcher.score_all([lisbon, make_region()], {}, origin="istanbul", max_km=1000, countries=["XX"])[-1]
    assert result["outside"] == ["distance", "country"]


@pytest.mark.parametrize("countries", ["IT", ["ZZ"], [7], {"IT": True}])
def test_bad_country_requests_are_rejected(countries):
    with pytest.raises(matcher.FilterError):
        matcher.score_all([make_region(country="IT")], {}, countries=countries)


def test_country_list_counts_regions_and_sorts_by_name():
    regions = [
        make_region(id="IT01", country="IT", country_name="Italy"),
        make_region(id="IT02", country="IT", country_name="Italy"),
        make_region(id="AT01", country="AT", country_name="Austria"),
    ]
    assert matcher.country_list(regions) == [
        {"code": "AT", "name": "Austria", "regions": 1},
        {"code": "IT", "name": "Italy", "regions": 2},
    ]

