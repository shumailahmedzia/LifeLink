// "Can I donate?" page: checks the answers in the browser. Nothing is saved or sent.
const form = document.getElementById("check"), verdict = document.getElementById("verdict");
const gap = +form.dataset.gap;  // days to wait between donations
const now = new Date();
const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());  // midnight

// A date as 2026-01-31, the format a date field uses
function isoDate(date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");  // months start at 0
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}
form.last.max = isoDate(today);  // the last donation cannot be in the future

// Every reason why this person should not donate yet
function findReasons() {
  const reasons = [];
  if (form.age.value === "no") reasons.push("Donors usually need to be at least 18.");
  if (form.weight.value === "no") reasons.push("Donors usually need to weigh at least 50 kg.");
  if (form.well.value === "no") reasons.push("Wait until you feel well again.");
  if (form.free.value === "no") reasons.push("Turn your alerts off until you can travel.");
  if (form.last.value) {
    const next = new Date(form.last.value + "T00:00");
    next.setDate(next.getDate() + gap);
    if (next > today) {
      const nextText = next.toLocaleDateString("en-GB", {day: "numeric", month: "long", year: "numeric"});
      reasons.push(`LifeLink waits ${gap} days between donations. Your next date is ${nextText}.`);
    }
  }
  return reasons;
}

form.addEventListener("submit", event => {
  event.preventDefault();  // stay on this page
  const reasons = findReasons();
  const canDonate = reasons.length === 0;
  const title = canDonate ? "Yes, you can probably donate" : "Not yet";
  const lines = canDonate ? ["Medical staff make the final decision."] : reasons;
  verdict.className = canDonate ? "ok" : "";
  verdict.replaceChildren(make("strong", "", title), ...lines.map(line => make("p", "", line)));
  verdict.hidden = false;
});

// Changing an answer hides the old result
form.addEventListener("input", () => { verdict.hidden = true; });
