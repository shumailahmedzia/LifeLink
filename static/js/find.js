// Find donors page. FIND (the donors) is written into the page by find.html.
// The choices are kept in "state". Every change edits state and calls update(),
// which draws the wheel, the filters and the list again.
const state = {group: "A+", city: "", name: ""};

// ---------- Helpers ----------

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
// ["A+", "B+", "O+"] becomes "A+, B+, and O+"
const listed = names => new Intl.ListFormat(document.documentElement.lang, {type: "conjunction"}).format(names);
// The donor groups that can give to the chosen patient group, in the usual order
const canGive = () => FIND.groups.filter(group => FIND.compatible[state.group].includes(group));

// ---------- The donor list ----------

function card(donor) {
  const box = make("div", "donor");
  const info = make("div", "grow");
  info.append(make("strong", "", donor.name),
              make("small", "", `${donor.city} · ${plural(donor.donations, "donation")}`));
  if (donor.group === state.group) info.append(make("span", "exact", "Exact match"));
  if (!donor.ready) {
    box.classList.add("resting");
    info.append(make("span", "why", donor.reason));
  }
  box.append(make("span", "blood large", donor.group), info);

  // Verified hospitals also get a button that opens the request form, filled in
  if (FIND.hospital && donor.ready) {
    const city = state.city || donor.city;
    const button = make("a", "btn small", "Request");
    button.href = `/new?group=${encodeURIComponent(state.group)}&city=${encodeURIComponent(city)}`;
    button.setAttribute("aria-label", `Request ${state.group} blood in ${city}`);
    box.append(button);
  }
  return box;
}

// When the list is empty, say why and offer a button that helps
function explainEmpty(people) {
  const here = people.filter(donor => !state.city || donor.city === state.city);
  const cities = [...new Set(people.map(donor => donor.city))];  // each city once
  let title, help, label, action;

  if (state.name && here.length) {
    // The name search is the problem
    title = `No donor called "${state.name}"`;
    help = `${plural(here.length, "donor")} can help ${state.city ? "in " + state.city : "overall"} without the name search.`;
    label = "Clear name";
    action = () => { state.name = ""; };
  } else if (cities.length) {
    // The city is the problem
    title = `Nobody in ${state.city} can give to ${state.group} right now`;
    help = `Ready donors are in ${listed(cities)}.`;
    label = "Show all cities";
    action = () => { state.city = ""; state.name = ""; };
  } else {
    // Nobody can help, so there is no button
    title = `No ready donor for ${state.group}`;
    help = `Only ${listed(canGive())} can give to ${state.group}, and nobody with those groups is ready today.`;
  }

  $("none-title").textContent = title;
  $("none-help").textContent = help;
  $("none-action").hidden = !label;
  $("none-action").textContent = label || "";
  $("none-action").onclick = () => {
    action();
    update();
    $("city").focus();
  };
}

// ---------- Drawing the page ----------

function drawWheel() {
  document.querySelectorAll(".wheel button").forEach(button => {
    const group = button.dataset.g;
    button.classList.toggle("on", canGive().includes(group));
    button.classList.toggle("picked", group === state.group);
    button.setAttribute("aria-pressed", group === state.group);
  });
  $("hub").textContent = state.group;
  $("givers").textContent = `${listed(canGive())} can give to ${state.group}`;
}

function update() {
  drawWheel();

  const people = FIND.donors.filter(donor => canGive().includes(donor.group));
  const word = state.name.trim().toLowerCase();
  const found = people.filter(donor =>
    (!state.city || donor.city === state.city) && donor.name.toLowerCase().includes(word));
  // Donors who can give today first, then exact matches, then by name.
  // "numeric" puts Donor 2 before Donor 10.
  found.sort((a, b) => b.ready - a.ready
    || (b.group === state.group) - (a.group === state.group)
    || a.name.localeCompare(b.name, "en", {numeric: true}));

  $("list").replaceChildren(...found.map(card));
  const where = state.city ? ` in ${state.city}` : "";
  const readyCount = found.filter(donor => donor.ready).length;
  const resting = found.length - readyCount;
  $("count").textContent = `${plural(readyCount, "donor")} ready for ${state.group}${where}`;
  $("resting").hidden = !resting;
  $("resting").textContent = `${plural(resting, "donor")} cannot donate today. The reason is shown on each card.`;
  $("none").hidden = found.length > 0;
  if (!found.length) explainEmpty(people.filter(donor => donor.ready));

  // Keep the filter fields the same as the state
  $("clear").hidden = !state.city && !state.name;
  if ($("name").value !== state.name) $("name").value = state.name;
  $("city").value = state.city;
}

// ---------- What the visitor can do ----------

document.querySelector(".wheel").addEventListener("click", event => {
  if (event.target.dataset.g) {
    state.group = event.target.dataset.g;
    update();
  }
});
$("city").addEventListener("change", event => {
  state.city = event.target.value;
  update();
});
$("name").addEventListener("input", event => {
  state.name = event.target.value;
  update();
});
$("clear").addEventListener("click", () => {
  state.city = "";
  state.name = "";
  update();
  $("name").focus();
});
update();
