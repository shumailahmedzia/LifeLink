// Requests page: filters the table that is already on the page.
// Every row carries data-state, data-urgency and data-text for this.
const filters = document.getElementById("filters");

if (filters) {  // missing when there are no requests
  const rows = [...document.querySelectorAll("#requests tbody tr")];
  const chips = [...filters.querySelectorAll("[data-state]")];
  const text = document.getElementById("find-text");
  const urgency = document.getElementById("find-urgency");
  const clear = document.getElementById("clear");
  let state = "";  // the chosen status. Empty means all.

  function apply() {
    const words = text.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    rows.forEach(row => {
      const rowText = row.dataset.text.toLowerCase();
      const matches = (!state || row.dataset.state === state)
        && (!urgency.value || row.dataset.urgency === urgency.value)
        && words.every(word => rowText.includes(word));
      row.hidden = !matches;
      if (matches) shown++;
    });
    chips.forEach(chip => chip.setAttribute("aria-pressed", chip.dataset.state === state));

    const filtering = state || urgency.value || words.length;
    clear.hidden = !filtering;
    document.getElementById("result").textContent = `Showing ${shown} of ${rows.length}`;
    document.getElementById("requests").hidden = shown === 0;
    document.getElementById("no-match").hidden = shown > 0;
  }

  chips.forEach(chip => chip.addEventListener("click", () => {
    state = chip.dataset.state;
    apply();
  }));
  text.addEventListener("input", apply);
  urgency.addEventListener("change", apply);
  clear.addEventListener("click", () => {
    state = "";
    text.value = "";
    urgency.value = "";
    apply();
    text.focus();
  });

  filters.hidden = false;  // the filters need JavaScript, so they start hidden
  apply();
}
