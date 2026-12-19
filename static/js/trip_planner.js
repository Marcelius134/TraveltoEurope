
/* ==========================================
   PERSONAL TRIP PLANNER
   ========================================== */

(function () {
    "use strict";

    const ET = window.ET;

    if (!ET) return;

    const { on, emit, showStatus } = ET;

    // ---------- Configuration ----------

    const MAX_TRIP_DAYS = 90;
    const MAX_SAVED_TRIPS = 30;
    const DAY_MS = 86400000;

    // ---------- State ----------

    
    const plannerState = {
        isOpen: false,
        trips: [],
        activeTripId: null,
        summary: null,
        formMode: "create",
        editingTripId: null,
        isBusy: false,
        isReady: false,

        destinationMode: "search",
        destinationDay: null,
        destinationQuery: "",
        destinationResults: [],
        destinationLoading: false,
        destinationError: ""
    };


    // ---------- DOM references ----------

    const $ = (id) => document.getElementById(id);

    const elements = {
        panel: $("trip-planner"),
        title: $("trip-planner-title"),
        open: $("trip-planner-open"),
        close: $("trip-planner-close"),
        launcherCount: $("trip-launcher-count"),

        newTrip: $("trip-new"),
        collectionCount: $("trip-collection-count"),
        tripList: $("trip-list"),

        empty: $("trip-empty"),
        emptyCreate: $("trip-empty-create"),

        formPanel: $("trip-form-panel"),
        formTitle: $("trip-form-title"),
        form: $("trip-form"),
        name: $("trip-name"),
        startDate: $("trip-start-date"),
        endDate: $("trip-end-date"),
        notes: $("trip-notes"),
        durationPreview: $("trip-duration-preview"),
        formError: $("trip-form-error"),
        formCancel: $("trip-form-cancel"),
        formSubmit: $("trip-form-submit"),

        workspace: $("trip-workspace"),
        overview: $("trip-overview"),
        summary: $("trip-summary"),
        progress: $("trip-progress"),
        dayList: $("trip-day-list"),
        itineraryCount: $("trip-itinerary-count"),

        showMap: $("trip-show-map"),
        exportPdf: $("trip-export-pdf"),
        status: $("trip-status")
    };

    // ---------- DOM validation ----------

    const missingElements = Object.entries(elements)
        .filter(([, element]) => !element)
        .map(([name]) => name);

    if (missingElements.length) {
        console.error(
            "Trip Planner: Missing elements:",
            missingElements
        );

        return;
    }

    // ---------- State helpers ----------

    function getActiveTrip() {
        return plannerState.trips.find(
            (trip) => trip.id === plannerState.activeTripId
        ) || null;
    }

    function getPlannerState() {
        return JSON.parse(JSON.stringify(plannerState));
    }

    function updateCollectionCount() {
        const count = plannerState.trips.length;

        const label = count === 1
            ? "1 trip"
            : `${count} trips`;

        elements.collectionCount.textContent = label;

        elements.launcherCount.textContent = count
            ? label
            : "No trips yet";
    }

    // ---------- Status management ----------

    function setStatus(message, type = "info") {
        elements.status.textContent = message;

        elements.status.classList.remove(
            "is-error",
            "is-success"
        );

        if (type === "error") {
            elements.status.classList.add("is-error");
        }

        if (type === "success") {
            elements.status.classList.add("is-success");
        }

        elements.status.hidden = !message;
    }

    function clearStatus() {
        setStatus("");
    }

    function setFormError(message) {
        elements.formError.textContent = message;
        elements.formError.hidden = !message;
    }

    // ---------- Date helpers ----------

    function localDateString(date = new Date()) {
        const year = date.getFullYear();

        const month = String(
            date.getMonth() + 1
        ).padStart(2, "0");

        const day = String(
            date.getDate()
        ).padStart(2, "0");

        return `${year}-${month}-${day}`;
    }

    function parseDate(value) {
        if (
            typeof value !== "string" ||
            !/^\d{4}-\d{2}-\d{2}$/.test(value)
        ) {
            return null;
        }

        const date = new Date(
            `${value}T00:00:00Z`
        );

        if (Number.isNaN(date.getTime())) {
            return null;
        }

        if (
            date.toISOString().slice(0, 10) !== value
        ) {
            return null;
        }

        return date;
    }

    function calculateDuration(startDate, endDate) {
        const start = parseDate(startDate);
        const end = parseDate(endDate);

        if (!start || !end) {
            return null;
        }

        return Math.round(
            (end.getTime() - start.getTime()) / DAY_MS
        ) + 1;
    }

    function formatDate(value, options = {}) {
        const date = parseDate(value);

        if (!date) return value;

        return new Intl.DateTimeFormat("en-GB", {
            day: "numeric",
            month: "long",
            year: "numeric",
            ...options,
            timeZone: "UTC"
        }).format(date);
    }

    // ---------- Form duration preview ----------

    function updateDurationPreview() {
        const start = elements.startDate.value;
        const end = elements.endDate.value;

        elements.endDate.min = start || "";

        if (!start || !end) {
            elements.durationPreview.textContent =
                "Choose your travel dates.";

            return null;
        }

        const duration = calculateDuration(start, end);

        if (duration === null || duration < 1) {
            elements.durationPreview.textContent =
                "End date must be on or after the start date.";

            return null;
        }

        if (duration > MAX_TRIP_DAYS) {
            elements.durationPreview.textContent =
                `Maximum trip duration is ${MAX_TRIP_DAYS} days.`;

            return null;
        }

        elements.durationPreview.textContent =
            duration === 1
                ? "Your trip lasts 1 day."
                : `Your trip lasts ${duration} days.`;

        return duration;
    }

    // ---------- API helper ----------

    async function plannerRequest(endpoint, payload) {
        const response = await fetch(endpoint, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        });

        let data;

        try {
            data = await response.json();
        } catch (error) {
            throw new Error(
                "The server returned an invalid response."
            );
        }

        if (!response.ok) {
            throw new Error(
                data.error || "The request failed."
            );
        }

        return data;
    }

    // ---------- Busy state ----------

    function setBusy(value) {
        plannerState.isBusy = Boolean(value);

        elements.formSubmit.disabled = value;
        elements.formCancel.disabled = value;
        elements.newTrip.disabled = value;
        elements.emptyCreate.disabled = value;

        elements.form.setAttribute(
            "aria-busy",
            String(Boolean(value))
        );
    }

    // ---------- Trip management ----------


    // ---------- LocalStorage persistence ----------

    const TRIP_STORAGE_KEY = "et-trip-planner-v1";
    const TRIP_STORAGE_VERSION = 1;

    let storageWritable = true;
    let storageWarning = "";

    function showStorageWarning(message) {
        storageWarning = message;

        console.warn(message);

        if (plannerState.isOpen) {
            setStatus(message, "error");
        }
    }

    function persistTrips() {
        if (!storageWritable) {
            showStorageWarning(
                "Existing saved data could not be restored. " +
                "New changes are temporary."
            );

            return false;
        }

        try {
            const payload = {
                version: TRIP_STORAGE_VERSION,
                trips: plannerState.trips,
                activeTripId: plannerState.activeTripId,
                updatedAt: new Date().toISOString()
            };

            localStorage.setItem(
                TRIP_STORAGE_KEY,
                JSON.stringify(payload)
            );

            storageWarning = "";

            return true;

        } catch (error) {
            showStorageWarning(
                "Trips could not be saved locally. " +
                "Changes may be lost after refreshing."
            );

            console.error(error);

            return false;
        }
    }

    async function restoreTrips() {
        setBusy(true);
        elements.open.disabled = true;

        try {
            const raw = localStorage.getItem(
                TRIP_STORAGE_KEY
            );

            if (!raw) return;

            const saved = JSON.parse(raw);

            if (
                !saved ||
                saved.version !== TRIP_STORAGE_VERSION ||
                !Array.isArray(saved.trips) ||
                saved.trips.length > MAX_SAVED_TRIPS
            ) {
                throw new Error(
                    "Invalid saved trip data."
                );
            }

            const data = await plannerRequest(
                "/api/trips/validate-saved",
                { trips: saved.trips }
            );

            if (!Array.isArray(data.trips)) {
                throw new Error(
                    "Invalid validation response."
                );
            }

            const activeTrip =
                data.trips.find(
                    (trip) => trip.id === saved.activeTripId
                ) ||
                data.trips[0] ||
                null;

            let summary = null;

            if (activeTrip) {
                const result = await plannerRequest(
                    "/api/trips/summary",
                    { trip: activeTrip }
                );

                summary = result.summary;
            }

            plannerState.trips = data.trips;

            plannerState.activeTripId = activeTrip
                ? activeTrip.id
                : null;

            plannerState.summary = summary;

            console.info(
                "Restored trips:",
                plannerState.trips.length
            );

        } catch (error) {
            storageWritable = false;

            showStorageWarning(
                "Saved trips could not be restored. " +
                "Original data has been preserved. " +
                "Refresh to try again."
            );

            console.error(
                "Trip restoration failed:",
                error
            );

        } finally {
            setBusy(false);
            elements.open.disabled = false;

            renderPlanner();
        }
    }

    function storeTrip(trip, summary) {
        const index = plannerState.trips.findIndex(
            (item) => item.id === trip.id
        );

        if (index === -1) {
            plannerState.trips.push(trip);
        } else {
            plannerState.trips[index] = trip;
        }

        plannerState.activeTripId = trip.id;
        plannerState.summary = summary;

        persistTrips();

        emit("trip:changed", {
            tripId: trip.id
        });
    }

    async function selectTrip(tripId) {
        if (plannerState.isBusy) return;

        const trip = plannerState.trips.find(
            (item) => item.id === tripId
        );

        if (!trip) return;
        resetDestinationSearch();

        setBusy(true);

        try {
            const data = await plannerRequest(
                "/api/trips/summary",
                { trip }
            );

            plannerState.activeTripId = trip.id;
            plannerState.summary = data.summary;

            elements.formPanel.hidden = true;

            clearStatus();

            persistTrips();

        } catch (error) {
            setStatus(error.message, "error");

        } finally {
            setBusy(false);
            renderPlanner();
        }
    }

    function openEditForm(tripId) {
        if (plannerState.isBusy) return;

        const trip = plannerState.trips.find(
            (item) => item.id === tripId
        );

        if (!trip) return;
        resetDestinationSearch();


        plannerState.formMode = "edit";
        plannerState.editingTripId = trip.id;

        elements.formTitle.textContent = "Edit trip";
        elements.formSubmit.textContent = "Save changes";

        elements.name.value = trip.name;
        elements.startDate.value = trip.start_date;
        elements.endDate.value = trip.end_date;
        elements.notes.value = trip.notes || "";

        elements.formPanel.hidden = false;

        clearStatus();
        setFormError("");
        updateDurationPreview();
        renderPlanner();

        elements.name.focus();
    }

    async function deleteTrip(tripId) {
        if (plannerState.isBusy) return;

        const trip = plannerState.trips.find(
            (item) => item.id === tripId
        );

        if (!trip) return;

        const confirmed = window.confirm(
            `Delete "${trip.name}"? This cannot be undone.`
        );

        if (!confirmed) return;

        plannerState.trips = plannerState.trips.filter(
            (item) => item.id !== tripId
        );

        if (plannerState.editingTripId === tripId) {
            closeForm();
        }

        if (plannerState.activeTripId === tripId) {
            plannerState.activeTripId = null;
            plannerState.summary = null;

            if (plannerState.trips.length) {
                await selectTrip(
                    plannerState.trips[0].id
                );
            }
        }

        persistTrips();

        emit("trip:changed", {
            tripId,
            deleted: true
        });

        renderPlanner();

        setStatus(
            "Trip deleted successfully.",
            "success"
        );
    }

    // ---------- Trip collection rendering ----------

    function renderTripCollection() {
        elements.tripList.replaceChildren();

        plannerState.trips.forEach((trip) => {
            const active =
                trip.id === plannerState.activeTripId;

            const card = ET.h(
                "article",
                {
                    class: "trip-card" +
                        (active ? " is-active" : "")
                },

                ET.h(
                    "h4",
                    { class: "trip-card__name" },
                    trip.name
                ),

                ET.h(
                    "p",
                    { class: "trip-card__dates" },
                    `${formatDate(trip.start_date)} - ` +
                    formatDate(trip.end_date)
                ),

                ET.h(
                    "p",
                    { class: "trip-card__meta" },
                    `${trip.duration} travel days`
                )
            );

            const actions = ET.h(
                "div",
                { class: "trip-card__actions" }
            );

            const openButton = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-button trip-button--primary"
                },
                active ? "Active trip" : "Open trip"
            );

            openButton.disabled =
                active || plannerState.isBusy;

            openButton.addEventListener(
                "click",
                () => selectTrip(trip.id)
            );

            const editButton = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-button"
                },
                "Edit"
            );

            editButton.disabled = plannerState.isBusy;

            editButton.addEventListener(
                "click",
                () => openEditForm(trip.id)
            );

            const deleteButton = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-button"
                },
                "Delete"
            );

            deleteButton.disabled = plannerState.isBusy;

            deleteButton.addEventListener(
                "click",
                () => deleteTrip(trip.id)
            );

            actions.append(
                openButton,
                editButton,
                deleteButton
            );

            card.append(actions);
            elements.tripList.append(card);
        });
    }

    // ---------- Active trip overview ----------

    function renderTripOverview() {
        const trip = getActiveTrip();

        elements.overview.replaceChildren();
        elements.summary.replaceChildren();
        elements.progress.replaceChildren();

        if (!trip) return;

        elements.overview.append(
            ET.h(
                "p",
                { class: "trip-planner__eyebrow" },
                "YOUR ACTIVE TRIP"
            ),

            ET.h(
                "h3",
                { class: "trip-overview__name" },
                trip.name
            ),

            ET.h(
                "p",
                { class: "trip-overview__dates" },
                `${formatDate(trip.start_date)} - ` +
                formatDate(trip.end_date)
            )
        );

        if (trip.notes) {
            elements.overview.append(
                ET.h(
                    "p",
                    { class: "trip-overview__notes" },
                    trip.notes
                )
            );
        }

        const summary = plannerState.summary;

        if (!summary) return;

        const statistics = [
            ["Travel days", summary.total_days],
            ["Countries", summary.country_count],
            ["Destinations", summary.total_destinations],
            ["Activities", summary.total_activities],
            ["Planned days", summary.planned_days],
            ["Empty days", summary.empty_days]
        ];

        statistics.forEach(([label, value]) => {
            elements.summary.append(
                ET.h(
                    "div",
                    { class: "trip-stat" },

                    ET.h(
                        "span",
                        { class: "trip-stat__value" },
                        String(value)
                    ),

                    ET.h(
                        "span",
                        { class: "trip-stat__label" },
                        label
                    )
                )
            );
        });

        const percentage =
            summary.completion_percentage;

        const fill = ET.h(
            "div",
            { class: "trip-progress__fill" }
        );

        fill.style.width = `${percentage}%`;

        elements.progress.append(
            ET.h(
                "div",
                { class: "trip-progress__header" },

                ET.h(
                    "span",
                    {},
                    "Planning progress"
                ),

                ET.h(
                    "span",
                    { class: "trip-progress__value" },
                    `${percentage}%`
                )
            ),

            ET.h(
                "div",
                {
                    class: "trip-progress__track",
                    role: "progressbar",
                    "aria-label": "Planning progress",
                    "aria-valuemin": "0",
                    "aria-valuemax": "100",
                    "aria-valuenow": String(percentage)
                },
                fill
            ),

            ET.h(
                "p",
                { class: "trip-progress__hint" },
                `${summary.planned_days} of ` +
                `${summary.total_days} days planned`
            )
        );

        elements.itineraryCount.textContent =
            `${trip.duration} days`;
    }


    // ---------- Destination search management ----------

    let destinationSearchTimer = null;
    let destinationSearchVersion = 0;
    let destinationSearchTripId = null;

    function resetDestinationSearch() {
        clearTimeout(destinationSearchTimer);
        destinationSearchVersion++;

        destinationSearchTripId = null;

        plannerState.destinationMode = "search";
        plannerState.destinationDay = null;
        plannerState.destinationQuery = "";
        plannerState.destinationResults = [];
        plannerState.destinationLoading = false;
        plannerState.destinationError = "";
    }

    function openDestinationSearch(dayNumber) {
        if (plannerState.isBusy) return;

        const trip = getActiveTrip();

        if (!trip) return;

        resetDestinationSearch();

        destinationSearchTripId = trip.id;
        plannerState.destinationDay = dayNumber;

        renderDailyItinerary();

        const input = document.getElementById(
            "trip-destination-search"
        );

        if (input) input.focus();
    }

    function closeDestinationSearch() {
        if (plannerState.isBusy) return;

        resetDestinationSearch();
        renderDailyItinerary();
    }

    function scheduleDestinationSearch(query) {
        clearTimeout(destinationSearchTimer);

        const version = ++destinationSearchVersion;

        plannerState.destinationQuery = query;
        plannerState.destinationResults = [];
        plannerState.destinationError = "";

        const value = query.trim();

        plannerState.destinationLoading =
            value.length >= 2;

        renderDestinationResults();

        if (value.length < 2) return;

        destinationSearchTimer = setTimeout(() => {
            searchDestinations(value, version);
        }, 250);
    }

    async function searchDestinations(query, version) {
        try {
            const response = await fetch(
                `/api/search?q=${encodeURIComponent(query)}`
            );

            if (!response.ok) {
                throw new Error(
                    "Destination search failed."
                );
            }

            const data = await response.json();

            if (version !== destinationSearchVersion) {
                return;
            }

            plannerState.destinationResults =
                Array.isArray(data.results)
                    ? data.results
                    : [];

        } catch (error) {
            if (version !== destinationSearchVersion) {
                return;
            }

            plannerState.destinationError =
                error.message;

        } finally {
            if (version === destinationSearchVersion) {
                plannerState.destinationLoading = false;

                renderDestinationResults();
            }
        }
    }

    // ---------- Add destination through Flask ----------

    async function addTripDestination(dayNumber, result) {
        if (plannerState.isBusy) return;

        const trip = getActiveTrip();

        if (!trip) return;

        if (trip.id !== destinationSearchTripId) return;

        setBusy(true);
        renderPlanner();

        try {
            const data = await plannerRequest(
                "/api/trips/destination",
                {
                    trip,
                    action: "add",
                    day_number: dayNumber,
                    kind: result.type,
                    destination_id: result.id
                }
            );

            storeTrip(data.trip, data.summary);

            resetDestinationSearch();

            setStatus(
                `${result.name} added to Day ${dayNumber}.`,
                "success"
            );

        } catch (error) {
            plannerState.destinationError =
                error.message;

        } finally {
            setBusy(false);
            renderPlanner();
        }
    }

    // ---------- Search results rendering ----------


    // ---------- Saved destination integration ----------

    function setDestinationMode(mode) {
        if (plannerState.isBusy) return;

        if (!["search", "saved"].includes(mode)) return;

        clearTimeout(destinationSearchTimer);
        destinationSearchVersion++;

        plannerState.destinationMode = mode;
        plannerState.destinationQuery = "";
        plannerState.destinationResults = [];
        plannerState.destinationLoading = false;
        plannerState.destinationError = "";

        renderDailyItinerary();
    }

    function renderSavedDestinations(container, day) {
        const saved = typeof ET.savedPlaces === "function"
            ? ET.savedPlaces()
            : [];

        if (plannerState.destinationError) {
            container.append(
                ET.h(
                    "p",
                    { class: "trip-search-message is-error" },
                    plannerState.destinationError
                )
            );
        }

        if (!saved.length) {
            container.append(
                ET.h(
                    "p",
                    { class: "trip-search-message" },
                    "No saved destinations yet. Save cities or regions from the map first."
                )
            );

            return;
        }

        saved.forEach((place) => {
            const alreadyAdded = day.destinations.some(
                (destination) =>
                    destination.kind === place.kind &&
                    destination.id === place.id
            );

            const limitReached =
                day.destinations.length >= 10;

            const typeLabel = place.kind === "city"
                ? "City"
                : "Region";

            const details = ET.h(
                "div",
                { class: "trip-search-result__details" },

                ET.h(
                    "span",
                    { class: "trip-search-result__name" },
                    place.name
                ),

                ET.h(
                    "span",
                    { class: "trip-search-result__meta" },
                    [place.where, typeLabel]
                        .filter(Boolean)
                        .join(" - ")
                )
            );

            const addButton = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-button trip-button--primary"
                },
                alreadyAdded
                    ? "Added"
                    : limitReached
                        ? "Day full"
                        : "+ Add"
            );

            addButton.disabled =
                plannerState.isBusy ||
                alreadyAdded ||
                limitReached;

            addButton.addEventListener("click", () => {
                addTripDestination(
                    day.day_number,
                    {
                        id: place.id,
                        name: place.name,
                        type: place.kind
                    }
                );
            });

            container.append(
                ET.h(
                    "div",
                    { class: "trip-search-result trip-saved-result" },
                    details,
                    addButton
                )
            );
        });
    }

    function buildDestinationTabs() {
        const tabs = ET.h(
            "div",
            {
                class: "trip-destination-tabs",
                role: "group",
                "aria-label": "Destination source"
            }
        );

        [
            ["search", "Search"],
            ["saved", "Saved places"]
        ].forEach(([mode, label]) => {
            const active =
                plannerState.destinationMode === mode;

            const button = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-destination-tab" +
                        (active ? " is-active" : ""),
                    "aria-pressed": String(active)
                },
                label
            );

            button.disabled = plannerState.isBusy;

            button.addEventListener("click", () => {
                setDestinationMode(mode);
            });

            tabs.append(button);
        });

        return tabs;
    }

    function renderDestinationResults() {
        const container = document.getElementById(
            "trip-destination-results"
        );

        if (!container) return;

        container.replaceChildren();

        const trip = getActiveTrip();

        if (!trip) return;

        const day = trip.days.find(
            (item) =>
                item.day_number ===
                plannerState.destinationDay
        );

        if (!day) return;

        if (plannerState.destinationMode === "saved") {
            renderSavedDestinations(container, day);
            return;
        }

        function message(text, isError = false) {
            container.append(
                ET.h(
                    "p",
                    {
                        class: isError
                            ? "trip-search-message is-error"
                            : "trip-search-message"
                    },
                    text
                )
            );
        }

        if (plannerState.destinationError) {
            message(
                plannerState.destinationError,
                true
            );
        }

        if (plannerState.destinationLoading) {
            message("Searching destinations...");
            return;
        }

        if (
            plannerState.destinationQuery.trim().length < 2
        ) {
            message(
                "Enter at least 2 characters to search."
            );
            return;
        }

        if (!plannerState.destinationResults.length) {
            if (!plannerState.destinationError) {
                message("No destinations found.");
            }

            return;
        }

        plannerState.destinationResults.forEach((result) => {
            const alreadyAdded = day.destinations.some(
                (destination) =>
                    destination.kind === result.type &&
                    destination.id === result.id
            );

            const limitReached =
                day.destinations.length >= 10;

            const addButton = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-button trip-button--primary"
                },
                alreadyAdded
                    ? "Added"
                    : limitReached
                        ? "Day full"
                        : "+ Add"
            );

            addButton.disabled =
                alreadyAdded ||
                limitReached ||
                plannerState.isBusy;

            addButton.addEventListener(
                "click",
                () => addTripDestination(
                    day.day_number,
                    result
                )
            );

            const details = ET.h(
                "div",
                { class: "trip-search-result__details" },

                ET.h(
                    "span",
                    { class: "trip-search-result__name" },
                    result.name
                ),

                ET.h(
                    "span",
                    { class: "trip-search-result__meta" },
                    `${result.country} · ` +
                    (
                        result.type === "city"
                            ? "City"
                            : "Region"
                    )
                )
            );

            container.append(
                ET.h(
                    "div",
                    { class: "trip-search-result" },
                    details,
                    addButton
                )
            );
        });
    }

    // ---------- Destination search panel ----------

    function buildDestinationSearchPanel(dayNumber) {
        const input = ET.h(
            "input",
            {
                type: "search",
                id: "trip-destination-search",
                placeholder: "Search cities or regions...",
                maxlength: "100",
                autocomplete: "off",
                "aria-label": "Search cities or regions"
            }
        );

        input.hidden =
            plannerState.destinationMode !== "search";

        input.value = plannerState.destinationQuery;
        input.disabled = plannerState.isBusy;

        input.addEventListener("input", () => {
            scheduleDestinationSearch(input.value);
        });

        const closeButton = ET.h(
            "button",
            {
                type: "button",
                class: "trip-button"
            },
            "Cancel"
        );

        closeButton.disabled = plannerState.isBusy;

        closeButton.addEventListener(
            "click",
            closeDestinationSearch
        );

        return ET.h(
            "section",
            { class: "trip-destination-picker" },

            ET.h(
                "div",
                { class: "trip-destination-picker__header" },

                ET.h(
                    "h4",
                    {},
                    `Add destination to Day ${dayNumber}`
                ),

                closeButton
            ),

            buildDestinationTabs(),

            input,

            ET.h(
                "div",
                {
                    id: "trip-destination-results",
                    class: "trip-search-results",
                    "aria-live": "polite"
                }
            )
        );
    }


    // ---------- Destination management ----------

    async function mutateDestination(payload, successMessage) {
        if (plannerState.isBusy) return;

        const trip = getActiveTrip();

        if (!trip) return;

        resetDestinationSearch();

        setBusy(true);
        clearStatus();
        renderPlanner();

        try {
            const data = await plannerRequest(
                "/api/trips/destination",
                {
                    trip,
                    ...payload
                }
            );

            storeTrip(data.trip, data.summary);

            setStatus(successMessage, "success");

        } catch (error) {
            setStatus(error.message, "error");

        } finally {
            setBusy(false);
            renderPlanner();
        }
    }

    // ---------- Remove destination ----------

    function removeTripDestination(dayNumber, destination) {
        if (plannerState.isBusy) return;

        const confirmed = window.confirm(
            `Remove "${destination.name}" from Day ${dayNumber}? ` +
            "Its activities and notes will also be removed."
        );

        if (!confirmed) return;

        return mutateDestination(
            {
                action: "remove",
                day_number: dayNumber,
                kind: destination.kind,
                destination_id: destination.id
            },
            `${destination.name} removed from Day ${dayNumber}.`
        );
    }

    // ---------- Move destination ----------

    function moveTripDestination(
        fromDay,
        toDay,
        destination
    ) {
        if (plannerState.isBusy) return;

        if (fromDay === toDay) return;

        return mutateDestination(
            {
                action: "move",
                from_day: fromDay,
                to_day: toDay,
                kind: destination.kind,
                destination_id: destination.id
            },
            `${destination.name} moved to Day ${toDay}.`
        );
    }

    // ---------- Reorder destinations ----------

    function reorderTripDestination(
        dayNumber,
        oldPosition,
        newPosition
    ) {
        if (plannerState.isBusy) return;

        return mutateDestination(
            {
                action: "reorder",
                day_number: dayNumber,
                old_position: oldPosition,
                new_position: newPosition
            },
            "Destination order updated."
        );
    }

    // ---------- Destination move panel ----------

    function buildMovePanel(day, destination) {
        const trip = getActiveTrip();

        const select = ET.h(
            "select",
            {
                "aria-label": "Move destination to another day"
            }
        );

        select.append(
            ET.h(
                "option",
                { value: "" },
                "Choose another day..."
            )
        );

        let availableDays = 0;

        trip.days.forEach((targetDay) => {
            if (
                targetDay.day_number === day.day_number
            ) {
                return;
            }

            const duplicate = targetDay.destinations.some(
                (item) =>
                    item.kind === destination.kind &&
                    item.id === destination.id
            );

            const full =
                targetDay.destinations.length >= 10;

            let label =
                `Day ${targetDay.day_number} - ` +
                formatDate(targetDay.date);

            if (duplicate) {
                label += " (Already added)";
            } else if (full) {
                label += " (Day full)";
            }

            const option = ET.h(
                "option",
                {
                    value: String(targetDay.day_number)
                },
                label
            );

            option.disabled = duplicate || full;

            if (!option.disabled) {
                availableDays++;
            }

            select.append(option);
        });

        select.disabled =
            plannerState.isBusy ||
            availableDays === 0;

        const moveButton = ET.h(
            "button",
            {
                type: "button",
                class: "trip-button trip-button--primary"
            },
            "Confirm move"
        );

        moveButton.disabled = true;

        select.addEventListener("change", () => {
            moveButton.disabled =
                !select.value ||
                plannerState.isBusy;
        });

        moveButton.addEventListener("click", () => {
            const target = Number(select.value);

            if (!Number.isInteger(target) || target < 1) {
                return;
            }

            moveTripDestination(
                day.day_number,
                target,
                destination
            );
        });

        const panel = ET.h(
            "div",
            { class: "trip-move-panel" },
            select,
            moveButton
        );

        if (availableDays === 0) {
            panel.append(
                ET.h(
                    "p",
                    { class: "trip-search-message" },
                    "No other available days."
                )
            );
        }

        panel.hidden = true;

        return panel;
    }

    // ---------- Activity and notes management ----------

    async function mutateTripContent(
        endpoint,
        payload,
        successMessage
    ) {
        if (plannerState.isBusy) return;

        const trip = getActiveTrip();

        if (!trip) return;

        resetDestinationSearch();
        setBusy(true);
        clearStatus();
        renderPlanner();

        try {
            const data = await plannerRequest(
                endpoint,
                {
                    trip,
                    ...payload
                }
            );

            storeTrip(data.trip, data.summary);

            setStatus(successMessage, "success");

        } catch (error) {
            setStatus(error.message, "error");

        } finally {
            setBusy(false);
            renderPlanner();
        }
    }

    // ---------- Add activity ----------

    function addTripActivity(
        dayNumber,
        destination,
        activity
    ) {
        const value = activity.trim();

        if (!value || value.length > 200) {
            setStatus(
                "Enter an activity between 1 and 200 characters.",
                "error"
            );
            return;
        }

        return mutateTripContent(
            "/api/trips/activity",
            {
                action: "add",
                day_number: dayNumber,
                kind: destination.kind,
                destination_id: destination.id,
                activity: value
            },
            "Activity added successfully."
        );
    }

    // ---------- Remove activity ----------

    function removeTripActivity(
        dayNumber,
        destination,
        activityIndex
    ) {
        if (plannerState.isBusy) return;

        const confirmed = window.confirm(
            "Remove this activity?"
        );

        if (!confirmed) return;

        return mutateTripContent(
            "/api/trips/activity",
            {
                action: "remove",
                day_number: dayNumber,
                kind: destination.kind,
                destination_id: destination.id,
                activity_index: activityIndex
            },
            "Activity removed successfully."
        );
    }

    // ---------- Update notes ----------

    function saveTripNotes(scope, notes, extra = {}) {
        if (notes.length > 2000) {
            setStatus(
                "Notes cannot exceed 2000 characters.",
                "error"
            );
            return;
        }

        return mutateTripContent(
            "/api/trips/notes",
            {
                scope,
                notes,
                ...extra
            },
            "Notes saved successfully."
        );
    }

    // ---------- Activity section ----------

    function buildActivitiesSection(day, destination) {
        const activities = destination.activities || [];

        const section = ET.h(
            "section",
            { class: "trip-activities" },

            ET.h(
                "h5",
                { class: "trip-content-heading" },
                `Activities (${activities.length}/20)`
            )
        );

        if (!activities.length) {
            section.append(
                ET.h(
                    "p",
                    { class: "trip-search-message" },
                    "No activities planned yet."
                )
            );
        }

        activities.forEach((activity, index) => {
            const removeButton = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-button trip-button--danger",
                    "aria-label": `Remove activity: ${activity}`
                },
                "×"
            );

            removeButton.disabled = plannerState.isBusy;

            removeButton.addEventListener(
                "click",
                () => removeTripActivity(
                    day.day_number,
                    destination,
                    index
                )
            );

            section.append(
                ET.h(
                    "div",
                    { class: "trip-activity" },

                    ET.h(
                        "span",
                        {},
                        activity
                    ),

                    removeButton
                )
            );
        });

        const input = ET.h(
            "input",
            {
                type: "text",
                maxlength: "200",
                placeholder: "Add an activity...",
                "aria-label": "New activity",
                required: ""
            }
        );

        const addButton = ET.h(
            "button",
            {
                type: "submit",
                class: "trip-button trip-button--primary"
            },
            "+ Add"
        );

        const limitReached = activities.length >= 20;

        input.disabled =
            plannerState.isBusy || limitReached;

        addButton.disabled = true;

        input.addEventListener("input", () => {
            addButton.disabled =
                plannerState.isBusy ||
                limitReached ||
                !input.value.trim();
        });

        const form = ET.h(
            "form",
            { class: "trip-activity-form" },
            input,
            addButton
        );

        form.addEventListener("submit", (event) => {
            event.preventDefault();

            addTripActivity(
                day.day_number,
                destination,
                input.value
            );
        });

        section.append(form);

        if (limitReached) {
            section.append(
                ET.h(
                    "p",
                    { class: "trip-search-message" },
                    "Maximum of 20 activities reached."
                )
            );
        }

        return section;
    }

    // ---------- Reusable notes editor ----------

    function buildNotesSection(
        title,
        currentNotes,
        scope,
        extra = {}
    ) {
        const notes = currentNotes || "";

        const preview = ET.h(
            "p",
            { class: "trip-notes-preview" },
            notes || "No notes yet."
        );

        const textarea = ET.h(
            "textarea",
            {
                rows: "3",
                maxlength: "2000",
                placeholder: "Write your notes here...",
                "aria-label": title
            }
        );

        textarea.value = notes;
        textarea.disabled = plannerState.isBusy;

        const counter = ET.h(
            "span",
            { class: "trip-notes-counter" },
            `${notes.length}/2000`
        );

        textarea.addEventListener("input", () => {
            counter.textContent =
                `${textarea.value.length}/2000`;
        });

        const editButton = ET.h(
            "button",
            {
                type: "button",
                class: "trip-button",
                "aria-expanded": "false"
            },
            notes ? "Edit notes" : "+ Add notes"
        );

        editButton.disabled = plannerState.isBusy;

        const cancelButton = ET.h(
            "button",
            {
                type: "button",
                class: "trip-button"
            },
            "Cancel"
        );

        const saveButton = ET.h(
            "button",
            {
                type: "submit",
                class: "trip-button trip-button--primary"
            },
            "Save notes"
        );

        const editor = ET.h(
            "form",
            { class: "trip-notes-editor" },

            textarea,
            counter,

            ET.h(
                "div",
                { class: "trip-notes-actions" },
                cancelButton,
                saveButton
            )
        );

        editor.hidden = true;

        function toggleEditor(open) {
            editor.hidden = !open;
            preview.hidden = open;
            editButton.hidden = open;

            editButton.setAttribute(
                "aria-expanded",
                String(open)
            );

            if (open) {
                textarea.focus();
            }
        }

        editButton.addEventListener("click", () => {
            if (plannerState.isBusy) return;

            toggleEditor(true);
        });

        cancelButton.addEventListener("click", () => {
            textarea.value = notes;

            counter.textContent =
                `${notes.length}/2000`;

            toggleEditor(false);
            editButton.focus();
        });

        editor.addEventListener("submit", (event) => {
            event.preventDefault();

            saveTripNotes(
                scope,
                textarea.value.trim(),
                extra
            );
        });

        return ET.h(
            "section",
            { class: "trip-notes-section" },

            ET.h(
                "h5",
                { class: "trip-content-heading" },
                title
            ),

            preview,
            editButton,
            editor
        );
    }


    // ---------- Destination card ----------

    function buildDestinationCard(
        day,
        destination,
        index
    ) {
        const position = ET.h(
            "span",
            { class: "trip-destination__position" },
            String(index + 1)
        );

        const details = ET.h(
            "div",
            { class: "trip-destination__details" },

            ET.h(
                "h4",
                { class: "trip-destination__name" },
                destination.name
            ),

            ET.h(
                "p",
                { class: "trip-destination__meta" },
                `${destination.country} · ` +
                (
                    destination.kind === "city"
                        ? "City"
                        : "Region"
                )
            )
        );

        const header = ET.h(
            "div",
            { class: "trip-destination__header" },
            position,
            details
        );

        function actionButton(
            label,
            handler,
            disabled = false
        ) {
            const button = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-button"
                },
                label
            );

            button.disabled =
                disabled || plannerState.isBusy;

            button.addEventListener(
                "click",
                handler
            );

            return button;
        }

        const upButton = actionButton(
            "↑ Up",
            () => reorderTripDestination(
                day.day_number,
                index,
                index - 1
            ),
            index === 0
        );

        const downButton = actionButton(
            "↓ Down",
            () => reorderTripDestination(
                day.day_number,
                index,
                index + 1
            ),
            index === day.destinations.length - 1
        );

        const movePanel = buildMovePanel(
            day,
            destination
        );

        const moveButton = actionButton(
            "Move",
            () => {
                movePanel.hidden = !movePanel.hidden;

                moveButton.setAttribute(
                    "aria-expanded",
                    String(!movePanel.hidden)
                );
            },
            getActiveTrip().duration === 1
        );

        moveButton.setAttribute(
            "aria-expanded",
            "false"
        );

        const removeButton = actionButton(
            "Remove",
            () => removeTripDestination(
                day.day_number,
                destination
            )
        );

        removeButton.classList.add(
            "trip-button--danger"
        );

        const actions = ET.h(
            "div",
            { class: "trip-destination__actions" },
            upButton,
            downButton,
            moveButton,
            removeButton
        );

        return ET.h(
            "article",
            { class: "trip-destination" },
            header,
            actions,
            movePanel,
            buildActivitiesSection(day, destination),
            buildNotesSection(
                "Destination notes",
                destination.notes,
                "destination",
                {
                    day_number: day.day_number,
                    kind: destination.kind,
                    destination_id: destination.id
                }
            )
        );
    }


    // ---------- Daily itinerary rendering ----------

    function renderDailyItinerary() {
        const trip = getActiveTrip();

        elements.dayList.replaceChildren();

        if (!trip) {
            elements.itineraryCount.textContent = "";
            return;
        }

        elements.itineraryCount.textContent =
            trip.duration === 1
                ? "1 day"
                : `${trip.duration} days`;

        trip.days.forEach((day) => {
            const date = parseDate(day.date);

            const month = new Intl.DateTimeFormat(
                "en-GB",
                {
                    month: "short",
                    timeZone: "UTC"
                }
            ).format(date).toUpperCase();

            const weekday = new Intl.DateTimeFormat(
                "en-GB",
                {
                    weekday: "short",
                    timeZone: "UTC"
                }
            ).format(date);

            const dateCard = ET.h(
                "div",
                { class: "trip-day__date" },

                ET.h(
                    "span",
                    { class: "trip-day__month" },
                    month
                ),

                ET.h(
                    "span",
                    { class: "trip-day__number" },
                    String(date.getUTCDate())
                ),

                ET.h(
                    "span",
                    { class: "trip-day__weekday" },
                    weekday
                )
            );

            const destinationCount =
                day.destinations.length;

            const header = ET.h(
                "div",
                { class: "trip-day__header" },

                ET.h(
                    "h4",
                    { class: "trip-day__title" },
                    `Day ${day.day_number}`
                ),

                ET.h(
                    "span",
                    { class: "trip-day__meta" },
                    destinationCount === 1
                        ? "1 destination"
                        : `${destinationCount} destinations`
                )
            );

            const destinationList = ET.h(
                "div",
                { class: "trip-day__destinations" }
            );

          day.destinations.forEach((destination, index) => {
    destinationList.append(
        buildDestinationCard(
            day,
            destination,
            index
        )
    );
});

            const addButton = ET.h(
                "button",
                {
                    type: "button",
                    class: "trip-add-destination"
                },
                "+ Add destination"
            );

            addButton.disabled =
    plannerState.isBusy ||
    day.destinations.length >= 10;

addButton.addEventListener(
    "click",
    () => openDestinationSearch(day.day_number)
);

            const content = ET.h(
                "div",
                { class: "trip-day__content" },
                header
            );

            content.append(
                buildNotesSection(
                    "Day notes",
                    day.notes,
                    "day",
                    {
                        day_number: day.day_number
                    }
                )
            );

           content.append(destinationList);

if (
    destinationSearchTripId === trip.id &&
    plannerState.destinationDay === day.day_number
) {
    content.append(
        buildDestinationSearchPanel(day.day_number)
    );
} else {
    content.append(addButton);
}

            const dayCard = ET.h(
                "article",
                {
                    class: "trip-day",
                    "data-day-number": String(day.day_number)
                },
                dateCard,
                content
            );

                       elements.dayList.append(dayCard);
        });

        renderDestinationResults();
    }


    // ---------- Main rendering ----------


    // ---------- PDF export ----------

    async function downloadTripPdf() {
        if (plannerState.isBusy) return;

        const trip = getActiveTrip();

        if (!trip) {
            setStatus(
                "Please select a trip first.",
                "error"
            );
            return;
        }

        setBusy(true);
        clearStatus();

        elements.exportPdf.textContent =
            "Generating PDF...";

        renderPlanner();

        let downloadUrl = null;

        try {
            const response = await fetch(
                "/api/trips/export/pdf",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({ trip })
                }
            );

            if (!response.ok) {
                let message = "PDF generation failed.";

                try {
                    const data = await response.json();
                    message = data.error || message;
                } catch (_) {
                    // Keep the default error message.
                }

                throw new Error(message);
            }

            const contentType =
                response.headers.get("Content-Type") || "";

            if (!contentType.includes("application/pdf")) {
                throw new Error(
                    "The server returned an invalid PDF response."
                );
            }

            const blob = await response.blob();

            if (!blob.size) {
                throw new Error(
                    "The generated PDF is empty."
                );
            }

            downloadUrl = URL.createObjectURL(blob);

            const link = document.createElement("a");

            link.href = downloadUrl;
            link.download = "europe-travel-itinerary.pdf";

            document.body.appendChild(link);

            try {
                link.click();
            } finally {
                link.remove();
            }

            setStatus(
                "Your itinerary PDF is ready.",
                "success"
            );

        } catch (error) {
            setStatus(
                error.message || "PDF download failed.",
                "error"
            );

            console.error(
                "Trip PDF export failed:",
                error
            );

        } finally {
            if (downloadUrl) {
                const url = downloadUrl;

                setTimeout(
                    () => URL.revokeObjectURL(url),
                    30000
                );
            }

            setBusy(false);

            elements.exportPdf.textContent =
                "Export PDF";

            renderPlanner();
        }
    }

    function renderPlanner() {

        elements.exportPdf.disabled =
            plannerState.isBusy ||
            !getActiveTrip();

        elements.exportPdf.setAttribute(
            "aria-busy",
            String(plannerState.isBusy)
        );

        const mapTrip = getActiveTrip();

        elements.showMap.disabled =
            plannerState.isBusy ||
            !mapTrip ||
            !mapTrip.days.some(
                (day) => day.destinations.length > 0
            );

        const activeTrip = getActiveTrip();

        updateCollectionCount();
        renderTripCollection();
        renderTripOverview();
        renderDailyItinerary();

        elements.empty.hidden =
            plannerState.trips.length > 0 ||
            !elements.formPanel.hidden;

        elements.workspace.hidden =
            !activeTrip ||
            !elements.formPanel.hidden;

        elements.newTrip.disabled =
            plannerState.isBusy ||
            plannerState.trips.length >= MAX_SAVED_TRIPS;
    }

    // ---------- Panel management ----------

    function openPlanner() {
        if (plannerState.isOpen) return;

        if (typeof ET.closeCompare === "function") {
            ET.closeCompare();
        }

        if (typeof ET.closeDrawer === "function") {
            ET.closeDrawer();
        }

        plannerState.isOpen = true;

        elements.panel.hidden = false;

        elements.open.setAttribute(
            "aria-expanded",
            "true"
        );

        renderPlanner();

        elements.title.focus();

        emit("trip:opened", {});
    }

    function closePlanner() {
        if (!plannerState.isOpen) return;

        if (plannerState.isBusy) return;
        resetDestinationSearch();
        plannerState.isOpen = false;

        elements.panel.hidden = true;

        elements.open.setAttribute(
            "aria-expanded",
            "false"
        );

        clearStatus();

        elements.open.focus();

        emit("trip:closed", {});
    }

    // ---------- Create form ----------

    function openCreateForm() {
        if (plannerState.isBusy) return;
           resetDestinationSearch();

        if (
            plannerState.trips.length >= MAX_SAVED_TRIPS
        ) {
            setStatus(
                `You can save up to ${MAX_SAVED_TRIPS} trips.`,
                "error"
            );

            return;
        }

        plannerState.formMode = "create";
        plannerState.editingTripId = null;

        elements.form.reset();

        elements.formTitle.textContent =
            "Create a new trip";

        elements.formSubmit.textContent =
            "Create trip";

        const today = new Date();

        const end = new Date(today);
        end.setDate(end.getDate() + 6);

        elements.startDate.value =
            localDateString(today);

        elements.endDate.value =
            localDateString(end);

        setFormError("");
        clearStatus();

        elements.formPanel.hidden = false;

        updateDurationPreview();
        renderPlanner();

        elements.name.focus();
    }

    function closeForm() {
        if (plannerState.isBusy) return;

        elements.formPanel.hidden = true;

        plannerState.formMode = "create";
        plannerState.editingTripId = null;

        elements.form.reset();

        setFormError("");

        renderPlanner();

        elements.newTrip.focus();
    }

    // ---------- Form validation ----------

    function readTripForm() {
        const name = elements.name.value.trim();
        const startDate = elements.startDate.value;
        const endDate = elements.endDate.value;
        const notes = elements.notes.value.trim();

        if (!name) {
            throw new Error(
                "Please enter a trip name."
            );
        }

        if (name.length > 100) {
            throw new Error(
                "Trip name cannot exceed 100 characters."
            );
        }

        const duration = calculateDuration(
            startDate,
            endDate
        );

        if (duration === null || duration < 1) {
            throw new Error(
                "Please choose valid travel dates."
            );
        }

        if (duration > MAX_TRIP_DAYS) {
            throw new Error(
                `Trips cannot exceed ${MAX_TRIP_DAYS} days.`
            );
        }

        if (notes.length > 2000) {
            throw new Error(
                "Notes cannot exceed 2000 characters."
            );
        }

        return {
            name,
            start_date: startDate,
            end_date: endDate,
            notes
        };
    }

    // ---------- Trip form submission ----------

    async function handleFormSubmit(event) {
        event.preventDefault();

        if (plannerState.isBusy) return;

        setFormError("");
        clearStatus();

        let payload;

        try {
            payload = readTripForm();

        } catch (error) {
            setFormError(error.message);
            return;
        }

        const editing =
            plannerState.formMode === "edit";

        const trip = editing
            ? plannerState.trips.find(
                (item) =>
                    item.id === plannerState.editingTripId
            )
            : null;

        if (editing && !trip) {
            setFormError("Trip could not be found.");
            return;
        }

        if (
            !editing &&
            plannerState.trips.length >= MAX_SAVED_TRIPS
        ) {
            setFormError(
                `You can save up to ${MAX_SAVED_TRIPS} trips.`
            );
            return;
        }

        setBusy(true);
        renderPlanner();

        elements.formSubmit.textContent = editing
            ? "Saving..."
            : "Creating...";

        try {
            let data;

            if (editing) {
                const discardedDays = trip.days.filter(
                    (day) =>
                        (
                            day.date < payload.start_date ||
                            day.date > payload.end_date
                        ) &&
                        (
                            day.destinations.length > 0 ||
                            day.notes.trim()
                        )
                );

                let allowDiscard = false;

                if (discardedDays.length) {
                    allowDiscard = window.confirm(
                        "Changing these dates will remove " +
                        `${discardedDays.length} planned days. ` +
                        "Do you want to continue?"
                    );

                    if (!allowDiscard) return;
                }

                data = await plannerRequest(
                    "/api/trips/update",
                    {
                        trip,
                        ...payload,
                        allow_discard: allowDiscard
                    }
                );

            } else {
                data = await plannerRequest(
                    "/api/trips/create",
                    payload
                );
            }

            storeTrip(data.trip, data.summary);

            elements.formPanel.hidden = true;
            elements.form.reset();

            plannerState.formMode = "create";
            plannerState.editingTripId = null;

            setStatus(
                editing
                    ? "Trip updated successfully."
                    : "Trip created successfully.",
                "success"
            );

        } catch (error) {
            setFormError(error.message);

        } finally {
            setBusy(false);

            elements.formSubmit.textContent =
                plannerState.formMode === "edit"
                    ? "Save changes"
                    : "Create trip";

            renderPlanner();
        }
    }


    // ---------- Trip map integration ----------

    async function showActiveTripOnMap() {
        const trip = getActiveTrip();

        if (!trip || plannerState.isBusy) return;

        if (!ET.tripMap) {
            setStatus("Trip map is unavailable.", "error");
            return;
        }

        const hasDestinations = trip.days.some(
            (day) => day.destinations.length > 0
        );

        if (!hasDestinations) {
            setStatus(
                "Add at least one destination first.",
                "error"
            );
            return;
        }

        setBusy(true);
        renderPlanner();

        setStatus("Preparing itinerary map...");

        let result = null;

        try {
            result = await ET.tripMap.show(trip);

        } catch (error) {
            ET.tripMap.clear();

            setStatus(error.message, "error");

        } finally {
            setBusy(false);
            renderPlanner();
        }

        if (result) {
            closePlanner();

            if (result.missing > 0) {
                showStatus(
                    `${result.missing} stops could not be mapped.`
                );
            }
        }
    }

    // ---------- Event listeners ----------

    elements.exportPdf.addEventListener(
        "click",
        downloadTripPdf
    );


    elements.showMap.addEventListener(
        "click",
        showActiveTripOnMap
    );

    elements.open.addEventListener(
        "click",
        openPlanner
    );

    elements.close.addEventListener(
        "click",
        closePlanner
    );

    elements.newTrip.addEventListener(
        "click",
        openCreateForm
    );

    elements.emptyCreate.addEventListener(
        "click",
        openCreateForm
    );

    elements.formCancel.addEventListener(
        "click",
        closeForm
    );

    elements.startDate.addEventListener(
        "change",
        updateDurationPreview
    );

    elements.endDate.addEventListener(
        "change",
        updateDurationPreview
    );

    elements.form.addEventListener(
        "submit",
        handleFormSubmit
    );

    document.addEventListener("keydown", (event) => {
        if (
            event.key !== "Escape" ||
            !plannerState.isOpen
        ) {
            return;
        }

        event.preventDefault();

        if (!elements.formPanel.hidden) {
            closeForm();
        } else {
            closePlanner();
        }
    });

    // ---------- Project integration ----------

    on("ready", () => {
        plannerState.isReady = true;
    });

    on("saved:changed", () => {
        if (
            plannerState.isOpen &&
            plannerState.destinationMode === "saved" &&
            plannerState.destinationDay !== null
        ) {
            renderDestinationResults();
        }
    });

    on("trip:opened", () => {
        if (storageWarning) {
            setStatus(storageWarning, "error");
        }
    });

    // ---------- Public interface ----------

    ET.tripPlanner = {
        open: openPlanner,
        close: closePlanner,
        getState: getPlannerState,
        calculateDuration,
        formatDate
    };

    // ---------- Initialization ----------

    renderPlanner();

    restoreTrips();

    console.info(
        "Personal Trip Planner initialized."
    );

})();
