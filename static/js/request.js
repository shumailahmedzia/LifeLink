// New request: live preview of the donors who would be alerted. Nothing is saved.
const form = $("request"), units = $("units"), SHOWN = 6;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const value = name => new FormData(form).get(name);

document.querySelectorAll("[data-step]").forEach(b => b.addEventListener("click", () => {
  units.value = Math.min(10, Math.max(1, (+units.value || 0) + +b.dataset.step));
}));

function advise() {
  if (value("strategy") === "city") return "This option only looks in the request city. Choose another option under More options to reach further.";
  if (value("urgency") === "Normal") return "Normal requests reach 200 km. If the need is urgent, Critical reaches 1,500 km.";
  return "Nobody eligible is within reach. You can still post, but no donor will be notified.";
}

let turn = 0, timer;
function show(data) {
  $("reach").textContent = data.count;
  $("reach-text").textContent = data.count === 1 ? "donor will be notified" : "donors will be notified";
  $("peek").textContent = `${plural(data.count, "donor")} will be notified. See who`;
  $("advice").hidden = data.count > 0;
  $("advice").textContent = data.count ? "" : advise();
  $("people").replaceChildren(...data.donors.slice(0, SHOWN).map(d => {
    const row = make("li"), who = make("span", "grow", d.name);
    who.append(make("small", "", `${d.city}, ${d.km ? d.km + " km away" : "same city"}`));
    row.append(make("span", "blood", d.group), who);
    return row;
  }));
  $("more").hidden = data.count <= SHOWN;
  $("more").textContent = `and ${data.count - SHOWN} more`;
  const reasons = Object.entries(data.rejected);
  $("skipped").hidden = !reasons.length;
  $("reasons").replaceChildren(...reasons.map(([why, n]) => make("li", "", `${why}: ${plural(n, "donor")}`)));
}

async function preview() {
  const mine = ++turn;   // a slower, older reply must not replace a newer one
  try {
    const reply = await fetch("/api/preview?" + new URLSearchParams({
      group: value("blood_group"), city: value("city"), urgency: value("urgency"), strategy: value("strategy")}));
    if (!reply.ok || reply.redirected) throw new Error(reply.status);
    const data = await reply.json();
    if (mine !== turn) return;
    show(data);
  } catch (e) {
    if (mine !== turn) return;
    show({count: 0, donors: [], rejected: {}});
    $("reach").textContent = "–";
    $("reach-text").textContent = $("peek").textContent = "Preview unavailable";
    $("advice").textContent = "The donor check didn't load. Your request can still be posted.";
    $("retry").hidden = false;
  }
  $("result").setAttribute("aria-busy", "false");
}

function changed() {
  turn++;   // whatever is in flight is now out of date
  $("result").setAttribute("aria-busy", "true");
  $("retry").hidden = true;
  clearTimeout(timer);
  timer = setTimeout(preview, 200);
}
form.addEventListener("change", e => e.target === units || changed());
$("retry").addEventListener("click", changed);
form.addEventListener("submit", () => { $("post").disabled = true; });   // no double posting
addEventListener("pageshow", e => { if (e.persisted) { $("post").disabled = false; changed(); } });
changed();
