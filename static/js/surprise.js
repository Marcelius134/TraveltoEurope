// EuropeTravel: the "Surprise me" button.
// Opens a random region among those lit for the current choices, or any region
// at all when nothing is chosen yet.
(function () {
  "use strict";

  const ET = window.ET;
  const { state } = ET;

  const button = document.getElementById("surprise");
  const label = button.textContent;
  let labelTimer = null;

  function flash(text) {
    button.textContent = text;
    clearTimeout(labelTimer);
    labelTimer = setTimeout(() => {
      button.textContent = label;
    }, 2500);
  }

  function candidates() {
    if (ET.hasFilters()) return state.ranked.filter((result) => ET.isMatch(result.id)).map((result) => result.id);
    return Object.keys(state.names).filter((id) => ET.layersById[id]);
  }

  button.addEventListener("click", () => {
    let ids = candidates();
    if (ids.length === 0) {
      flash("Nothing fits yet. Loosen a filter first");
      return;
    }
    // Don't "surprise" with the region that is already open.
    if (ids.length > 1) ids = ids.filter((id) => id !== state.selected);
    const pick = ids[Math.floor(Math.random() * ids.length)];
    ET.selectRegion(pick);
  });
})();
