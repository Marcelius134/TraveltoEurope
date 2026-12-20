"""What a visitor does on the page, checked in a real browser."""
import re

from playwright.sync_api import expect


def choose(page, *labels):
    """Press filter or month buttons by their text."""
    for label in labels:
        page.locator(".segments button, .months button").get_by_text(label, exact=True).click()


def state(page, expression):
    return page.evaluate("() => window.ET.state." + expression)


def open_page(context, base_url, query):
    page = context.new_page()
    page.goto(base_url + "/" + query, wait_until="domcontentloaded")
    page.wait_for_selector(".segments button")
    return page


# ---------- Filters and the map ----------

def test_the_page_starts_with_six_filters_and_nothing_lit(page):
    expect(page.locator(".filter")).to_have_count(6)
    expect(page.locator(".months button")).to_have_count(12)
    expect(page.locator("#results")).to_contain_text("Nothing chosen yet")
    assert page.locator(".leaflet-glow-pane path").count() == 0
    assert page.locator(".leaflet-overlay-pane path").count() > 300  # one outline per region or island


def test_choosing_filters_lights_regions_and_lists_them(page):
    choose(page, "Hot", "Seaside")
    expect(page.locator(".results__count")).to_contain_text(re.compile(r"\d+ regions fit"))
    assert page.locator(".leaflet-glow-pane path").count() > 0
    expect(page.locator(".results__list button").first).to_contain_text("100%")
    expect(page.locator("#clear-filters")).to_be_visible()


def test_pressing_a_filter_again_turns_it_off(page):
    choose(page, "Seaside")
    expect(page.locator(".results__count")).to_be_visible()
    choose(page, "Seaside")
    expect(page.locator("#results")).to_contain_text("Nothing chosen yet")
    assert state(page, "filters") == {}


def test_a_higher_fit_line_lights_fewer_regions(page):
    choose(page, "Mild", "Some coast", "Rich")
    expect(page.locator(".results__count")).to_be_visible()
    before = page.locator(".leaflet-glow-pane path").count()
    page.locator("#threshold").fill("95")
    expect(page.locator("#threshold-value")).to_have_text("95%")
    assert page.locator(".leaflet-glow-pane path").count() < before


def test_regions_without_data_are_counted_not_hidden(page):
    choose(page, "Hot")
    expect(page.locator("#results")).to_contain_text("regions have no data yet")


def test_a_distance_limit_keeps_far_regions_dark(page):
    expect(page.locator("#distance-row")).to_be_hidden()
    page.locator('#origin-list button[data-origin="istanbul"]').click()
    expect(page.locator("#distance-row")).to_be_visible()
    expect(page.locator(".results__count")).to_contain_text("regions fit")
    # With no other filter the list is the closest regions, with their distance.
    expect(page.locator(".results__list button").first).to_contain_text("Istanbul")
    expect(page.locator(".results__score").first).to_contain_text("km")
    before = page.locator(".leaflet-glow-pane path").count()
    page.locator("#max-distance").fill("1000")
    expect(page.locator("#max-distance-value")).to_have_text("1,000 km")
    expect(page.locator("#distance-note")).to_contain_text("1,000 km from Istanbul")
    page.wait_for_function("() => window.ET.state.ranked.every((r) => r.distance_km <= 1000 || r.outside.length)")
    assert 0 < page.locator(".leaflet-glow-pane path").count() < before
    assert state(page, "scores.ES61.outside") == ["distance"]


def test_a_region_card_says_how_far_it_is(context, base_url):
    page = open_page(context, base_url, "?coast=high&from=istanbul&maxkm=1000&region=ES61")
    expect(page.locator("#drawer-title")).to_have_text("Andalusia")
    expect(page.locator(".fit .note")).to_contain_text("Outside your limits")
    expect(page.locator(".fit__row").first).to_contain_text("From Istanbul")
    expect(page.locator(".fit__row").first).to_contain_text("too far")
    assert state(page, "origin") == "istanbul"
    assert state(page, "maxKm") == 1000
    expect(page.locator('#origin-list button[data-origin="istanbul"]')).to_have_attribute("aria-pressed", "true")


def test_clearing_filters_also_clears_the_distance(page):
    choose(page, "Seaside")
    page.locator('#origin-list button[data-origin="izmir"]').click()
    expect(page).to_have_url(re.compile(r"\?coast=high&from=izmir&maxkm=2000$"))
    page.locator("#clear-filters").click()
    expect(page.locator("#results")).to_contain_text("Nothing chosen yet")
    assert state(page, "origin") is None
    expect(page.locator("#distance-row")).to_be_hidden()


