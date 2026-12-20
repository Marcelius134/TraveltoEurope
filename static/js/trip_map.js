
// Personal Trip Planner - Map Integration

(function () {
    "use strict";

    const ET = window.ET;

    if (!ET || !ET.map || typeof L === "undefined") {
        return;
    }

    const { map, on, h } = ET;

    const DAY_COLORS = [
        "#f5b942",
        "#4dd0e1",
        "#c4a2f5",
        "#81c784",
        "#ff8a80",
        "#64b5f6",
        "#ffab91",
        "#d4e157",
        "#f48fb1",
        "#80cbc4"
    ];

    const mapState = {
        trip: null,
        points: [],
        selectedDay: null,
        isVisible: false,
        isLoading: false,
        requestVersion: 0
    };

    const coordinateCache = new Map();

    const tripLayer = L.layerGroup();

    if (!map.getPane("trip-itinerary")) {
        map.createPane("trip-itinerary");
        map.getPane("trip-itinerary").style.zIndex = 480;
    }

    // ---------- Coordinate resolution ----------

    function validCoordinates(lat, lon) {
        return (
            Number.isFinite(lat) &&
            Number.isFinite(lon) &&
            lat >= -90 &&
            lat <= 90 &&
            lon >= -180 &&
            lon <= 180
        );
    }

    async function resolveCoordinates(destination) {
        const key =
            `${destination.kind}:${destination.id}`;

        if (coordinateCache.has(key)) {
            return coordinateCache.get(key);
        }

        let endpoint;

        if (destination.kind === "city") {
            endpoint =
                "/api/cities/" +
                encodeURIComponent(destination.id);

        } else if (destination.kind === "region") {
            endpoint =
                "/api/regions/" +
                encodeURIComponent(destination.id);

        } else {
            return null;
        }

        const response = await fetch(endpoint);

        if (!response.ok) {
            throw new Error(
                `Could not load ${destination.name}.`
            );
        }

        const data = await response.json();

        let lat;
        let lon;

        if (destination.kind === "city") {
            lat = data.lat;
            lon = data.lon;
        } else {
            if (!Array.isArray(data.centroid)) {
                return null;
            }

            [lat, lon] = data.centroid;
        }

        if (!validCoordinates(lat, lon)) {
            return null;
        }

        const coordinates = [lat, lon];

        coordinateCache.set(key, coordinates);

        return coordinates;
    }

    // ---------- Itinerary preparation ----------

    function getDayColor(dayNumber) {
        return DAY_COLORS[
            (dayNumber - 1) % DAY_COLORS.length
        ];
    }

    function flattenItinerary(trip) {
        const visits = [];

        trip.days.forEach((day) => {
            day.destinations.forEach(
                (destination, index) => {
                    visits.push({
                        ...destination,
                        dayNumber: day.day_number,
                        date: day.date,
                        dayPosition: index + 1,
                        sequence: visits.length + 1,
                        color: getDayColor(day.day_number)
                    });
                }
            );
        });

        return visits;
    }

    async function prepareMapPoints(trip) {
        const visits = flattenItinerary(trip);

        const results = [];

        // Limit simultaneous API requests.
        const batchSize = 8;

        for (
            let index = 0;
            index < visits.length;
            index += batchSize
        ) {
            const batch = visits.slice(
                index,
                index + batchSize
            );

            const resolved = await Promise.all(
                batch.map(async (visit) => {
                    try {
                        const coordinates =
                            await resolveCoordinates(visit);

                        return {
                            ...visit,
                            coordinates
                        };

                    } catch (error) {
                        console.warn(error.message);

                        return {
                            ...visit,
                            coordinates: null
                        };
                    }
                })
            );

            results.push(...resolved);
        }

        return results;
    }

    // ---------- Popup construction ----------

    function buildPopup(point) {
        const popup = h(
            "div",
            { class: "trip-map-popup" }
        );

        popup.append(
            h(
                "span",
                { class: "trip-map-popup__day" },
                `Day ${point.dayNumber} - Stop ${point.sequence}`
            ),

            h("h3", {}, point.name),

            h(
                "p",
                {},
                `${point.country} - ${
                    point.kind === "city"
                        ? "City"
                        : "Region"
                }`
            ),

            h("p", {}, point.date)
        );

        if (point.activities.length) {
            popup.append(
                h("h4", {}, "Activities")
            );

            const list = h("ul", {});

            point.activities.forEach((activity) => {
                list.append(
                    h("li", {}, activity)
                );
            });

            popup.append(list);
        }

        if (point.notes) {
            popup.append(
                h("h4", {}, "Notes"),
                h("p", {}, point.notes)
            );
        }

        return popup;
    }

    // ---------- Marker construction ----------


    function getMarkerOffsets(points) {
        const groups = new Map();
        const offsets = new Map();

        points.forEach((point) => {
            const key = point.coordinates.join(",");

            if (!groups.has(key)) {
                groups.set(key, []);
            }

            groups.get(key).push(point);
        });

        groups.forEach((group) => {
            if (group.length === 1) {
                offsets.set(group[0].sequence, [0, 0]);
                return;
            }

            const radius = Math.max(
                26,
                42 / (2 * Math.sin(Math.PI / group.length))
            );

            group.forEach((point, index) => {
                const angle =
                    2 * Math.PI * index / group.length;

                offsets.set(point.sequence, [
                    Math.round(Math.cos(angle) * radius),
                    Math.round(Math.sin(angle) * radius)
                ]);
            });
        });

        return offsets;
    }

    function createMarker(point, offset = [0, 0]) {
        const pin = document.createElement("div");

        pin.className = "trip-map-pin";

        pin.style.backgroundColor = point.color;

        pin.textContent = String(point.sequence);

        const marker = L.marker(
            point.coordinates,
            {
                pane: "trip-itinerary",
                title: point.name,
                alt: `${point.name}, Day ${point.dayNumber}`,
                keyboard: true,

                icon: L.divIcon({
                    className: "trip-map-marker",
                    html: pin,
                    iconSize: [36, 36],
                    iconAnchor: [
                        18 - offset[0],
                        18 - offset[1]
                    ],
                    popupAnchor: offset,
                    tooltipAnchor: offset
                })
            }
        );

        marker.bindPopup(
            buildPopup(point),
            {
                maxWidth: 300
            }
        );

        const tooltip =
            document.createElement("span");

        tooltip.textContent =
            `Day ${point.dayNumber}: ${point.name}`;

        marker.bindTooltip(
            tooltip,
            {
                direction: "top",
                offset: [0, -20]
            }
        );

        return marker;
    }

    // ---------- Map rendering ----------

    function getVisiblePoints() {
        return mapState.points.filter((point) => {
            if (mapState.selectedDay === null) {
                return true;
            }

            return (
                point.dayNumber === mapState.selectedDay
            );
        });
    }


    function fitTripBounds(points) {
        const coordinates = points
            .filter((point) => point.coordinates)
            .map((point) => point.coordinates);

        if (!coordinates.length) return;

        map.stop();
        map.invalidateSize();

        const panel = document.querySelector(
            ".trip-map-control"
        );

        const mapRect = map.getContainer()
            .getBoundingClientRect();

        const panelRect = panel
            ? panel.getBoundingClientRect()
            : null;

        let left = 65;
        let top = 65;

        if (panelRect) {
            if (ET.isNarrow()) {
                top = Math.max(
                    65,
                    panelRect.bottom - mapRect.top + 30
                );
            } else {
                left = Math.max(
                    65,
                    panelRect.right - mapRect.left + 40
                );
            }
        }

        left = Math.min(left, mapRect.width * 0.55);
        top = Math.min(top, mapRect.height * 0.55);

        map.fitBounds(
            L.latLngBounds(coordinates),
            {
                paddingTopLeft: [left, top],
                paddingBottomRight: [65, 65],
                maxZoom: coordinates.length === 1 ? 8 : 7,
                animate: false
            }
        );
    }

    function renderTripMap(shouldFit = true) {
        tripLayer.clearLayers();

        const visits = getVisiblePoints();

        const points = visits.filter(
            (point) => point.coordinates
        );

        // Draw connections only between consecutive
        // visits with known coordinates.

        for (
            let index = 1;
            index < visits.length;
            index++
        ) {
            const previous = visits[index - 1];
            const current = visits[index];

            if (
                !previous.coordinates ||
                !current.coordinates
            ) {
                continue;
            }

            L.polyline(
                [
                    previous.coordinates,
                    current.coordinates
                ],
                {
                    pane: "trip-itinerary",
                    color: current.color,
                    weight: 3,
                    opacity: 0.85,
                    dashArray: "7 8",
                    interactive: false
                }
            ).addTo(tripLayer);
        }

        const offsets = getMarkerOffsets(points);

        points.forEach((point) => {
            const offset = offsets.get(point.sequence)
                || [0, 0];

            createMarker(
                point,
                offset
            ).addTo(tripLayer);
        });

        if (!map.hasLayer(tripLayer)) {
            tripLayer.addTo(map);
        }

        if (shouldFit) {
            fitTripBounds(points);
        }
    }

    // ---------- Map lifecycle ----------

    async function showTrip(trip) {
        if (!trip || !Array.isArray(trip.days)) {
            throw new Error("Invalid trip.");
        }

        const version = ++mapState.requestVersion;

        mapState.isLoading = true;

        try {
            const points =
                await prepareMapPoints(trip);

            if (
                version !== mapState.requestVersion
            ) {
                return null;
            }

            if (
                !points.some(
                    (point) => point.coordinates
                )
            ) {
                throw new Error(
                    "No destinations with valid coordinates."
                );
            }

            mapState.trip = trip;
            mapState.points = points;
            mapState.selectedDay = null;
            mapState.isVisible = true;

           renderTripMap();

const result = {
    total: points.length,

    mapped: points.filter(
        (point) => point.coordinates
    ).length,

    missing: points.filter(
        (point) => !point.coordinates
    ).length
};

buildControlPanel(trip, result);

fitTripBounds(getVisiblePoints());

return result;
        } finally {
            if (
                version === mapState.requestVersion
            ) {
                mapState.isLoading = false;
            }
        }
    }

    function filterDay(dayNumber) {
        if (!mapState.isVisible) return;

        if (
            dayNumber !== null &&
            (
                !Number.isInteger(dayNumber) ||
                dayNumber < 1 ||
                dayNumber > mapState.trip.duration
            )
        ) {
            return;
        }

        mapState.selectedDay = dayNumber;

        renderTripMap();
    }

    function clearTripMap() {
    removeControlPanel();

    mapState.requestVersion++;
        tripLayer.clearLayers();

        if (map.hasLayer(tripLayer)) {
            map.removeLayer(tripLayer);
        }

        mapState.trip = null;
        mapState.points = [];
        mapState.selectedDay = null;
        mapState.isVisible = false;
        mapState.isLoading = false;
    }

// ---------- Map control panel ----------

let controlPanel = null;

function removeControlPanel() {
    if (controlPanel) {
        controlPanel.remove();
        controlPanel = null;
    }
}

function buildControlPanel(trip, result) {
    removeControlPanel();

    const title = h(
        "h2",
        { class: "trip-map-control__title" },
        trip.name
    );

    const summary = h(
        "p",
        { class: "trip-map-control__summary" },
        `${trip.duration} days - ${result.mapped} mapped stops`
    );

    const daySelect = h(
        "select",
        {
            class: "trip-map-day-select",
            "aria-label": "Filter itinerary by day"
        }
    );

    daySelect.append(
        h("option", { value: "" }, "All days")
    );

    trip.days.forEach((day) => {
        const count = day.destinations.length;

        const option = h(
            "option",
            { value: String(day.day_number) },
            `Day ${day.day_number} - ${count} ${count === 1 ? "stop" : "stops"}`
        );

        option.disabled = !mapState.points.some(
            (point) =>
                point.dayNumber === day.day_number &&
                point.coordinates
        );

        daySelect.append(option);
    });

    const legend = h(
        "div",
        { class: "trip-map-legend" }
    );

    function renderLegend() {
        legend.replaceChildren();

        const days = [
            ...new Set(
                getVisiblePoints()
                    .filter((point) => point.coordinates)
                    .map((point) => point.dayNumber)
            )
        ];

        days.forEach((dayNumber) => {
            const dot = h(
                "span",
                { class: "trip-map-legend__dot" }
            );

            dot.style.backgroundColor =
                getDayColor(dayNumber);

            legend.append(
                h(
                    "span",
                    { class: "trip-map-legend__item" },
                    dot,
                    `Day ${dayNumber}`
                )
            );
        });
    }

    daySelect.addEventListener("change", () => {
        filterDay(
            daySelect.value
                ? Number(daySelect.value)
                : null
        );

        renderLegend();
    });

    const backButton = h(
        "button",
        {
            type: "button",
            class: "trip-button trip-button--primary"
        },
        "Back to planner"
    );

    backButton.addEventListener("click", () => {
        clearTripMap();
        ET.tripPlanner.open();
    });

    const clearButton = h(
        "button",
        {
            type: "button",
            class: "trip-button"
        },
        "Clear map"
    );

    clearButton.addEventListener(
        "click",
        clearTripMap
    );

    controlPanel = h(
        "section",
        {
            class: "trip-map-control",
            "aria-label": "Trip map controls"
        },

        h(
            "span",
            { class: "trip-map-control__eyebrow" },
            "PERSONAL TRIP PLANNER"
        ),

        title,
        summary,
        daySelect,
        legend,

        h(
            "p",
            { class: "trip-map-control__notice" },
            "Dashed lines indicate visit order, not road routes."
        ),

        h(
            "div",
            { class: "trip-map-control__actions" },
            backButton,
            clearButton
        )
    );

    if (result.missing > 0) {
        controlPanel.append(
            h(
                "p",
                { class: "trip-map-control__notice" },
                `${result.missing} stops could not be mapped.`
            )
        );
    }

    L.DomEvent.disableClickPropagation(controlPanel);
    L.DomEvent.disableScrollPropagation(controlPanel);

    document.body.append(controlPanel);

    renderLegend();
}

    on("trip:opened", clearTripMap);

    // ---------- Public interface ----------

    ET.tripMap = {
        show: showTrip,
        clear: clearTripMap,
        filterDay,
        getDayColor,

        getState: () =>
            JSON.parse(JSON.stringify(mapState))
    };

    console.info("Trip Map initialized.");

})();
