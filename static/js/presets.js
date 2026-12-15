
// EuropeTravel: predefined travel preferences and seasonal guidance.
(function () {
    "use strict";

    const ET = window.ET;

    const presetList = document.getElementById("preset-list");
    const presetStatus = document.getElementById("preset-status");
    const monthList = document.getElementById("month-list");

    if (!ET || !presetList || !presetStatus || !monthList) return;

    let presets = [];
    let applyingPreset = false;
    let requestVersion = 0;
    let seasonVersion = 0;

    const MONTH_NAMES = [
        "January", "February", "March",
        "April", "May", "June",
        "July", "August", "September",
        "October", "November", "December"
    ];

    const SHORT_DESCRIPTIONS = {
        beach: "Sun & coast",
        nature: "Explore nature",
        cultural: "History & culture",
        quiet: "Peace & quiet",
        winter: "Cold & nature",
        balanced: "All-round travel"
    };

    const ICONS = {
        umbrella: [
            "M3 13a9 9 0 0 1 18 0H3Z",
            "M12 13v6a2 2 0 0 0 4 0",
            "M12 2v2"
        ],
        trees: [
            "M12 2 6 10h3l-5 7h16l-5-7h3L12 2Z",
            "M12 17v5"
        ],
        landmark: [
            "M3 9 12 3l9 6H3Z",
            "M5 10v9M10 10v9M14 10v9M19 10v9",
            "M3 21h18"
        ],
        leaf: [
            "M20 4C8 3 3 8 5 15c2 7 16 6 15-11Z",
            "M3 21 15 9"
        ],
        snowflake: [
            "M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7",
            "m9 5 3 3 3-3",
            "m9 19 3-3 3 3"
        ],
        compass: [
            "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Z",
            "m16 8-3 5-5 3 3-5 5-3Z"
        ]
    };

    // ---------- Seasonal guidance elements ----------

    const seasonPanel = ET.h(
        "div",
        {
            class: "season-guidance",
            role: "status",
            "aria-live": "polite"
        }
    );

    seasonPanel.hidden = true;
    monthList.insertAdjacentElement("afterend", seasonPanel);

    // ---------- Helpers ----------

    function createIcon(name) {
        const icon = ET.svg("svg", {
            viewBox: "0 0 24 24",
            fill: "none",
            stroke: "currentColor",
            "stroke-width": "1.7",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
            "aria-hidden": "true"
        });

        const paths = ICONS[name] || ICONS.compass;

        paths.forEach((path) => {
            icon.append(ET.svg("path", { d: path }));
        });

        return icon;
    }

    function setStatus(message) {
        presetStatus.textContent = message;
    }

   function getActivePreset() {
    return presets.find(
        (preset) => preset.id === ET.state.presetId
    );
}

    function filtersMatch(expected, actual) {
        const expectedKeys = Object.keys(expected);
        const actualKeys = Object.keys(actual);

        if (expectedKeys.length !== actualKeys.length) {
            return false;
        }

        return expectedKeys.every(
            (key) => expected[key] === actual[key]
        );
    }

    function monthName(month) {
        return MONTH_NAMES[month - 1] || "Any month";
    }

    async function evaluateSeason(preset, month) {
        return ET.api(
            "/api/presets/" +
            encodeURIComponent(preset.id) +
            "/season",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({ month: month })
            }
        );
    }

    // ---------- Selection ----------

   function updateSelection() {
    presetList.querySelectorAll(".preset-card").forEach(
        (button) => {
            button.setAttribute(
                "aria-pressed",
                String(
                    button.dataset.presetId === ET.state.presetId
                )
            );
        }
    );
}

    function highlightRecommendedMonths(preset) {
        const buttons = monthList.querySelectorAll("button");

        const recommended = preset
            ? preset.recommended_months || []
            : [];

        const seasonal =
            recommended.length > 0 &&
            recommended.length < 12;

        buttons.forEach((button, index) => {
            const isRecommended =
                seasonal &&
                recommended.includes(index + 1);

            button.classList.toggle(
                "is-recommended-month",
                isRecommended
            );

            if (isRecommended) {
                button.setAttribute(
                    "data-season-recommended",
                    "true"
                );
            } else {
                button.removeAttribute(
                    "data-season-recommended"
                );
            }
        });
    }

    function clearSeasonGuidance() {
        seasonVersion++;

        seasonPanel.hidden = true;
        seasonPanel.replaceChildren();

        highlightRecommendedMonths(null);
    }

    // ---------- Seasonal guidance ----------

    async function useRecommendedMonth(preset, month) {
    if (ET.state.presetId !== preset.id) return;

    try {
        await ET.applyState({
            filters: { ...ET.state.filters },
            month: month,
            threshold: ET.state.threshold,
            presetId: preset.id
        });

        await syncSelection();

    } catch (error) {
        ET.showStatus(error.message);
    }
}

    function renderSeasonGuidance(preset, result) {
        seasonPanel.replaceChildren();
        seasonPanel.hidden = false;

        seasonPanel.classList.toggle(
            "season-guidance--warning",
            result.season_status === "outside_season"
        );

        const seasonLabel = ET.h(
            "div",
            { class: "season-guidance__label" },
            "Recommended season: " + result.season_label
        );

        seasonPanel.append(seasonLabel);

        if (result.season_status === "outside_season") {
            seasonPanel.append(
                ET.h(
                    "div",
                    { class: "season-guidance__title" },
                    "Outside recommended season"
                ),
                ET.h(
                    "p",
                    { class: "season-guidance__text" },
                    monthName(result.selected_month) +
                    " is outside the recommended season for " +
                    preset.name +
                    ". You can keep this month or choose a recommended one."
                )
            );

        } else if (result.season_status === "compatible") {
            seasonPanel.append(
                ET.h(
                    "p",
                    { class: "season-guidance__text" },
                    monthName(result.selected_month) +
                    " is within the recommended season."
                )
            );

        } else if (result.season_status === "no_month") {
            seasonPanel.append(
                ET.h(
                    "p",
                    { class: "season-guidance__text" },
                    "No specific travel month selected."
                )
            );
        }

        const canRecommend =
            result.resolved_month !== null &&
            result.resolved_month !== result.selected_month;

        if (canRecommend) {
            seasonPanel.append(
                ET.h(
                    "button",
                    {
                        type: "button",
                        class: "season-guidance__button",
                        onclick: () => useRecommendedMonth(
                            preset,
                            result.resolved_month
                        )
                    },
                    "Use " + monthName(result.resolved_month)
                )
            );
        }
    }

    async function refreshSeasonGuidance(preset) {
        const version = ++seasonVersion;
        const selectedMonth = ET.state.month ?? null;

        highlightRecommendedMonths(preset);

        try {
            const result = await evaluateSeason(
                preset,
                selectedMonth
            );

            if (
                version !== seasonVersion ||
                 ET.state.presetId !== preset.id ||               
                 (ET.state.month ?? null) !== selectedMonth
            ) {
                return;
            }

            renderSeasonGuidance(preset, result);

        } catch (error) {
            if (version !== seasonVersion) return;

            seasonPanel.hidden = false;
            seasonPanel.classList.remove(
                "season-guidance--warning"
            );

            seasonPanel.textContent =
                "Seasonal guidance is temporarily unavailable.";

            console.error("Season guidance error:", error);
        }
    }

    // ---------- Synchronization ----------

   
async function syncSelection() {
    if (applyingPreset) return;

    const preset = getActivePreset();

    if (!preset) {
        updateSelection();
        clearSeasonGuidance();

        setStatus(
            Object.keys(ET.state.filters).length > 0
                ? "Custom preferences. Choose a travel style to apply a preset."
                : "Select a travel style to get started."
        );

        return;
    }

    if (!filtersMatch(preset.filters, ET.state.filters)) {
        ET.state.presetId = null;

        updateSelection();
        clearSeasonGuidance();

        setStatus(
            "Custom preferences. Choose a travel style to apply a preset."
        );

        return;
    }

    updateSelection();

    setStatus(
        preset.name +
        " selected. You can adjust the filters below."
    );

    await refreshSeasonGuidance(preset);
}

    // ---------- Apply a travel preset ----------

    
async function applyPreset(preset) {
    const version = ++requestVersion;

    applyingPreset = true;
    seasonVersion++;

    setStatus("Applying " + preset.name + "...");

    try {
        let currentMonth = ET.state.month ?? null;

        let result = await evaluateSeason(
            preset,
            currentMonth
        );

        if (version !== requestVersion) return;

        if ((ET.state.month ?? null) !== currentMonth) {
            currentMonth = ET.state.month ?? null;

            result = await evaluateSeason(
                preset,
                currentMonth
            );

            if (version !== requestVersion) return;
        }

        await ET.applyState({
            filters: { ...preset.filters },
            month: result.resolved_month,
            threshold: ET.state.threshold,
            presetId: preset.id
        });

        if (version !== requestVersion) return;

        applyingPreset = false;

        await syncSelection();

    } catch (error) {
        if (version !== requestVersion) return;

        applyingPreset = false;

        updateSelection();
        clearSeasonGuidance();

        setStatus(
            "Couldn't apply this travel preference."
        );

        ET.showStatus(error.message);
    }
}


    // ---------- Render preset cards ----------

    function renderPresets() {
        presetList.replaceChildren(
            ...presets.map((preset) => {
                const icon = ET.h(
                    "span",
                    { class: "preset-icon" },
                    createIcon(preset.icon)
                );

                const name = ET.h(
                    "span",
                    { class: "preset-name" },
                    preset.name
                );

                const description = ET.h(
                    "span",
                    { class: "preset-description" },
                    SHORT_DESCRIPTIONS[preset.id] ||
                    preset.description
                );

                return ET.h(
                    "button",
                    {
                        type: "button",
                        class: "preset-card",
                        title:
                            preset.description +
                            " Recommended season: " +
                            preset.season_label,
                        "data-preset-id": preset.id,
                        "aria-pressed": "false",
                        onclick: () => applyPreset(preset)
                    },
                    icon,
                    name,
                    description
                );
            })
        );

        updateSelection();
    }

    // ---------- Initialization ----------

    async function loadPresets() {
        try {
            const data = await ET.api("/api/presets");

            presets = data.presets || [];

            renderPresets();

            setStatus(
                presets.length
                    ? "Select a travel style to get started."
                    : "No travel preferences available."
            );

        } catch (error) {
            setStatus(
                "Travel preferences could not be loaded."
            );

            console.error("Preset loading error:", error);
        }
    }

    ET.on("ready", loadPresets);
    ET.on("match:updated", syncSelection);

})();
