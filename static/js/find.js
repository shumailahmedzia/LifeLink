// Find donors: the wheel, filters and list all draw from one state object.
const state = {group: "A+", city: "", name: ""};
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const listed = names => new Intl.ListFormat("en", {type: "conjunction"}).format(names);
const canGive = () => FIND.compatible[state.group];
const matching = () => FIND.donors.filter(d => canGive().includes(d.group));

/* ---- donor list ---- */
function card(d) {
  const box = make("div", "donor"), bag = make("span", "blood large", d.group), info = make("div", "grow");
  info.append(make("strong", "", d.name), make("small", "", `${d.city} · ${plural(d.donations, "donation")}`));
  if (d.group === state.group) info.append(make("span", "exact", "Exact match"));
  box.append(bag, info);
  if (FIND.hospital) {
    const ask = make("a", "btn small", "Request");
    ask.href = `/new?group=${encodeURIComponent(state.group)}&city=${encodeURIComponent(state.city || d.city)}`;
    ask.setAttribute("aria-label", `Request ${state.group} blood in ${state.city || d.city}`);
    box.append(ask);
  }
  return box;
}

function explainEmpty(people) {
  const here = people.filter(d => !state.city || d.city === state.city);
  const elsewhere = [...new Set(people.map(d => d.city))];
  let title, help, label, action;
  if (state.name && here.length) {
    title = `No donor called "${state.name}"`;
    help = `${plural(here.length, "donor")} can help ${state.city ? "in " + state.city : "overall"} without the name search.`;
    label = "Clear name"; action = () => { state.name = ""; };
  } else if (elsewhere.length) {
    title = `Nobody in ${state.city} can give to ${state.group} right now`;
    help = `Ready donors are in ${listed(elsewhere)}.`;
    label = "Show all cities"; action = () => { state.city = ""; state.name = ""; };
  } else {
    title = `No ready donor for ${state.group}`;
    help = `Only ${listed(canGive())} can give to ${state.group}, and nobody with those groups is ready today.`;
  }
  $("none-title").textContent = title;
  $("none-help").textContent = help;
  $("none-action").hidden = !label;
  $("none-action").textContent = label || "";
  $("none-action").onclick = () => { action(); update(); $("city").focus(); };
}

function update() {
  const people = matching(), word = state.name.trim().toLowerCase();
  document.querySelectorAll(".wheel button").forEach(b => {
    b.classList.toggle("on", canGive().includes(b.dataset.g));
    b.classList.toggle("picked", b.dataset.g === state.group);
    b.setAttribute("aria-pressed", b.dataset.g === state.group);
  });
  $("hub").textContent = state.group;
  $("givers").textContent = `${listed(canGive())} can give to ${state.group}`;

  const found = people
    .filter(d => (!state.city || d.city === state.city) && d.name.toLowerCase().includes(word))
    .sort((a, b) => (b.group === state.group) - (a.group === state.group)
      || a.name.localeCompare(b.name, "en", {numeric: true}));
  $("list").replaceChildren(...found.map(card));
  const where = state.city ? ` in ${state.city}` : "";
  $("count").textContent = `${plural(found.length, "donor")} for ${state.group}${where}`;
  $("none").hidden = found.length > 0;
  if (!found.length) explainEmpty(people);
  $("clear").hidden = !state.city && !state.name;
  if ($("name").value !== state.name) $("name").value = state.name;
  $("city").value = state.city;
}

document.querySelector(".wheel").addEventListener("click", e => {
  if (e.target.dataset.g) { state.group = e.target.dataset.g; update(); }
});
$("city").addEventListener("change", e => { state.city = e.target.value; update(); });
$("name").addEventListener("input", e => { state.name = e.target.value; update(); });
$("clear").addEventListener("click", () => { state.city = state.name = ""; update(); $("name").focus(); });
update();