def test_choosing_countries_keeps_the_rest_of_the_map_dark(page):
    expect(page.locator("#country-summary")).to_have_text("All countries")
    page.locator("#country-summary").click()
    page.locator('.chip[data-country="IT"]').click()
    expect(page.locator("#country-summary")).to_have_text("Italy")
    expect(page.locator(".results__count")).to_have_text("21 regions fit")
    choose(page, "Seaside")
    page.wait_for_function("() => window.ET.state.filters.coast === 'high'")
    expect(page.locator(".results__list button").first).to_contain_text("Italy")
    page.locator('.chip[data-country="EL"]').click()
    expect(page.locator("#country-summary")).to_have_text("Italy, Greece")
    expect(page).to_have_url(re.compile(r"\?coast=high&countries=IT,EL$"))
    lit = page.evaluate("() => Object.keys(window.ET.state.scores).filter(window.ET.isMatch)")
    assert lit and all(region_id[:2] in ("IT", "EL") for region_id in lit)


def test_a_link_with_countries_and_a_card_outside_them(context, base_url):
    page = open_page(context, base_url, "?countries=it,nope,IT&region=ES61")
    assert state(page, "countries") == ["IT"]
    expect(page.locator("#drawer-title")).to_have_text("Andalusia")
    expect(page.locator(".fit__score")).to_have_text("Outside your limits")
    expect(page.locator(".fit__row")).to_contain_text("Not in the countries you chose")


def test_surprise_me_opens_a_region_that_fits(page):
    choose(page, "Hot", "Seaside")
    expect(page.locator(".results__count")).to_be_visible()
    page.locator("#surprise").click()
    expect(page.locator("#drawer")).to_be_visible()
    picked = state(page, "selected")
    assert page.evaluate("(id) => window.ET.isMatch(id)", picked)
    # A second press opens a different region.
    page.locator("#surprise").click()
    page.wait_for_function("(id) => window.ET.state.selected !== id", arg=picked)


def test_surprise_me_with_nothing_chosen_opens_any_region(page):
    page.locator("#surprise").click()
    expect(page.locator("#drawer")).to_be_visible()
    assert state(page, "selected") in page.evaluate("() => Object.keys(window.ET.state.names)")


def test_surprise_me_says_so_when_nothing_fits(context, base_url):
    page = open_page(context, base_url, "?coast=high&countries=LI")  # Liechtenstein has no sea
    expect(page.locator(".results__count")).to_have_text("No region fits yet")
    page.locator("#surprise").click()
    expect(page.locator("#surprise")).to_contain_text("Loosen a filter")
    expect(page.locator("#drawer")).to_be_hidden()


# ---------- Region, city and places ----------

def test_a_region_card_explains_the_fit_and_the_best_months(page):
    choose(page, "Hot", "Seaside")
    page.locator(".results__list button").first.click()
    expect(page.locator("#drawer")).to_be_visible()
    expect(page.locator(".fit__score")).to_contain_text("% fit")
    expect(page.locator(".fit__row")).to_have_count(2)
    expect(page.locator(".year__month")).to_have_count(12)
    expect(page.locator('[data-section="year"] .chart__caption')).to_contain_text("Fits")
    expect(page.locator(".chart svg")).to_be_visible()


def test_choosing_a_month_bar_switches_the_month(page):
    choose(page, "Hot")
    page.locator(".results__list button").first.click()
    page.locator(".year__month").nth(0).click()
    expect(page.locator("#month-note")).to_contain_text("January")
    expect(page.locator('.year__month[aria-pressed="true"]')).to_have_attribute("aria-label", re.compile("January"))
    assert state(page, "month") == 1


def test_best_months_are_left_out_when_no_filter_depends_on_the_month(page):
    choose(page, "Seaside")
    page.locator(".results__list button").first.click()
    expect(page.locator(".fit__score")).to_be_visible()
    expect(page.locator('[data-section="year"]')).to_have_count(0)


def test_a_city_card_lists_places_and_pins_them(context, base_url):
    page = open_page(context, base_url, "?region=ES61")
    page.locator(".city-list button", has_text="Seville").click()
    expect(page.locator("#drawer-title")).to_have_text("Seville")
    expect(page.locator(".place-list li").first).to_be_visible()
    assert page.locator(".place-pin").count() == page.locator(".place-list li").count()
    page.locator(".place-list button").first.hover()
    expect(page.locator(".place-pin.is-active")).to_have_count(1)
    page.locator("#drawer-back").click()
    expect(page.locator("#drawer-title")).to_have_text("Andalusia")
    expect(page.locator(".place-pin")).to_have_count(0)


