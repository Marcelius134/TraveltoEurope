
"""Tests for region and city search."""

import pytest

from store import Store
from search import normalize, match_rank, search_destinations


@pytest.fixture(scope="module")
def store():
    return Store()


def test_normalize_case():
    assert normalize("PARIS") == "paris"


def test_normalize_accents():
    assert normalize("München") == "munchen"
    assert normalize("Île-de-France") == "ile-de-france"


def test_normalize_whitespace():
    assert normalize("  New   Town  ") == "new town"


def test_exact_match():
    assert match_rank("Paris", "Paris") == 0


def test_prefix_match():
    assert match_rank("Par", "Paris") == 1


def test_word_prefix_match():
    assert match_rank("France", "Ile de France") == 2


def test_partial_match():
    assert match_rank("aris", "Paris") == 3


def test_no_match():
    assert match_rank("xyz123", "Paris") is None


def test_search_paris(store):
    results = search_destinations(store, "Paris")

    assert results
    assert results[0]["name"] == "Paris"
    assert results[0]["country"] == "France"
    assert results[0]["type"] == "city"


def test_case_insensitive_search(store):
    assert search_destinations(store, "PARIS") == \
        search_destinations(store, "paris")


@pytest.mark.parametrize("alias, canonical", [
    ("München", "Munich"),
    ("Sevilla", "Seville"),
    ("Roma", "Rome"),
])
def test_alternative_names(store, alias, canonical):
    results = search_destinations(store, alias)

    assert results
    assert results == search_destinations(store, canonical)


@pytest.mark.parametrize("query", ["", "   ", "xyz123"])
def test_empty_results(store, query):
    assert search_destinations(store, query) == []


def test_result_limit(store):
    results = search_destinations(store, "a")

    assert len(results) == 8


def test_custom_limit(store):
    results = search_destinations(store, "a", limit=3)

    assert len(results) == 3


def test_maximum_limit(store):
    results = search_destinations(store, "a", limit=100)

    assert len(results) == 8


def test_regions_before_cities(store):
    results = search_destinations(store, "a")

    types = [result["type"] for result in results]

    assert types == sorted(
        types,
        key=lambda item: item != "region"
    )


def test_result_structure(store):
    results = search_destinations(store, "Paris")

    assert results

    for result in results:
        assert set(result) == {
            "id", "name", "country", "type"
        }
        assert result["type"] in {"region", "city"}
