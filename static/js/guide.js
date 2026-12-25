// Compatibility explorer
let mode = "give", chosen = GUIDE.mine;
const all = Object.keys(GUIDE.compatible);
function explore() {
  const hits = mode === "get" ? GUIDE.compatible[chosen]
    : all.filter(p => GUIDE.compatible[p].includes(chosen));
  document.querySelectorAll("[data-pick]").forEach(b => b.setAttribute("aria-pressed", b.dataset.pick === chosen));
  document.querySelectorAll("[data-mode]").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === mode));
  document.querySelectorAll(".matrix td").forEach(td => td.classList.toggle("hit",
    td.classList.contains("yes") && (mode === "get" ? td.dataset.p : td.dataset.d) === chosen));
  const names = hits.length === all.length ? "every blood group" : new Intl.ListFormat("en").format(hits);
  document.getElementById("answer").textContent =
    `${chosen} can ${mode === "give" ? "give to" : "receive from"} ${names}.`;
}
document.querySelector(".explorer").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  mode = b.dataset.mode || mode; chosen = b.dataset.pick || chosen;
  explore();
});
explore();

// "Can I donate?" demo check: nothing is saved or sent
const form = document.getElementById("check"), verdict = document.getElementById("verdict");
const now = new Date(), today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
form.last.max = iso(today);
form.addEventListener("submit", e => {
  e.preventDefault();
  const reasons = [];
  if (form.age.value === "no") reasons.push("Donors usually need to be at least 18.");
  if (form.well.value === "no") reasons.push("Wait until you feel well again.");
  if (form.free.value === "no") reasons.push("Mark yourself as not available until you can travel.");
  if (form.last.value) {
    const next = new Date(form.last.value + "T00:00");
    next.setDate(next.getDate() + GUIDE.gap);
    if (next > today) reasons.push(`LifeLink waits ${GUIDE.gap} days between donations. Your next date is ${next.toLocaleDateString("en-GB", {day: "numeric", month: "long", year: "numeric"})}.`);
  }
  verdict.className = reasons.length ? "" : "ok";
  verdict.replaceChildren(make("strong", "", reasons.length ? "Not currently eligible" : "No issues found"),
    ...(reasons.length ? reasons : ["Medical staff make the final decision."]).map(r => make("p", "", r)));
  verdict.hidden = false;
});
form.addEventListener("input", () => verdict.hidden = true);
