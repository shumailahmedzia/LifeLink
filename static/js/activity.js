// Filters the request list in the page
const filters = document.getElementById("filters");
if (filters) {
  const rows = [...document.querySelectorAll("#requests tbody tr")];
  const text = document.getElementById("find-text"), urgency = document.getElementById("find-urgency");
  const chips = [...filters.querySelectorAll("[data-state]")];
  let state = "";
  function apply() {
    const words = text.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    rows.forEach(r => {
      const hay = r.dataset.text.toLowerCase();
      const ok = (!state || r.dataset.state === state)
        && (!urgency.value || r.dataset.urgency === urgency.value) && words.every(w => hay.includes(w));
      r.hidden = !ok; shown += ok;
    });
    chips.forEach(c => c.setAttribute("aria-pressed", c.dataset.state === state));
    document.getElementById("result").textContent = `Showing ${shown} of ${rows.length}`;
    document.getElementById("clear").hidden = !(state || urgency.value || words.length);
    document.getElementById("requests").hidden = !shown;
    document.getElementById("no-match").hidden = shown > 0;
  }
  chips.forEach(c => c.addEventListener("click", () => { state = c.dataset.state; apply(); }));
  text.addEventListener("input", apply);
  urgency.addEventListener("change", apply);
  document.getElementById("clear").addEventListener("click", () => {
    state = text.value = urgency.value = ""; apply(); text.focus();
  });
  filters.hidden = false;
  apply();
}
