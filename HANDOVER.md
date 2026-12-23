# Handover

For the teammate opening this project for the first time. It says what exists, where each thing lives, how to change it, and what is left to do.

Read this file, then `STATUS.md` (what is real data and what is an estimate), then pick a task from `docs/tasks.md`.

## Start here

1. Run the app: double-click `run.bat` on Windows, or run `./run.sh` on Mac and Linux. The first run sets everything up and opens http://127.0.0.1:5000. `README.md` has the manual steps if the script fails, and how to turn on the AI.
2. Click around for five minutes: choose a travel profile, set a distance limit, open a lit region, open one of its cities, compare two regions and download the PDF, save one, plan a short trip, switch the theme.
3. Run the tests: `venv\Scripts\python -m pytest` (Windows) or `venv/bin/python -m pytest`. Everything should pass before you change anything.
4. Read "How a click travels" below, then open the one or two files your task touches.

The app needs internet while it runs, because the base map and the two fonts come from other servers. Without internet the panels and region outlines still work on an empty background.

## What the app does

A visitor chooses what they want from a trip. Every region of Europe gets a score from 0 to 100 against those choices, and the regions at or above the fit line glow on the map.

| Feature | Where the visitor sees it |
|---|---|
| Search for a region or city by name | Top of the right panel |
| Six travel profiles (Beach Holiday and others) with suggested months | "Travel Preferences" in the right panel |
| Six filters, a month and a fit line | Right panel |
| Distance from Istanbul, Ankara or Izmir, and a country filter | Right panel, under the month |
| Glowing regions and a ranked list | Map and right panel |
| Region card: fit, best months, climate, cities | Left panel after clicking a region |
| City card: notes, place pins and a list | Left panel after clicking a city |
| Regions like this, and "Surprise me" | Region card; the button in the right panel |
| Compare two or three regions, download as PDF | "Compare" on a region card, then the tray over the map |
| Trip planner: days, places, activities, notes, a map and a PDF | "My Trip Planner" box at the top of the right panel |
| Saved regions and cities | "Save" on a card, then the list in the right panel |
| A link that reopens the same view | The address bar, or "Copy a link to this view" |
| Night and warm themes | Moon and sun buttons, top right |
| Dark, terrain and satellite base maps | Buttons at the bottom of the map |

## How a click travels

```
 Browser (static/js)                  Flask (app.py)              Data (data/*.json)
 ───────────────────                  ──────────────              ──────────────────
 choose "Hot"                                                     regions.json
   app.js: toggleFilter()                                         cities.json
   app.js: runMatch()   ── POST /api/match ──▶ matcher.score_all  places.json
                           (with a profile: preset_matcher + matcher.apply_limits)
                        ◀── a score per region ──                    ▲
   app.js: restyleRegions(), renderResults()                         │ read once at start
   emit("match:updated")                                             │ by store.py
     share.js  rewrites the address
     saved.js  refreshes the scores in the saved list             scripts/build_data.py
     compare.js refreshes an open comparison                      writes these three files
```

The server holds no state between requests. Filters, profile, limits, month, fit line, the open card, saved places, planned trips and the theme all live in the browser.

## Where things are

### Python

| File | What it holds |
|---|---|
| `app.py` | The Flask app: one page and the JSON API. No scoring logic. |
| `matcher.py` | The filter definitions and every scoring rule. No Flask code, so it can be read and tested alone. |
| `ai_core.py`, `ai_chat.py` | The AI assistant: sentence to filters, conversation, routes, checks on what the model says, and the fallback rules. |
| `ai_routes.py` | Flask addresses under `/api/ai/`. They forward to the AI service and check its answer. |
| `ai_service/main.py` | The FastAPI service on port 8000 that holds the key and asks the language model. |
| `store.py` | Loads the three JSON files once and answers lookups. |
| `similar.py` | Finds the regions most like a given one ("Regions like this"). |
| `presets.py` | The six travel profiles: their filters, weights and good months. |
| `preset_matcher.py` | Scoring with a travel profile, including which regions are eligible. |
| `search.py` | Name search with accents and other spellings. |
| `comparison_export.py`, `comparison_pdf.py` | The comparison report, as CSV and as PDF (ReportLab). |
| `trip_planner.py`, `trip_planner_pdf.py` | Checks and statistics for a planned trip, and its PDF itinerary. |
| `scripts/build_data.py` | Entry point of the data build; runs the steps below in order. |
| `scripts/common.py` | Shared helpers: `fetch` (download with cache and retries), JSON read and write, country names. |
| `scripts/geometry.py` | Region outlines, area, coast share, mountain share. |
| `scripts/cities.py` | Picks the main cities per region and measures how built-up each region is. |
| `scripts/climate.py` | Monthly temperature and rainfall from NASA POWER, with Open-Meteo as a fallback. |
| `scripts/heritage.py` | World Heritage sites and castles per region from Wikidata. |
| `scripts/places.py` | City notes and places from Wikivoyage. |
| `scripts/merge.py` | Combines `data/computed/` and `data/curated/` into the three files the app reads. |

