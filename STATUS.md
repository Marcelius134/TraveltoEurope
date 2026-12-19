# Status

Last updated: 19 December 2026
## Done and working

- Flask app with a JSON API
- Dark map of 328 NUTS-2 regions (EU, EFTA, the United Kingdom, Turkey and the western Balkans)
- Filter panel: temperature, rainfall, sea and coast, mountains and wild nature, historic feel, crowds
- Month choice; without one, temperature and rainfall use June to August
- Fit threshold slider (70% by default); regions at or above it glow, brighter for a closer fit
- Region card: fit breakdown per filter, best months for the chosen filters, summary, climate chart, cities
- 1,238 city dots; city card with notes and ideas
- Place pins with a matching list; hovering or clicking one highlights the other
- Compare two or three regions side by side
- Save regions and cities; the list is kept in the browser
- The page address follows the view, so a copied link reopens the same filters, region or city
- Dark, terrain and satellite base maps
- Two colour themes for the panels, night and warm, switched with the moon and sun buttons; the choice is remembered
- Data build script with one step per source; downloads are cached, retried and resumable
- Start scripts: `run.bat` and `run.sh`
-- 692 passing automated Python tests, including 31 destination search tests, 215 travel preference preset tests and 348 comparison export tests; 1 skipped
- 20 existing browser tests
- Manual destination search checks completed, including keyboard navigation, theme compatibility and mobile layout

- Region and city search with autocomplete suggestions
- Search results display destination names, countries and destination types
- Up to eight suggestions, with regions listed before cities
- Case-insensitive and accent-insensitive destination search
- Alternative destination names, such as Sevilla/Seville and München/Munich
- Keyboard navigation using Arrow Up, Arrow Down, Enter and Escape
- Direct map navigation from search results
- Responsive search interface compatible with night and warm themes
- Client-side search with destination data loaded once by the search module
- Flask destination search endpoint (`/api/search`)


### Travel Preference Presets

- Six predefined travel profiles: Beach Holiday, Nature Escape,
  Cultural Trip, Quiet Retreat, Winter Escape and Balanced Trip
- Profile-specific weighted matching algorithm implemented in Python
- Eligibility rules based on destination characteristics and climate
- Temperature-sensitive suitability scoring
- Seasonal compatibility checks and recommended travel months
- Automatic synchronization between presets and manual filters
- Responsive, collapsible travel preference panel
- Recommended month indicators and seasonal guidance
- Flask API endpoints for preset listing, details and seasonal evaluation
- Profile-specific matching through `/api/match`
- Monthly suitability calculations through `/api/regions/<region_id>/year`
- Shareable URLs that preserve the selected travel profile
- Backward compatibility with existing manual filters and shared URLs
- Validation of invalid preset IDs, filter combinations and months
- Missing climate data is handled without generating artificial scores

### Travel Preference Preset Testing

- 215 additional automated tests
- 43 final profile matching integration tests
- 102 passing Flask API tests in total
- 72 profile-month combinations evaluated
- Monthly and annual API score consistency verified
- 10 final manual browser tests completed successfully
- 12 Share Link browser tests completed successfully
- Full regression suite: 344 passed, 1 skipped

### Seasonal Ranking Evaluation

| Travel profile | Previous unique rankings | Updated unique rankings |
|---|---:|---:|
| Beach Holiday | 8/12 | 8/12 |
| Nature Escape | 9/12 | 11/12 |
| Cultural Trip | 11/12 | 12/12 |
| Quiet Retreat | 1/12 | 12/12 |
| Winter Escape | 7/12 | 7/12 |
| Balanced Trip | 11/12 | 12/12 |
| Total | 47/72 | 62/72 |

The updated algorithm produces more season-sensitive rankings.
Ranking diversity is a diagnostic metric, not an independently
validated measure of recommendation accuracy.


### Destination Comparison Export

- Python-based CSV and PDF report generation
- Export support for two or three selected regions
- Reports preserve the selected travel profile, month,
  manual filters and fit threshold
- Shared matching calculations with the existing recommendation system
- Match scores, eligibility status and recommended travel months
- Temperature, rainfall, coast, nature, historic feel and crowd indicators
- Explicit handling of missing climate and destination data
- CSV formula injection protection
- UTF-8 CSV encoding with BOM
- Flask CSV export endpoint (`/api/compare/export`)
- Flask PDF export endpoint (`/api/compare/export/pdf`)
- PDF generation using ReportLab
- Landscape PDF layout with EuropeTravel branding
- Colour-coded suitability scores and progress bars
- Compact destination comparison table
- Separate destination guide with descriptions,
  highlights and main cities
- Automatic page numbering and controlled page breaks
- Responsive Export PDF button in the comparison interface
- Download progress, success and error notifications
- Protection against repeated export requests during downloads
- CSV backend retained for compatibility
- PDF is the only export format exposed in the user interface

