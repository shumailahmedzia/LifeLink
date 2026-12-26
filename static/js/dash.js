// Dashboards and reports: first-time steps, printing and chart tooltips

// ---------- Steps for first-time users: once closed they stay closed ----------

document.querySelectorAll("[data-how]").forEach(box => {
  const key = "how-" + box.dataset.how;
  try { box.hidden = !!localStorage[key]; } catch (error) {}
  box.querySelector("button").addEventListener("click", () => {
    box.hidden = true;
    try { localStorage[key] = 1; } catch (error) {}
  });
});

// Only the Reports page has this button
document.getElementById("print")?.addEventListener("click", () => print());

// ---------- Bars: one shared tooltip for mouse and keyboard ----------

const hint = make("div", "hint");
hint.hidden = true;
document.body.append(hint);

document.querySelectorAll("[data-tip]").forEach(mark => {
  function show() {
    hint.textContent = mark.dataset.tip;
    hint.hidden = false;
    // Centre it above the bar, but keep it 8px inside the window
    const bar = mark.getBoundingClientRect();
    const width = hint.offsetWidth;
    const left = bar.left + bar.width / 2 - width / 2;
    const top = bar.top - hint.offsetHeight - 6;
    hint.style.left = Math.max(8, Math.min(innerWidth - width - 8, left)) + "px";
    hint.style.top = Math.max(8, top) + "px";
  }
  function hide() {
    hint.hidden = true;
  }
  mark.addEventListener("pointerenter", show);
  mark.addEventListener("pointerleave", hide);
  mark.addEventListener("focus", show);
  mark.addEventListener("blur", hide);
});

// ---------- Requests per day: mouse, or the arrow keys ----------

document.querySelectorAll("[data-chart]").forEach(chart => {
  const slots = [...chart.querySelectorAll(".slot")];  // one slot for each day
  const tip = chart.querySelector(".tip");
  let at = slots.length - 1;  // the current day. It starts at today.

  function show(i) {
    at = Math.max(0, Math.min(slots.length - 1, i));  // stay inside the chart
    const slot = slots[at];
    const count = +slot.dataset.count;
    slots.forEach(other => other.classList.toggle("on", other === slot));
    tip.querySelector("b").textContent = `${count} request${count === 1 ? "" : "s"}`;
    tip.querySelector("span").textContent = slot.dataset.label;
    tip.hidden = false;

    // Centre the tooltip on the day without leaving the chart
    const chartBox = chart.getBoundingClientRect();
    const slotBox = slot.getBoundingClientRect();
    const half = tip.offsetWidth / 2;
    const middle = slotBox.left + slotBox.width / 2 - chartBox.left;
    tip.style.left = Math.max(half, Math.min(chartBox.width - half, middle)) + "px";
  }
  function hide() {
    tip.hidden = true;
    slots.forEach(slot => slot.classList.remove("on"));
  }

  slots.forEach((slot, i) => slot.addEventListener("pointerenter", () => show(i)));
  chart.addEventListener("pointerleave", hide);
  chart.addEventListener("focus", () => show(at));
  chart.addEventListener("blur", hide);
  chart.addEventListener("keydown", event => {
    const target = {
      ArrowLeft: at - 1,
      ArrowRight: at + 1,
      Home: 0,
      End: slots.length - 1,
    }[event.key];
    if (target !== undefined) {
      event.preventDefault();
      show(target);
    }
    if (event.key === "Escape") hide();
  });
});