### JavaScript

Plain scripts, no build step and no framework. `app.js` creates one shared object, `window.ET`. The other files add a feature each by listening to events on it. A feature can be removed by deleting its file and its `<script>` line in `templates/index.html`.

| File | What it holds |
|---|---|
| `static/js/app.js` | Map, base maps, theme, filter panel, matching, results list, the left panel ("drawer") and the region card. |
| `static/js/cities.js` | City dots, city names on the map, the city card. |
| `static/js/places.js` | Place pins and the place list inside a city card. |
| `static/js/year.js` | The "Best months" bars in the region card. |
| `static/js/compare.js` | The Compare button, the tray over the map and the comparison table. |
| `static/js/saved.js` | The Save button and the Saved list. Stored in the browser only. |
| `static/js/share.js` | Keeps the address in step with the view, reads it on load, and the copy-link button. |
| `static/js/ai.js` | The assistant's chat, "Why this region?" and "Plan a route". The chat is kept in the browser. |
| `static/js/similar.js` | "Regions like this" in the region card. |
| `static/js/surprise.js` | The "Surprise me" button. |
| `static/js/search.js` | The search box and its suggestions. |
| `static/js/presets.js` | The travel profile panel and the suggested months. |
| `static/js/trip_planner.js`, `static/js/trip_map.js` | The trip planner and its map. Trips are stored in the browser. |

### Events

Scripts talk through `ET.on(name, handler)` and `ET.emit(name, payload)`.

| Event | Sent when | Payload |
|---|---|---|
| `ready` | The map data has loaded | `state` |
| `match:updated` | Filters, month or the fit line changed and the scores are in | `state` |
| `region:render` | A region card is about to open. Add sections to `body` or buttons to `actions`. | `{ region, body, actions, changed }` |
| `region:opened` | The region card is on screen | `{ region, changed }` |
| `city:render` | A city card is about to open. Same idea as `region:render`. | `{ city, body, actions }` |
| `city:opened` | The city card is on screen | `{ city }` |
| `city:closed` | The visitor left a city | `{ cityId }` |
| `drawer:closed` | The left panel was closed | `{ regionId }` |
| `basemap:changed` | Dark, terrain or satellite was chosen | `{ name }` |
| `compare:changed` | The comparison list changed, or the comparison opened or closed | `{ ids }` |
| `saved:changed` | A place was saved or removed | `{ saved }` |
| `trip:changed` | A planned trip was created or changed | `{ tripId }` |
| `trip:opened`, `trip:closed` | The trip planner opened or closed | `{}` |

`ET.state` holds what is on screen: `filters`, `presetId` (a travel profile or `null`), `origin`, `maxKm`, `countries`, `month`, `threshold`, `scores`, `ranked`, `selected` (open region id), `view` (`"region"`, `"city"` or `null`), `cityId`, `basemap`, `compare`, `compareOpen`.

### Styles

`static/css/style.css` is one file. Colours are variables at the top: the `:root` block is the night theme and `:root[data-theme="warm"]` is the warm one. Use the variables, never a fixed colour, or the warm theme breaks. Three variables (`--sea`, `--map-ink`, `--map-glow`) are for things drawn on the map and stay the same in both themes.

### Data

| Folder or file | Written by | Edit by hand? |
|---|---|---|
| `data/curated/*.json` | People | Yes. Hand-written names, summaries, estimates and places. |
| `data/computed/*.json` | Build steps | No. Re-run the step. |
| `data/regions.json`, `cities.json`, `places.json` | `merge` step | No. They are overwritten by the next build. |
| `data/cache/` | Downloads | Not in Git. Safe to delete; the next build downloads again. |
| `static/geo/nuts2.geojson` | `boundaries` step | No. |

`SCHEMA.md` describes every field.

## How to make common changes

### Add a filter

1. `matcher.py`: add an entry to `FILTERS` with a label and three level names. The panel draws itself from this list, so the buttons appear without touching JavaScript.
2. Give every region a value from 0 to 1 for it: either a new key in `features` (written by `scripts/merge.py`) or, for something that changes by month, a branch in `matcher.feature_value`.
3. Add a row to `compare.js` only if the default row is not enough; it lists all filters automatically.
4. Tests: `tests/test_matcher.py` for the scoring, `tests/test_data.py` so every region has the new value or `null`.