def test_escape_closes_the_card(context, base_url):
    page = open_page(context, base_url, "?region=ES61")
    expect(page.locator("#drawer")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#drawer")).to_be_hidden()
    assert state(page, "selected") is None


# ---------- Base map and theme ----------

def test_city_names_are_not_drawn_twice(context, base_url):
    # Every base map prints city names itself, so ours appear only on hover.
    page = open_page(context, base_url, "?region=ES61")
    expect(page.locator(".city-list button").first).to_be_visible()
    for name in ("dark", "terrain", "satellite"):
        page.locator(f'.basemaps button[data-basemap="{name}"]').click()
        expect(page.locator(".city-label")).to_have_count(0)


def test_the_warm_theme_is_remembered(page):
    expect(page.locator("html")).not_to_have_attribute("data-theme", "warm")
    page.locator('.themes button[data-theme-choice="warm"]').click()
    expect(page.locator("html")).to_have_attribute("data-theme", "warm")
    page.reload(wait_until="domcontentloaded")
    expect(page.locator("html")).to_have_attribute("data-theme", "warm")
    expect(page.locator('.themes button[data-theme-choice="warm"]')).to_have_attribute("aria-pressed", "true")
    page.locator('.themes button[data-theme-choice="night"]').click()
    expect(page.locator("html")).not_to_have_attribute("data-theme", "warm")


# ---------- Compare ----------

def pick_for_comparison(page, position):
    page.locator(".results__list button").nth(position).click()
    button = page.locator('#drawer-actions [data-action="compare"]')
    expect(button).to_have_attribute("aria-pressed", "false")
    button.click()
    expect(page.locator('#drawer-actions [data-action="compare"]')).to_have_attribute("aria-pressed", "true")


def test_comparing_regions_side_by_side(page):
    choose(page, "Hot", "Seaside", "Jul")
    pick_for_comparison(page, 0)
    expect(page.locator("#compare-tray")).to_contain_text("Add one more region")
    pick_for_comparison(page, 2)
    page.locator(".tray__go").click()
    expect(page.locator("#compare")).to_be_visible()
    expect(page.locator(".compare__name")).to_have_count(2)
    expect(page.locator(".compare__fit")).to_have_count(2)
    expect(page.locator(".compare__label", has_text="Best months")).to_be_visible()
    # The table follows the month chosen on the right.
    choose(page, "Jan")
    expect(page.locator(".compare__label", has_text="Temperature")).to_contain_text("January")
    page.keyboard.press("Escape")
    expect(page.locator("#compare")).to_be_hidden()
    expect(page.locator("#drawer")).to_be_visible()  # Escape closed the comparison only


def test_no_more_than_three_regions_can_be_compared(page):
    choose(page, "Seaside")
    for position in range(3):
        pick_for_comparison(page, position)
    page.locator(".results__list button").nth(3).click()
    button = page.locator('#drawer-actions [data-action="compare"]')
    expect(button).to_have_attribute("aria-pressed", "false")
    expect(button).to_be_disabled()
    page.locator(".tray__remove").first.click()
    expect(page.locator('#drawer-actions [data-action="compare"]')).to_be_enabled()
    assert len(state(page, "compare")) == 2


def outline_colour(page, region_id):
    """The colour Leaflet drew a region's outline in."""
    return page.evaluate("(id) => window.ET.layersById[id].options.color", region_id)


def test_compared_regions_are_outlined_on_the_map(page):
    choose(page, "Seaside")
    pick_for_comparison(page, 0)
    pick_for_comparison(page, 1)
    first, second = state(page, "compare")
    ordinary = page.evaluate("() => Object.keys(window.ET.layersById).find((id) => !window.ET.state.compare.includes(id))")
    assert outline_colour(page, first) == outline_colour(page, second)
    assert outline_colour(page, first) != outline_colour(page, ordinary)
    # Still marked on the light terrain map, in a darker shade.
    dark_shade = outline_colour(page, first)
    page.locator('.basemaps button[data-basemap="terrain"]').click()
    assert outline_colour(page, first) not in (dark_shade, outline_colour(page, ordinary))
    # Leaving the comparison takes the mark away.
    page.locator(".tray__remove").first.click()
    assert outline_colour(page, first) == outline_colour(page, ordinary)
    assert outline_colour(page, second) != outline_colour(page, ordinary)


def test_saved_regions_carry_a_heart_on_the_map(context, base_url):
    page = open_page(context, base_url, "?region=ES61")
    expect(page.locator(".saved-mark")).to_have_count(0)
    page.locator('#drawer-actions [data-action="save"]').click()
    expect(page.locator(".saved-mark")).to_have_count(1)
    expect(page.locator(".saved-mark")).to_have_attribute("title", "Andalusia (saved)")
    # Saved cities have their own dot already; only regions get a heart.
    page.locator(".city-list button", has_text="Seville").click()
    page.locator('#drawer-actions [data-action="save"]').click()
    expect(page.locator(".saved-mark")).to_have_count(1)
    # The heart is still there after a reload, and goes when the region is removed.
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator(".saved-mark")).to_have_count(1)
    page.locator(".saved-mark").click()
    expect(page.locator("#drawer-title")).to_have_text("Andalusia")
    page.locator('.saved__remove[aria-label*="Andalusia"]').click()
    expect(page.locator(".saved-mark")).to_have_count(0)


