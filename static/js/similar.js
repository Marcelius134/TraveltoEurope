// EuropeTravel: "Regions like this" in the region card.
// Lists the regions whose climate, coast, nature, history and crowds are closest
// to the open region's, so a traveller who likes one place can find others.
(function () {
  "use strict";

  const ET = window.ET;
  const { state, on, h, api } = ET;

  function list(entries) {
    return h(
      "ul",
      { class: "similar-list" },
      entries.map((entry) =>
        h(
          "li",
          {},
          h(
            "button",
            { type: "button", onclick: () => ET.selectRegion(entry.id) },
            h(
              "span",
              { class: "similar-list__name" },
              entry.name,
              // A small gold dot when the region is also lit for the current filters.
              ET.hasFilters() && ET.isMatch(entry.id) && h("span", { class: "similar-list__lit", title: "Fits your filters" }),
              h("small", {}, entry.country_name)
            ),
            h("span", { class: "similar-list__score" }, entry.similarity + "% alike")
          )
        )
      )
    );
  }

  const TOPIC_ORDER = ["climate", "coast", "nature", "historic feel", "crowds"];

  function topics(entries) {
    const seen = TOPIC_ORDER.filter((topic) => entries.some((entry) => entry.compared_on.includes(topic)));
    if (seen.length === 1) return seen[0];
    return seen.slice(0, -1).join(", ") + " and " + seen[seen.length - 1];
  }

  async function fill(section, regionId) {
    let data;
    try {
      data = await api("/api/regions/" + regionId + "/similar");
    } catch (error) {
      section.replaceChildren(h("h3", {}, "Regions like this"), h("p", { class: "fineprint" }, "Couldn't find similar regions. " + error.message));
      return;
    }
    // The traveller may have opened another region while this one was loading.
    if (state.selected !== regionId || !section.isConnected) return;
    if (data.similar.length === 0) {
      section.remove();
      return;
    }
    section.replaceChildren(
      h("h3", {}, "Regions like this"),
      list(data.similar),
      h("p", { class: "fineprint" }, "Compared on " + topics(data.similar) + ", where both regions have the figure.")
    );
  }

  on("region:render", ({ region, body }) => {
    const section = h(
      "section",
      { "data-section": "similar" },
      h("h3", {}, "Regions like this"),
      h("p", { class: "fineprint" }, "Looking for similar regions…")
    );
    const glance = body.findIndex((node) => node.dataset && node.dataset.section === "glance");
    body.splice(glance + 1, 0, section);
    // The section joins the page when the drawer opens, just after this event.
    setTimeout(() => fill(section, region.id), 0);
  });
})();