### Add a section to the region or city card

Listen for the render event in your own file and add to `body`:

```js
ET.on("region:render", ({ region, body }) => {
  body.push(ET.h("section", {}, ET.h("h3", {}, "Getting there"), ET.h("p", {}, "...")));
});
```

`ET.h(tag, attributes, ...children)` builds an element. Text is always inserted as text, never as HTML, so data from Wikivoyage cannot inject markup.

### Add a button under a card title

Push a button to `actions` in the same event. Use the class `action-button`. `saved.js` is the shortest example.

### Add a data source

1. Write `scripts/<name>.py` with pure parsing functions and one `build_<name>()` that downloads with `common.fetch` and writes `data/computed/<name>.json`.
2. Register it in `STEPS` in `scripts/build_data.py`.
3. Read the new file in `scripts/merge.py` and record where each value came from in `sources`.
4. Test the parsing functions with a small made-up answer. `tests/test_fetch.py` shows how to stand in for the network.

### Call `ET.applyState`

`ET.applyState(choices)` sets several choices at once and runs the match. It changes `origin`, `maxKm` and `countries` only when `choices` names them, so a caller that leaves them out keeps the visitor's limits. `presets.js` relies on this. A shared link names all of them.

### Add an API address

Add a function in `app.py` inside `create_app`. Return `jsonify({"error": "..."})` with a 400 or 404 for bad input; the page shows that text to the visitor. Test it in `tests/test_app.py`.

## Tests

| Command | What runs |
|---|---|
| `pytest` | Everything that is installed. |
| `pytest tests/test_matcher.py` | Scoring rules. |
| `pytest tests/test_app.py` | The API. |
| `pytest tests/test_apply_limits.py` | Travel profiles together with the distance and country limits. |
| `pytest tests/test_presets.py tests/test_preset_matcher.py` | Travel profiles and their scoring. |
| `pytest tests/test_search.py` | Name search. |
| `pytest tests/test_comparison_*.py` | The comparison report, CSV and PDF. |
| `pytest tests/test_ai.py tests/test_ai_chat.py` | The AI assistant, with a stand-in for the language model. |
| `pytest tests/test_trip_planner*.py` | The trip planner and its PDF. |
| `pytest tests/test_data.py` | The data files agree with each other. |
| `pytest tests/test_scripts.py tests/test_fetch.py` | Build-script parsing and download handling, with no network. |
| `pytest tests/browser` | The page in a real Chromium. |

The browser tests are skipped unless Playwright is installed:

```bash
pip install -r requirements-browser.txt
playwright install chromium
```

They block every request that is not to the local server, so they need no internet and never see the base map.

## What has not been checked

`STATUS.md` has the full list. The three that matter most:

1. **The data downloads have never run against the real services.** Climate, heritage and Wikivoyage steps were written and tested with made-up answers only. Until someone runs `python -m scripts.build_data all`, 282 of 328 regions cannot be scored on temperature or rainfall. This is the first task in `docs/tasks.md`.
2. **`run.bat` works on Windows, `run.sh` on Linux.** `start_all.bat` also starts the AI service; try it with a real key before a demo.
3. **The page was built without seeing the base map.** The environment it was built in could not load map tiles. Only the terrain map has since been seen on a real computer. The dark map (changed to Esri's after that), the satellite map and the warm theme over a real map have not been reviewed.

## Decisions already made

Change these only on purpose, as a team.

- English interface. Travel only, no "where to live".
- Filters are three buttons each, not sliders. No budget filter: prices change too much to keep honest.
- The map never zooms by itself when filters change. It moves only when the visitor opens something.
- A region with no data for a chosen filter gets no score and a dashed outline. It is not treated as a bad match.
- The app runs on a laptop for the demo. The phone layout from an earlier stage is still in the stylesheet (`@media (max-width: 820px)`) but the newer features were not designed or tested for it.
- No accounts and no database. Saved places and planned trips stay in the visitor's browser.
- A travel profile is a set of filters with its own scoring. Changing any filter by hand drops the profile; the distance and country limits stay.
- The PDF reports are made on the server with ReportLab and the DejaVu fonts in `static/fonts/`, so letters such as ğ, ş and ü print correctly.

## Working together

`CONTRIBUTING.md` has the Git workflow: one branch per task, small commits, a pull request, a teammate's review. Run `pytest` before you push.