def test_a_region_card_suggests_regions_like_it(context, base_url):
    page = open_page(context, base_url, "?region=ES61")
    section = page.locator('[data-section="similar"]')
    expect(section.locator(".similar-list button")).to_have_count(5)
    expect(section.locator(".similar-list__score").first).to_contain_text("% alike")
    expect(section.locator(".fineprint")).to_contain_text("Compared on climate")
    first = section.locator(".similar-list__name").first.evaluate("(node) => node.firstChild.textContent")
    section.locator(".similar-list button").first.click()
    expect(page.locator("#drawer-title")).to_have_text(first)


# ---------- Saved places ----------

def test_saved_places_survive_a_reload(context, base_url):
    page = open_page(context, base_url, "?region=ES61")
    expect(page.locator("#saved")).to_be_hidden()
    page.locator('#drawer-actions [data-action="save"]').click()
    expect(page.locator('#drawer-actions [data-action="save"]')).to_have_text("Saved")
    page.locator(".city-list button", has_text="Seville").click()
    expect(page.locator("#drawer-title")).to_have_text("Seville")
    page.locator('#drawer-actions [data-action="save"]').click()
    expect(page.locator("#saved-list li")).to_have_count(2)

    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#saved-list li")).to_have_count(2)
    page.locator(".saved__open", has_text="Seville").click()
    expect(page.locator("#drawer-title")).to_have_text("Seville")
    expect(page.locator('#drawer-actions [data-action="save"]')).to_have_text("Saved")
    # Removing it from the list also resets the button on the open card.
    page.locator('.saved__remove[aria-label*="Seville"]').click()
    expect(page.locator("#saved-list li")).to_have_count(1)
    expect(page.locator('#drawer-actions [data-action="save"]')).to_have_text("Save")


# ---------- Links ----------

def test_the_address_follows_the_view(page):
    choose(page, "Hot", "Seaside", "Jul")
    expect(page.locator(".results__count")).to_be_visible()
    page.locator("#threshold").fill("80")
    page.locator(".results__list button").first.click()
    expect(page.locator("#drawer")).to_be_visible()
    expect(page).to_have_url(re.compile(r"\?temperature=high&coast=high&month=7&fit=80&region=[A-Z0-9]+$"))
    page.locator("#drawer-close").click()
    expect(page).to_have_url(re.compile(r"\?temperature=high&coast=high&month=7&fit=80$"))
    page.locator("#clear-filters").click()
    expect(page).to_have_url(re.compile(r"\?month=7&fit=80$"))


def test_a_link_opens_the_same_view(context, base_url):
    page = open_page(context, base_url, "?temperature=high&coast=high&month=7&fit=80&region=ES61&map=terrain")
    expect(page.locator("#drawer-title")).to_have_text("Andalusia")
    expect(page.locator(".fit__score")).to_contain_text("% fit")
    assert state(page, "filters") == {"temperature": "high", "coast": "high"}
    assert state(page, "month") == 7
    assert state(page, "threshold") == 80
    assert state(page, "basemap") == "terrain"
    expect(page.locator('.segments button[data-filter="temperature"][data-level="high"]')).to_have_attribute("aria-pressed", "true")


def test_a_link_to_a_city_and_a_comparison(context, base_url):
    page = open_page(context, base_url, "?city=seville-es&compare=ES61,EL30")
    expect(page.locator("#drawer-title")).to_have_text("Seville")
    expect(page.locator(".tray__chip")).to_have_count(2)
    page = open_page(context, base_url, "?compare=ES61,EL30&show=compare")
    expect(page.locator(".compare__name")).to_have_count(2)


