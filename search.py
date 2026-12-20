
"""Search European regions and cities by name."""

import unicodedata


ALIASES = {
    "sevilla": "seville",
    "munchen": "munich",
    "wien": "vienna",
    "roma": "rome",
    "firenze": "florence",
    "napoli": "naples",
    "praha": "prague",
    "lisboa": "lisbon",
    "koln": "cologne",
    "athina": "athens",
}


def normalize(text):
    """Normalize case and accented characters."""
    text = unicodedata.normalize("NFKD", str(text).casefold())

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    return " ".join(text.split())


def canonical_name(text):
    """Resolve alternative destination names."""
    name = normalize(text)
    return ALIASES.get(name, name)


def match_rank(query, name):
    """Return a ranking value for a matching name."""
    query = canonical_name(query)
    name = canonical_name(name)

    if not query:
        return None

    if name == query:
        return 0

    if name.startswith(query):
        return 1

    if any(word.startswith(query) for word in name.split()):
        return 2

    if query in name:
        return 3

    return None


def search_destinations(store, query, limit=8):
    """Return matching regions followed by matching cities."""
    query = normalize(query)

    if not query:
        return []

    results = []

    for region in store.regions:
        rank = match_rank(query, region["name"])

        if rank is not None:
            results.append({
                "id": region["id"],
                "name": region["name"],
                "country": region.get("country_name", ""),
                "type": "region",
                "rank": rank,
            })

    for city in store.cities:
        rank = match_rank(query, city["name"])

        if rank is not None:
            region = store.region(city["region_id"]) or {}

            results.append({
                "id": city["id"],
                "name": city["name"],
                "country": region.get("country_name", ""),
                "type": "city",
                "rank": rank,
            })

    results.sort(
        key=lambda item: (
            item["type"] != "region",
            item["rank"],
            normalize(item["name"]),
            item["id"],
        )
    )

    return [
        {key: value for key, value in item.items()
         if key != "rank"}
        for item in results[:max(0, min(limit, 8))]
    ]