### Comparison Export Testing

| Test category | Passing tests |
|---|---:|
| CSV unit tests | 89 |
| CSV API integration tests | 75 |
| PDF unit tests | 97 |
| PDF API integration tests | 87 |
| Total additional tests | 348 |

Automated testing covers:

- Two-region and three-region reports
- All six travel preference profiles
- All twelve travel months
- Manual filters and empty filter selections
- Valid and invalid fit thresholds
- Missing climate data
- Invalid and duplicate region IDs
- Invalid JSON requests
- PDF file integrity and metadata
- PDF text extraction and selected accented characters
- Page numbering and two-page reference report layout
- HTTP response headers and attachment filenames
- Matching score consistency with the recommendation API
- Backward compatibility with the CSV endpoint

Seven final manual browser checks were completed successfully.

Full regression suite: 692 passed, 1 skipped.
Total execution time: 7.80 seconds.


## Works, but on estimates until the data build has been run

Run `python -m scripts.build_data all` (see `README.md`) to replace most of these.

| What | Now | After the data build |
|---|---|---|
| Climate | Hand-written monthly figures for 46 regions; the other 282 have none and can't be scored on temperature or rainfall | Measured climate for all regions |
| Historic feel | Hand-written score for the same 46 regions; none for the rest | Wikidata counts for the rest. The 46 keep their hand-written score |
| City notes | Hand-written for 14 cities | Wikivoyage text for every city that has an article |
| Places | 71 hand-written places in 14 cities, positions typed from memory | Wikivoyage listings for other cities. The 14 keep their hand-written places |

The 46 regions and 14 cities with hand-written content are listed in `data/curated/`.

## Not verified

- **The download steps have never run against the real services.** The environment this was built in could only reach GitHub, so `climate`, `heritage` and `places` were written from knowledge of the APIs and tested with made-up sample responses. Expect to fix small things on the first real run. `boundaries`, `geometry` and `cities` did run for real.
- `run.bat` was successfully tested on Windows.
  `run.sh` was previously tested on Linux.
- **Most of the page has not been seen over its base map.** Map tiles could not load in the build environment. Only the terrain map was seen on a real computer. The dark map (now Esri's dark gray; the first choice, CARTO, turned out to need a key), the satellite map, the warm theme over a real map, and the compare tray over a real map have not been reviewed.
- Only Chromium was tried, at widths of 1280 and 1366 pixels. Firefox, Edge and Safari have not been.

## Known limits

- "Mountains and wild nature" is a proxy: the share of the region covered by Natural Earth mountain ranges, plus how thinly settled it is. Forests and lakes are not measured, so Finland or the Scottish Highlands score lower than they should unless hand-written.
- "Crowds" is the population living in towns over 15,000 per km². It ignores tourists, so a quiet region with a busy summer coast reads as quiet.
- The Wikidata heritage score counts World Heritage sites and castles. Larger regions have more of both.
- GeoNames sometimes lists a suburb or beach as a city (for example "Acilia-Castel Fusano-Ostia Antica" in Lazio).
- Region names are Eurostat's, in the local language, except for the 46 with hand-written English names.
- The Canary Islands and the French overseas regions are not in the outline file used.
- City names come from the base map itself, so small towns are only named when you hover their dot.
- Region outlines are simplified, so a coastal pin can sit slightly outside its region.
- Saved places live in one browser on one computer. A private window does not keep them.
- The app needs internet for the base map and the fonts. Without it the panels and outlines still work on an empty background.
- Built for a laptop screen. An early phone layout is still in the stylesheet, but compare, saved places and the tray were not designed or tested for it.
- The README screenshots were taken without map tiles, so their background is empty.
- Alternative destination names are supported through a predefined alias list.
- The Python API and client-side search currently maintain separate matching implementations.
- Travel profile weights, temperature targets and eligibility
  thresholds are heuristic and have not been scientifically validated.
- Climate-dependent profiles are limited by the availability of
  monthly climate data for only 46 of the 328 regions.
- Quiet Retreat recommendations are more season-sensitive, but
  the number of matching regions is reduced by missing climate data.
- Seasonal tourist crowd levels are not available. Crowd scores
  currently rely on static population-based indicators.
- Winter Escape evaluates cold weather and natural landscapes,
  not actual snowfall or ski resort availability.
  - CSV files may require manual delimiter and locale settings
  when imported into Microsoft Excel.
- CSV export remains available through the backend API,
  but is not exposed in the user interface.
- PDF page counts may vary depending on the number of
  selected regions and the length of destination descriptions.
- Full character coverage for all European languages
  has not yet been verified in PDF reports.
- Exported suitability scores depend on the existing
  heuristic matching algorithm and available destination data.

## What to do next

`docs/tasks.md` has fourteen tasks written as ready-to-paste issues, in a suggested order. The first is running the data build.
