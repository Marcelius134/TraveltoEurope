# Status

Last updated: 23 December 2026

## Done and working

- Flask app with a JSON API
- Dark map of 328 NUTS-2 regions (EU, EFTA, the United Kingdom, Turkey and the western Balkans)
- Filter panel: temperature, rainfall, sea and coast, mountains and wild nature, historic feel, crowds
- Month choice; without one, temperature and rainfall use June to August
- Fit threshold slider (70% by default); regions at or above it glow, brighter for a closer fit
- Region card: fit breakdown per filter, best months for the chosen filters, summary, climate chart, cities
- 1,238 city dots; city card with notes and ideas
- Place pins with a matching list; hovering or clicking one highlights the other
- Distance filter: start from Istanbul, Ankara or Izmir and keep regions within 250 to 5,000 km
- Country filter: keep the map to one or a few countries
- Travel profiles work together with the distance and country limits; shared links keep all of them
- The comparison report (PDF and CSV) shows the distance and which regions fall outside the limits
- Compare two or three regions side by side; compared regions have a purple outline on the map
- Save regions and cities; the list is kept in the browser; saved regions carry a heart on the map
- "Regions like this" in the region card: the five most similar regions
- "Surprise me" opens a random region that fits
- The page address follows the view, so a copied link reopens the same filters, region or city
- Dark, terrain and satellite base maps
- Two colour themes for the panels, night and warm, switched with the moon and sun buttons; the choice is remembered
- Data build script with one step per source; downloads are cached, retried and resumable
- AI assistant: a chat in English or Turkish that sets the filters, explains why a region fits and writes a day-by-day route. A FastAPI service talks to the language model (Google Gemini by default); without a key, keyword rules answer. The automated tests use a stand-in for the model
- Start scripts: `run.bat` and `run.sh` for the website, `start_all.bat` for the website and the AI service
- 1,439 tests without a browser and 37 in a real browser (run `python -m pytest`; the browser tests need `requirements-browser.txt`)
  - includes 31 destination search tests, 215 travel preference preset tests, 348 comparison export tests, 551 personal trip planner tests, 21 tests for travel profiles combined with the distance and country limits, 19 tests for the comparison report with limits and 120 tests for the AI assistant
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



### Personal Trip Planner

- Python-based personal itinerary management
- Creation and management of multiple named trips
- Flexible travel dates with automatic daily itinerary generation
- Support for trips lasting between 1 and 90 days
- Support for up to 30 locally saved trips
- Region and city destination search within the planner
- Integration with existing saved destinations
- Up to 10 destinations per day
- Destination removal, reordering and movement between days
- Prevention of duplicate destinations within the same day
- Up to 20 activities per destination
- Trip-level, day-level and destination-level notes
- Editing travel dates while preserving matching calendar days
- Confirmation before discarding planned days
- Automatic trip statistics and itinerary completion indicators
- Country, region, city, destination and activity statistics
- Stateless Flask API with server-side validation
- Browser LocalStorage persistence with versioned data
- Validation of stored itineraries during restoration
- Responsive personal trip planner interface
- Integration with the existing night and warm themes
- Interactive itinerary map with day-based marker colours
- Individual day and all-days map views
- Numbered destination markers and visit-order connections
- Marker popups containing destination and itinerary information
- Separation of overlapping destination markers
- PDF itinerary generation using ReportLab
- Portrait A4 reports with EuropeTravel branding
- Trip overview, statistics and completion progress
- Daily itinerary with destinations, activities and notes
- Automatic pagination and page numbering
- Embedded DejaVu fonts with the accompanying licence
- Unicode support for tested Turkish and European characters
- PDF download through the planner interface
- Download loading state and error handling

### Personal Trip Planner API

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/trips/create` | POST | Create a new trip |
| `/api/trips/validate` | POST | Validate an itinerary |
| `/api/trips/update` | POST | Update trip information |
| `/api/trips/destination` | POST | Manage destinations |
| `/api/trips/activity` | POST | Manage activities |
| `/api/trips/notes` | POST | Update itinerary notes |
| `/api/trips/summary` | POST | Calculate trip statistics |
| `/api/trips/validate-saved` | POST | Validate stored trips |
| `/api/trips/export/pdf` | POST | Export a PDF itinerary |

### Personal Trip Planner Testing

| Test category | Passing tests |
|---|---:|
| Trip planner unit tests | 171 |
| Trip planner API integration tests | 188 |
| PDF unit tests | 86 |
| PDF API integration tests | 106 |
| Total additional tests | 551 |

Automated testing covers:

- Trip creation and date validation
- Minimum and maximum trip durations
- Destination search and validation
- Duplicate destination prevention
- Destination movement and reordering
- Activity and note management
- Trip summary calculations
- Preservation of existing itinerary data
- Invalid and malformed API requests
- Saved itinerary validation
- PDF generation and file integrity
- PDF metadata and content extraction
- Empty, single-day and 90-day itineraries
- Long notes and maximum activity counts
- Unicode characters and HTML escaping
- HTTP download headers and attachment filenames
- PDF and trip summary consistency

Additional verification:

- Trip planner JavaScript syntax check passed.
- Trip map JavaScript syntax check passed.
- All 86 PDF unit tests passed.
- All 106 PDF API integration tests passed.
- Basic desktop itinerary map behaviour was manually checked.
- Frontend PDF download code passed static integration checks.
- Final browser PDF download and post-Unicode visual layout
  require explicit confirmation.
- Comprehensive mobile and cross-browser testing remains pending.

Full regression suite: 1243 passed, 1 skipped.
Total execution time: 15.78 seconds.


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
- The distance and country filters, the outlines and hearts on the map, "Regions like this" and "Surprise me" were checked in Chromium without map tiles. The purple outline over the real terrain and satellite maps has not been looked at.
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
- Distances are in a straight line from the city centre to the middle of a region, not by road or air route. A large region can reach much closer than its middle.
- "Regions like this" can only compare climate where both regions have it. Until the data build has been run, the 282 regions without climate are compared on coast, nature, historic feel and crowds alone, which makes some pairs look odd.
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


- Personal trips are stored locally in the current browser.
  Account-based storage and cross-device synchronisation
  are not implemented.
- Itinerary map connections represent visit order rather
  than actual road, rail or walking routes.
- Trip itineraries do not represent confirmed reservations.
- Itinerary completion measures planning progress,
  not actual travel completion.
- Destination availability depends on the existing
  EuropeTravel region and city datasets.
- Activities and notes are manually entered by users.
- Trip planner PDFs support the tested Unicode characters;
  complete coverage of every writing system is not guaranteed.
- Comprehensive automated browser testing of the trip planner
  interface has not yet been implemented.

## What to do next

`docs/tasks.md` has fourteen tasks written as ready-to-paste issues, in a suggested order. The first is running the data build.
