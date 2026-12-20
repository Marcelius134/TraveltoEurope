
// EuropeTravel: synchronize the page address with the current
// filters, travel preset, month, region, city and comparison.
//
// Example: /?temperature=high&coast=high&month=7&fit=80&region=ES61
//          /?coast=high&from=istanbul&maxkm=1500&countries=EL,HR
//          /?preset=winter&temperature=low&nature=high&month=1&from=ankara&maxkm=2000

(function () {
  "use strict";

  const ET = window.ET;
  const { state, on } = ET;

  const BASEMAPS = ["dark", "terrain", "satellite"];

  let restoring = true;

  // ---------- Serialize current state ----------

  function currentParams() {
    const params = new URLSearchParams();

    if (state.presetId) {
      params.set("preset", state.presetId);
    }

    state.meta.filters.forEach((filter) => {
      if (state.filters[filter.name]) {
        params.set(
          filter.name,
          state.filters[filter.name]
        );
      }
    });
    if (state.month) params.set("month", state.month);
    if (state.origin) {
      params.set("from", state.origin);
      params.set("maxkm", state.maxKm);
    }
    if (state.countries.length > 0) params.set("countries", state.countries.join(","));
    if (state.threshold !== state.meta.default_threshold) params.set("fit", state.threshold);
    if (state.view === "city" && state.cityId) params.set("city", state.cityId);
    else if (state.view === "region" && state.selected) params.set("region", state.selected);
    if (state.basemap !== "dark") params.set("map", state.basemap);
    if (state.compare && state.compare.length > 0) params.set("compare", state.compare.join(","));
    if (state.compareOpen) params.set("show", "compare");
    return params;
  }

  // ---------- Synchronize URL ----------

  function syncAddress() {
    if (restoring || !state.meta) return;
    // Commas are safe in an address; leaving them unescaped keeps "countries=IT,EL" readable.
    const query = currentParams().toString().replace(/%2C/g, ",");
    const address = window.location.pathname + (query ? "?" + query : "");
    if (address !== window.location.pathname + window.location.search) {
      window.history.replaceState(null, "", address);
    }
  }

  [
    "match:updated",
    "region:opened",
    "drawer:closed",
    "city:opened",
    "city:closed",
    "basemap:changed",
    "compare:changed",
  ].forEach((name) => on(name, syncAddress));

  // ---------- Validate shared values ----------

  function readMonth(params) {
    if (!params.has("month")) return null;

    const month = Number(params.get("month"));

    return (
      Number.isInteger(month) &&
      month >= 1 &&
      month <= 12
    ) ? month : null;
  }

  function readThreshold(params) {
    if (!params.has("fit")) return NaN;

    const threshold = Number(params.get("fit"));

    return (
      Number.isFinite(threshold) &&
      threshold >= 0 &&
      threshold <= 100
    ) ? threshold : NaN;
  }

  function readFilters(params) {
    const filters = {};

    state.meta.filters.forEach((filter) => {
      const value = params.get(filter.name);

      if (["low", "medium", "high"].includes(value)) {
        filters[filter.name] = value;
      }
    });

    return filters;
  }

  function filtersMatch(first, second) {
    const firstKeys = Object.keys(first);
    const secondKeys = Object.keys(second);

    return (
      firstKeys.length === secondKeys.length &&
      firstKeys.every(
        (key) => first[key] === second[key]
      )
    );
  }

  // ---------- Restore travel preset ----------

  async function readPreset(params, filters) {
    const presetId = params.get("preset");

    if (!presetId) {
      return { presetId: null, filters };
    }

    try {
      const response = await fetch(
        "/api/presets/" +
        encodeURIComponent(presetId)
      );

      if (!response.ok) {
        return { presetId: null, filters };
      }

      const preset = await response.json();

      if (
        preset.id !== presetId ||
        !preset.filters ||
        typeof preset.filters !== "object"
      ) {
        return { presetId: null, filters };
      }

      // Support links containing only a preset ID.
      if (Object.keys(filters).length === 0) {
        return {
          presetId: preset.id,
          filters: { ...preset.filters },
        };
      }

      // A valid preset must match its filter configuration.
      // Conflicting links fall back to manual filtering.
      if (!filtersMatch(filters, preset.filters)) {
        return { presetId: null, filters };
      }

      return {
        presetId: preset.id,
        filters: { ...preset.filters },
      };

    } catch (error) {
      console.warn(
        "Could not restore travel preset:",
        error
      );

      return { presetId: null, filters };
    }
  }

  // ---------- Restore shared state ----------

  async function restore() {
    const params = new URLSearchParams(
      window.location.search
    );

    const filters = readFilters(params);
    const month = readMonth(params);
    const threshold = readThreshold(params);

    try {
      const restored = await readPreset(
        params,
        filters
      );

      if (
        Object.keys(restored.filters).length > 0 ||
        params.has("preset") ||
        params.has("month") ||
        params.has("fit") ||
        params.has("from") ||
        params.has("countries")
      ) {
        await ET.applyState({
          filters: restored.filters,
          presetId: restored.presetId,
          month,
          threshold,
          origin: (params.get("from") || "").toLowerCase(),
          maxKm: params.has("maxkm") ? Number(params.get("maxkm")) : NaN,
          countries: (params.get("countries") || "").toUpperCase().split(",").filter(Boolean),
        });
      }

      if (BASEMAPS.includes(params.get("map"))) {
        ET.setBasemap(params.get("map"));
      }

      if (params.has("compare")) {
        ET.setCompare(
          params.get("compare")
            .toUpperCase()
            .split(",")
        );
      }

      const city = params.get("city");

      const region = (
        params.get("region") || ""
      ).toUpperCase();

      if (city) {
        await ET.openCity(city.toLowerCase());
      } else if (state.names[region]) {
        await ET.selectRegion(region);
      }

      if (params.get("show") === "compare") {
        ET.openCompare();
      }

    } finally {
      restoring = false;
      syncAddress();
    }
  }

  on("ready", restore);

  // ---------- Copy link ----------

  const copyButton =
    document.getElementById("copy-link");

  const copyLabel = copyButton.textContent;

  let labelTimer = null;

  function flash(text) {
    copyButton.textContent = text;

    clearTimeout(labelTimer);

    labelTimer = setTimeout(() => {
      copyButton.textContent = copyLabel;
    }, 2500);
  }

  copyButton.addEventListener("click", async () => {
    syncAddress();

    try {
      await navigator.clipboard.writeText(
        window.location.href
      );

      flash("Link copied");

    } catch (error) {
      flash("Copy the address from the bar at the top");
    }
  });

})();
