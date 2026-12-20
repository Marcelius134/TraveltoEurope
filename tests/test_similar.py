import similar


def make_region(region_id, coast=0.5, nature=0.5, historic=0.5, crowd=0.5, climate=None):
    return {
        "id": region_id,
        "name": "Region " + region_id,
        "country_name": "Nowhere",
        "features": {"coast": coast, "nature": nature, "historic": historic, "crowd": crowd},
        "climate": climate,
    }


WARM = {
    "temp_max_c": [14, 15, 18, 21, 25, 30, 33, 33, 29, 24, 18, 15],
    "precip_mm": [70, 60, 50, 40, 25, 10, 2, 5, 20, 60, 80, 90],
}
COLD = {
    "temp_max_c": [-6, -5, 0, 6, 13, 18, 21, 19, 13, 6, 0, -4],
    "precip_mm": [40, 30, 30, 30, 40, 60, 80, 70, 60, 60, 50, 45],
}


def test_identical_regions_are_fully_alike():
    score, compared = similar.likeness(similar.profile(make_region("A")), similar.profile(make_region("B")))
    assert score == 100
    assert compared == ["coast", "nature", "historic feel", "crowds"]


def test_the_closest_region_comes_first_and_the_region_itself_never():
    target = make_region("A", coast=1.0, crowd=0.2)
    near = make_region("B", coast=0.9, crowd=0.25)
    far = make_region("C", coast=0.0, crowd=0.9)
    found = similar.most_similar(target, [far, target, near])
    assert [entry["id"] for entry in found] == ["B", "C"]
    assert found[0]["similarity"] > found[1]["similarity"]


def test_climate_counts_when_both_regions_have_it():
    target = make_region("A", climate=WARM)
    warm = make_region("B", climate=WARM)
    cold = make_region("C", climate=COLD)
    found = similar.most_similar(target, [cold, warm])
    assert [entry["id"] for entry in found] == ["B", "C"]
    assert "climate" in found[0]["compared_on"]


def test_a_region_without_climate_ranks_below_one_with_matching_climate():
    target = make_region("A", climate=WARM)
    unknown = make_region("B")  # same features, but no climate to compare
    warm = make_region("C", climate=WARM)
    found = similar.most_similar(target, [unknown, warm])
    assert [entry["id"] for entry in found] == ["C", "B"]
    assert "climate" not in found[1]["compared_on"]


def test_unknown_figures_are_left_out_of_the_profile():
    region = make_region("A", historic=None)
    assert "historic" not in similar.profile(region)
    assert "summer_heat" not in similar.profile(region)


def test_count_limits_the_list():
    regions = [make_region(str(number), coast=number / 10) for number in range(10)]
    assert len(similar.most_similar(regions[0], regions, count=3)) == 3


def test_regions_with_nothing_in_common_are_skipped():
    empty = make_region("B")
    empty["features"] = {"coast": None, "nature": None, "historic": None, "crowd": None}
    assert similar.most_similar(make_region("A"), [empty]) == []
