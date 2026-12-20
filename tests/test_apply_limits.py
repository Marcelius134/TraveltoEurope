"""The distance and country limits applied to results scored with a travel profile."""
import pytest

import matcher
import preset_matcher
from app import create_app
from presets import get_preset
from tests.test_matcher import make_region


def scored(*regions):
    """Results as the preset path produces them: ordered best first, no limits yet."""
    return [{"id": r["id"], "score": 80 - index, "matches": {}, "missing": []} for index, r in enumerate(regions)]


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config.update(TESTING=True)
    return app.test_client()


# ---------- matcher.apply_limits ----------

def test_no_limits_changes_nothing_but_adds_an_empty_outside_list():
    regions = [make_region(id="A1"), make_region(id="B1")]
    results = matcher.apply_limits(scored(*regions), regions)
    assert [r["id"] for r in results] == ["A1", "B1"]
    assert all(r["outside"] == [] for r in results)
    assert all("distance_km" not in r for r in results)


def test_an_origin_alone_adds_distances_and_leaves_nobody_outside():
    regions = [make_region(id="A1"), make_region(id="B1", centroid=[38.7, -9.1])]
    results = matcher.apply_limits(scored(*regions), regions, origin="istanbul")
    assert all("distance_km" in r for r in results)
    assert all(r["outside"] == [] for r in results)
    assert [r["id"] for r in results] == ["A1", "B1"]


def test_regions_too_far_away_are_outside_and_go_last():
    near = make_region(id="A1")                            # Istanbul itself
    far = make_region(id="B1", centroid=[38.7, -9.1])      # Lisbon
    other = make_region(id="C1")
    # The far region was scored best: it must still move behind the nearby ones.
    results = matcher.apply_limits(scored(far, near, other), [near, far, other], origin="istanbul", max_km=1000)
    assert [r["id"] for r in results] == ["A1", "C1", "B1"]
    assert results[-1]["outside"] == ["distance"]
    assert results[0]["outside"] == [] and results[1]["outside"] == []


def test_the_scored_order_is_kept_inside_each_group():
    regions = [make_region(id=f"N{i}") for i in range(5)] + [make_region(id=f"F{i}", centroid=[38.7, -9.1]) for i in range(3)]
    order = [regions[5], regions[0], regions[6], regions[1], regions[7], regions[2], regions[3], regions[4]]
    results = matcher.apply_limits(scored(*order), regions, origin="istanbul", max_km=1000)
    assert [r["id"] for r in results] == ["N0", "N1", "N2", "N3", "N4", "F0", "F1", "F2"]


def test_regions_of_other_countries_are_outside():
    italy = make_region(id="IT01", country="IT")
    spain = make_region(id="ES01", country="ES")
    results = matcher.apply_limits(scored(spain, italy), [spain, italy], countries=["IT"])
    assert [(r["id"], r["outside"]) for r in results] == [("IT01", []), ("ES01", ["country"])]


def test_a_region_can_be_outside_for_two_reasons():
    lisbon = make_region(id="PT01", country="PT", centroid=[38.7, -9.1])
    home = make_region(id="XX01")  # makes "XX" a known country code
    results = matcher.apply_limits(scored(lisbon, home), [lisbon, home], origin="istanbul", max_km=1000, countries=["XX"])
    assert {r["id"]: r["outside"] for r in results} == {"PT01": ["distance", "country"], "XX01": []}


def test_limits_never_change_a_score_or_a_profile_field():
    regions = [make_region(id="A1"), make_region(id="B1", centroid=[38.7, -9.1])]
    before = {r["id"]: dict(r) for r in scored(*regions)}
    results = matcher.apply_limits(scored(*regions), regions, origin="istanbul", max_km=1000)
    for result in results:
        for key, value in before[result["id"]].items():
            assert result[key] == value


