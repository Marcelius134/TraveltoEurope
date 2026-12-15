
/* Region and city destination search */

(() => {
    "use strict";

    const ET = window.ET;

    const input = document.getElementById("destination-search-input");
    const clearButton = document.getElementById("destination-search-clear");
    const panel = document.getElementById("destination-search-panel");
    const list = document.getElementById("destination-search-results");
    const message = document.getElementById("destination-search-message");

    if (!ET || !input || !panel || !list) return;

    const aliases = {
        sevilla: "seville",
        munchen: "munich",
        wien: "vienna",
        roma: "rome",
        firenze: "florence",
        napoli: "naples",
        praha: "prague",
        lisboa: "lisbon",
        koln: "cologne",
        athina: "athens"
    };

    let destinations = [];
    let results = [];
    let activeIndex = -1;
    let loading = true;
    let loadFailed = false;

    function normalize(value) {
        return String(value)
            .toLowerCase()
            .normalize("NFKD")
            .replace(/\p{M}/gu, "")
            .trim()
            .replace(/\s+/g, " ");
    }

    function canonicalName(value) {
        const name = normalize(value);
        return aliases[name] || name;
    }

    function matchRank(query, name) {
        query = canonicalName(query);
        name = canonicalName(name);

        if (!query) return -1;
        if (name === query) return 0;
        if (name.startsWith(query)) return 1;

        if (name.split(" ").some(word => word.startsWith(query))) {
            return 2;
        }

        if (name.includes(query)) return 3;

        return -1;
    }

    async function loadDestinations() {
        try {
            const [regionData, cityData] = await Promise.all([
                ET.api("/api/regions"),
                ET.api("/api/cities")
            ]);

            const countries = new Map(
                regionData.regions.map(region => [
                    region.id,
                    region.country_name
                ])
            );

            const regions = regionData.regions.map(region => ({
                id: region.id,
                name: region.name,
                country: region.country_name,
                type: "region"
            }));

            const cities = cityData.cities.map(city => ({
                id: city.id,
                name: city.name,
                country: countries.get(city.region_id) || "",
                type: "city"
            }));

            destinations = [...regions, ...cities];

        } catch (error) {
            loadFailed = true;
            console.error("Destination search could not load:", error);
        } finally {
            loading = false;

            if (input.value.trim()) {
                updateResults();
            }
        }
    }

    function searchDestinations(query) {
        return destinations
            .map(destination => ({
                ...destination,
                rank: matchRank(query, destination.name)
            }))
            .filter(destination => destination.rank >= 0)
            .sort((a, b) => {
                if (a.type !== b.type) {
                    return a.type === "region" ? -1 : 1;
                }

                return a.rank - b.rank ||
                    normalize(a.name).localeCompare(normalize(b.name)) ||
                    a.id.localeCompare(b.id);
            })
            .slice(0, 8);
    }

    function openPanel() {
        panel.hidden = false;
        input.setAttribute("aria-expanded", "true");
    }

    function closePanel() {
        panel.hidden = true;
        activeIndex = -1;

        input.setAttribute("aria-expanded", "false");
        input.removeAttribute("aria-activedescendant");

        list.querySelectorAll('[role="option"]').forEach(option => {
            option.setAttribute("aria-selected", "false");
        });
    }

    function createOption(destination, index) {
        const option = document.createElement("li");

        option.id = `destination-option-${index}`;
        option.className = "destination-search__option";
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", "false");

        const icon = document.createElement("span");
        icon.className = "destination-search__icon";
        icon.textContent = destination.type === "region" ? "◇" : "●";
        icon.setAttribute("aria-hidden", "true");

        const details = document.createElement("span");
        details.className = "destination-search__details";

        const name = document.createElement("span");
        name.className = "destination-search__name";
        name.textContent = destination.name;

        const meta = document.createElement("span");
        meta.className = "destination-search__meta";

        const typeLabel = destination.type === "region"
            ? "Region"
            : "City";

        meta.textContent = [destination.country, typeLabel]
            .filter(Boolean)
            .join(" · ");

        const arrow = document.createElement("span");
        arrow.className = "destination-search__arrow";
        arrow.textContent = "›";
        arrow.setAttribute("aria-hidden", "true");

        details.append(name, meta);
        option.append(icon, details, arrow);

        option.addEventListener("mousedown", event => {
            event.preventDefault();
        });

        option.addEventListener("click", () => {
            selectDestination(destination);
        });

        return option;
    }

    function renderResults() {
        list.replaceChildren();
        message.textContent = "";
        activeIndex = -1;

        input.removeAttribute("aria-activedescendant");

        if (loading) {
            message.textContent = "Loading destinations...";
            return;
        }

        if (loadFailed) {
            message.textContent = "Could not load destinations. Refresh the page.";
            return;
        }

        if (!results.length) {
            message.textContent = "No matching destinations found.";
            return;
        }

        results.forEach((destination, index) => {
            list.appendChild(createOption(destination, index));
        });
    }

    function updateResults() {
        const query = input.value.trim();

        clearButton.hidden = !input.value;

        if (!query) {
            results = [];
            list.replaceChildren();
            message.textContent = "";
            closePanel();
            return;
        }

        results = searchDestinations(query);

        renderResults();
        openPanel();
    }

    function setActive(index) {
        if (!results.length) return;

        activeIndex = (index + results.length) % results.length;

        const options = list.querySelectorAll('[role="option"]');

        options.forEach((option, optionIndex) => {
            option.setAttribute(
                "aria-selected",
                String(optionIndex === activeIndex)
            );
        });

        const activeOption = options[activeIndex];

        if (activeOption) {
            input.setAttribute(
                "aria-activedescendant",
                activeOption.id
            );

            activeOption.scrollIntoView({
                block: "nearest"
            });
        }
    }

    async function selectDestination(destination) {
        input.value = destination.name;
        clearButton.hidden = false;

        closePanel();

        try {
            if (destination.type === "region") {
                await ET.selectRegion(destination.id);
            } else {
                await ET.openCity(destination.id);
            }
        } catch (error) {
            console.error("Could not open destination:", error);

            message.textContent = "Could not open this destination.";
            list.replaceChildren();
            results = [];
            openPanel();
        }
    }

    input.addEventListener("input", updateResults);

    input.addEventListener("focus", () => {
        if (input.value.trim()) {
            updateResults();
        }
    });

    input.addEventListener("keydown", event => {
        if (event.key === "Escape") {
            closePanel();
            return;
        }

        if (event.key === "ArrowDown") {
            event.preventDefault();

            if (panel.hidden) updateResults();

            setActive(activeIndex + 1);
        }

        if (event.key === "ArrowUp") {
            event.preventDefault();

            if (panel.hidden) updateResults();

            setActive(
                activeIndex < 0
                    ? results.length - 1
                    : activeIndex - 1
            );
        }

        if (event.key === "Enter" && !panel.hidden && results.length) {
            event.preventDefault();

            selectDestination(
                results[activeIndex >= 0 ? activeIndex : 0]
            );
        }

        if (event.key === "Tab") {
            closePanel();
        }
    });

    clearButton.addEventListener("click", () => {
        input.value = "";
        updateResults();
        input.focus();
    });

    document.addEventListener("click", event => {
        if (!event.target.closest(".destination-search")) {
            closePanel();
        }
    });

    ET.on("ready", loadDestinations);
})();