def test_a_broken_link_still_opens_the_page(context, base_url):
    page = open_page(context, base_url, "?region=ZZ99&month=13&fit=abc&coast=sideways&compare=ES61,NOPE,ES61&temperature=high")
    expect(page.locator(".results__count")).to_be_visible()
    assert state(page, "filters") == {"temperature": "high"}
    assert state(page, "month") is None
    assert state(page, "threshold") == 70
    assert state(page, "compare") == ["ES61"]
    expect(page.locator("#drawer")).to_be_hidden()
    expect(page).to_have_url(re.compile(r"\?temperature=high&compare=ES61$"))


# ---------- When things go wrong ----------

def test_a_server_that_stops_answering_is_explained(page):
    page.route("**/api/match", lambda route: route.abort())
    choose(page, "Hot")
    expect(page.locator("#status")).to_contain_text("The server didn't answer")
    page.unroute("**/api/match")
    choose(page, "Seaside")
    expect(page.locator(".results__count")).to_be_visible()
    expect(page.locator("#status")).to_be_hidden()


# ---------- Travel profiles together with the distance and country limits ----------

def test_choosing_a_profile_keeps_the_distance_and_country_limits(context, base_url):
    page = open_page(context, base_url, "?from=istanbul&maxkm=1500&countries=IT,EL")
    page.get_by_text("Cultural Trip", exact=True).first.click()
    page.wait_for_function("() => window.ET.state.presetId === 'cultural'")
    assert state(page, "origin") == "istanbul"
    assert state(page, "maxKm") == 1500
    assert state(page, "countries") == ["IT", "EL"]
    page.wait_for_function("() => location.search.includes('preset=cultural') && location.search.includes('from=istanbul')")
    assert "countries=IT,EL" in page.evaluate("() => location.search")


def test_switching_between_profiles_keeps_the_limits(context, base_url):
    page = open_page(context, base_url, "?preset=beach&temperature=high&rainfall=low&coast=high&month=7&from=ankara&maxkm=2000")
    page.wait_for_function("() => window.ET.state.presetId === 'beach'")
    page.get_by_text("Nature Escape", exact=True).first.click()
    page.wait_for_function("() => window.ET.state.presetId === 'nature'")
    assert state(page, "origin") == "ankara"
    assert state(page, "maxKm") == 2000


def test_a_profile_link_with_limits_opens_the_same_view(context, base_url):
    page = open_page(context, base_url, "?preset=beach&temperature=high&rainfall=low&coast=high&month=7&from=istanbul&maxkm=1000&countries=IT,EL")
    page.wait_for_function("() => window.ET.state.ranked.length > 0")
    assert state(page, "presetId") == "beach"
    assert state(page, "origin") == "istanbul"
    assert state(page, "maxKm") == 1000
    assert state(page, "countries") == ["IT", "EL"]
    ranked = page.evaluate("() => window.ET.state.ranked")
    assert any(r["outside"] for r in ranked) and any(not r["outside"] for r in ranked)
    assert all("distance_km" in r for r in ranked)


def test_changing_a_filter_by_hand_drops_the_profile_but_not_the_limits(context, base_url):
    page = open_page(context, base_url, "?preset=beach&temperature=high&rainfall=low&coast=high&month=7&from=istanbul&maxkm=1000")
    page.wait_for_function("() => window.ET.state.presetId === 'beach'")
    choose(page, "Wild")
    page.wait_for_function("() => window.ET.state.presetId === null")
    assert state(page, "origin") == "istanbul"
    assert state(page, "maxKm") == 1000


def test_clear_filters_clears_the_profile_and_the_limits(context, base_url):
    page = open_page(context, base_url, "?preset=beach&temperature=high&rainfall=low&coast=high&month=7&from=istanbul&maxkm=1000&countries=IT")
    page.wait_for_function("() => window.ET.state.presetId === 'beach'")
    page.locator("#clear-filters").click()
    page.wait_for_function("() => window.ET.state.presetId === null")
    assert state(page, "filters") == {}
    assert state(page, "origin") is None
    assert state(page, "countries") == []
    assert "preset" not in page.evaluate("() => location.search")


def test_the_comparison_report_is_asked_for_with_the_limits(context, base_url):
    page = open_page(context, base_url, "?coast=high&from=istanbul&maxkm=1500&countries=IT,EL,ES&compare=ITF4,EL43,ES61&show=compare")
    page.wait_for_selector("#compare-export-pdf:not([disabled])")
    with page.expect_request("**/api/compare/export/pdf") as request:
        with page.expect_download():
            page.locator("#compare-export-pdf").click()
    sent = request.value.post_data_json
    assert sent["origin"] == "istanbul"
    assert sent["max_km"] == 1500
    assert sent["countries"] == ["IT", "EL", "ES"]
    assert sent["region_ids"] == ["ITF4", "EL43", "ES61"]