def test_it_agrees_with_score_all_about_who_is_outside():
    regions = [
        make_region(id="A1"),
        make_region(id="B1", country="PT", centroid=[38.7, -9.1]),
        make_region(id="C1", country="IT", centroid=[41.9, 12.5]),
    ]
    limits = {"origin": "istanbul", "max_km": 1500, "countries": ["IT", "XX"]}
    expected = {r["id"]: (r["outside"], r["distance_km"]) for r in matcher.score_all(regions, {"coast": "high"}, **limits)}
    results = matcher.apply_limits(scored(*regions), regions, **limits)
    assert {r["id"]: (r["outside"], r["distance_km"]) for r in results} == expected


@pytest.mark.parametrize(
    "limits",
    [
        {"origin": "paris", "max_km": 1000},
        {"max_km": 1000},
        {"origin": "istanbul", "max_km": 10},
        {"origin": "istanbul", "max_km": "far"},
        {"countries": "IT"},
        {"countries": ["ZZ"]},
    ],
)
def test_bad_limits_are_rejected_like_in_score_all(limits):
    regions = [make_region(id="IT01", country="IT")]
    with pytest.raises(matcher.FilterError):
        matcher.apply_limits(scored(*regions), regions, **limits)


# ---------- /api/match with a travel profile and limits ----------

def preset_body(preset_id="beach", **extra):
    body = {"filters": get_preset(preset_id)["filters"], "month": 7, "preset_id": preset_id}
    body.update(extra)
    return body


def test_a_profile_with_a_distance_limit_marks_far_regions_outside(client):
    response = client.post("/api/match", json=preset_body(origin="istanbul", max_km=1000))
    assert response.status_code == 200
    results = response.get_json()["results"]
    flags = [bool(r["outside"]) for r in results]
    assert flags == sorted(flags)                      # everybody inside comes first
    assert any(flags) and not all(flags)
    assert all("distance_km" in r for r in results)
    assert all(r["outside"] == ["distance"] for r in results if r["outside"])


def test_a_profile_with_a_country_limit_marks_other_countries_outside(client):
    results = client.post("/api/match", json=preset_body(countries=["IT"])).get_json()["results"]
    inside = [r["id"] for r in results if not r["outside"]]
    assert inside and all(region_id.startswith("IT") for region_id in inside)


def test_limits_do_not_change_profile_scores_or_eligibility(client):
    plain = {r["id"]: r for r in client.post("/api/match", json=preset_body()).get_json()["results"]}
    limited = client.post("/api/match", json=preset_body(origin="istanbul", max_km=1000, countries=["IT", "EL"])).get_json()["results"]
    for result in limited:
        assert result["score"] == plain[result["id"]]["score"]
        assert result["eligible"] == plain[result["id"]]["eligible"]
        assert result["reasons"] == plain[result["id"]]["reasons"]


def test_without_limits_a_profile_gives_the_same_order_as_before(client):
    plain = [r["id"] for r in client.post("/api/match", json=preset_body()).get_json()["results"]]
    wide = [r["id"] for r in client.post("/api/match", json=preset_body(origin="istanbul", max_km=5000)).get_json()["results"]]
    assert plain == wide


def test_profile_requests_with_bad_limits_are_rejected(client):
    for extra in ({"origin": "paris", "max_km": 1000}, {"max_km": 1000}, {"countries": ["ZZ"]}, {"countries": "IT"}):
        response = client.post("/api/match", json=preset_body(**extra))
        assert response.status_code == 400, extra
        assert "error" in response.get_json()


def test_a_profile_that_does_not_match_its_filters_is_still_rejected_with_limits(client):
    body = preset_body(origin="istanbul", max_km=1000)
    body["filters"] = {"coast": "low"}
    assert client.post("/api/match", json=body).status_code == 400


def test_manual_filters_with_limits_still_work(client):
    response = client.post("/api/match", json={"filters": {"coast": "high"}, "origin": "istanbul", "max_km": 1000})
    assert response.status_code == 200
    assert any(r["outside"] for r in response.get_json()["results"])
