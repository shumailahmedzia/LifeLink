// Blood compatibility page. GUIDE is written into the page by guide.html.
let side = GUIDE.side;    // "donor" (a column of the table) or "patient" (a row)
let chosen = GUIDE.mine;  // the chosen blood group

function explore() {
  // Show which name is pressed
  document.querySelectorAll(".matrix button").forEach(button =>
    button.setAttribute("aria-pressed", button.dataset.side === side && button.dataset.group === chosen));

  // Highlight the ticks in its column or row, and collect the groups on the other side
  const other = side === "donor" ? "patient" : "donor";
  const matches = [];
  document.querySelectorAll(".matrix td").forEach(cell => {
    const hit = cell.classList.contains("yes") && cell.dataset[side] === chosen;
    cell.classList.toggle("hit", hit);
    if (hit) matches.push(cell.dataset[other]);
  });

  // The same answer as a sentence, for screen readers
  const names = matches.length === GUIDE.groups.length
    ? "every blood group"
    : new Intl.ListFormat(document.documentElement.lang).format(matches);  // "A+, B+, and O+"
  const verb = side === "donor" ? "give to" : "receive from";
  document.getElementById("answer").textContent = `${chosen} can ${verb} ${names}.`;
}

// One listener for all the names
document.querySelector(".matrix").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  side = button.dataset.side;
  chosen = button.dataset.group;
  explore();
});
explore();
