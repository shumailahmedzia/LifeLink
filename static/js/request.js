// New request page: shows which donors would be alerted while the form is filled in.
// Nothing is saved until the form is submitted.
const form = $("request"), units = $("units");
const SHOWN = 6;  // how many donors to list by name
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const value = name => new FormData(form).get(name);  // the current value of a field

// ---------- The + and - buttons for units ----------

document.querySelectorAll("[data-step]").forEach(button => {
  button.addEventListener("click", () => {
    const next = (+units.value || 0) + +button.dataset.step;
    units.value = Math.min(10, Math.max(1, next));  // stay between 1 and 10
  });
});

// ---------- Choosing the hospital ----------

// Your own hospital can alert donors at once. Another hospital has to confirm first,
// so it needs the patient's name, and its own city is used.
function placeChosen() {
  const place = $("hospital").selectedOptions[0];
  const mine = "mine" in place.dataset;
  const exact = "exact" in place.dataset;
  $("place-map").href = place.dataset.map;
  $("place-map").hidden = false;
  $("place-note").textContent = mine
    ? (exact ? "Exact location saved" : "Exact location not saved yet")
    : "This hospital must confirm first. Donors are alerted after that.";
  if ($("pin-box")) $("pin-box").hidden = !mine;
  $("pin-note").textContent = "";
  $("city-field").hidden = !mine;
  $("patient-field").hidden = mine;
  $("patient").required = !mine;
  $("extra").hidden = !mine;
  if (!mine) {
    $("city").value = place.dataset.city;
    form.querySelector('[name=strategy][value=urgency]').checked = true;  // what confirming uses
  }
  $("post").textContent = mine ? "Submit request" : "Send to hospital";
}
$("hospital").addEventListener("change", () => {
  $("city").value = $("hospital").selectedOptions[0].dataset.city;
  placeChosen();
});
placeChosen();

// ---------- Showing the result ----------

// A tip for when no donor was found
function advise() {
  if (value("strategy") === "city") return "This option only looks in the request city. Choose another option under More options to reach further.";
  if (value("urgency") === "Normal") return "Normal requests reach 200 km. If the need is urgent, Critical reaches 1,500 km.";
  return "Nobody eligible is within reach. You can still post, but no donor will be notified.";
}

function donorRow(donor) {
  const distance = donor.km ? donor.km + " km away" : "same city";
  const who = make("span", "grow", donor.name);
  who.append(make("small", "", `${donor.city}, ${distance}`));
  const row = make("li");
  row.append(make("span", "blood", donor.group), who);
  return row;
}

function show(data) {
  $("reach").textContent = data.count;
  $("reach-text").textContent = data.count === 1 ? "donor will be notified" : "donors will be notified";
  $("peek").textContent = `${plural(data.count, "donor")} will be notified. See who`;
  $("advice").hidden = data.count > 0;
  $("advice").textContent = data.count ? "" : advise();

  $("people").replaceChildren(...data.donors.slice(0, SHOWN).map(donorRow));
  $("more").hidden = data.count <= SHOWN;
  $("more").textContent = `and ${data.count - SHOWN} more`;

  // Why some compatible donors are left out
  const reasons = Object.entries(data.rejected);
  $("skipped").hidden = !reasons.length;
  $("reasons").replaceChildren(...reasons.map(([why, n]) =>
    make("li", "", `${why}: ${plural(n, "donor")}`)));
}

function showError() {
  show({count: 0, donors: [], rejected: {}});
  $("reach").textContent = "–";
  $("reach-text").textContent = "Preview unavailable";
  $("peek").textContent = "Preview unavailable";
  $("advice").textContent = "The donor check didn't load. Your request can still be posted.";
  $("retry").hidden = false;
}

// ---------- Asking the server ----------

// Answers can arrive in the wrong order. Each change gets a number, and an
// answer is ignored when its number is no longer the latest.
let turn = 0;
let timer;

async function preview() {
  const mine = ++turn;
  try {
    const reply = await fetch("/api/preview?" + new URLSearchParams({
      group: value("blood_group"),
      city: value("city"),
      urgency: value("urgency"),
      strategy: value("strategy")}));
    if (!reply.ok || reply.redirected) throw new Error(reply.status);
    const data = await reply.json();
    if (mine !== turn) return;
    show(data);
  } catch (error) {
    if (mine !== turn) return;
    showError();
  }
  $("result").setAttribute("aria-busy", "false");
}

function changed() {
  turn++;  // whatever is on its way is now out of date
  $("result").setAttribute("aria-busy", "true");
  $("retry").hidden = true;
  // Wait a moment, so several quick changes cause only one check
  clearTimeout(timer);
  timer = setTimeout(preview, 200);
}

// ---------- What the visitor can do ----------

form.addEventListener("change", event => {
  if (event.target !== units) changed();  // units do not affect who is alerted
});
$("retry").addEventListener("click", changed);
form.addEventListener("submit", () => {
  $("post").disabled = true;  // a double click must not post twice
});
// Coming back with the Back button shows the old page, so make it usable again
addEventListener("pageshow", event => {
  if (event.persisted) {
    $("post").disabled = false;
    placeChosen();
    changed();
  }
});
changed();
