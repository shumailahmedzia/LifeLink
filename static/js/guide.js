// Blood compatibility page. GUIDE is written into the page by guide.html.
let mode = GUIDE.mode;    // "give" (donate to) or "get" (receive from)
let chosen = GUIDE.mine;  // the chosen blood group
const all = Object.keys(GUIDE.compatible);

// GUIDE.compatible lists, for each patient group, the donor groups it can receive.
// For "give" we look the other way round: which patients list the chosen group?
function matchingGroups() {
  if (mode === "get") return GUIDE.compatible[chosen];
  return all.filter(patient => GUIDE.compatible[patient].includes(chosen));
}

function explore() {
  // Show which buttons are pressed
  document.querySelectorAll("[data-pick]").forEach(button =>
    button.setAttribute("aria-pressed", button.dataset.pick === chosen));
  document.querySelectorAll("[data-mode]").forEach(button =>
    button.setAttribute("aria-pressed", button.dataset.mode === mode));

  // Highlight the matching cells. Rows (p) are patients, columns (d) are donors.
  document.querySelectorAll(".matrix td").forEach(cell => {
    const group = mode === "get" ? cell.dataset.p : cell.dataset.d;
    cell.classList.toggle("hit", cell.classList.contains("yes") && group === chosen);
  });

  // The answer as a sentence
  const groups = matchingGroups();
  const names = groups.length === all.length
    ? "every blood group"
    : new Intl.ListFormat("en").format(groups);  // "A+, B+, and O+"
  const verb = mode === "give" ? "give to" : "receive from";
  document.getElementById("answer").textContent = `${chosen} can ${verb} ${names}.`;
}

// One listener for all the buttons: each one sets either the mode or the group
document.querySelector(".explorer").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  mode = button.dataset.mode || mode;
  chosen = button.dataset.pick || chosen;
  explore();
});
explore();
