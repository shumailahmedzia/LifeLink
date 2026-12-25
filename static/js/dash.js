// Requests per day: the same tooltip for pointer and arrow keys
document.querySelectorAll("[data-chart]").forEach(chart => {
  const slots = [...chart.querySelectorAll(".slot")], tip = chart.querySelector(".tip");
  let at = slots.length - 1;
  function show(i) {
    at = Math.max(0, Math.min(slots.length - 1, i));
    const slot = slots[at], n = +slot.dataset.count;
    slots.forEach(s => s.classList.toggle("on", s === slot));
    tip.querySelector("b").textContent = `${n} request${n === 1 ? "" : "s"}`;
    tip.querySelector("span").textContent = slot.dataset.label;
    tip.hidden = false;
    const box = chart.getBoundingClientRect(), s = slot.getBoundingClientRect(), half = tip.offsetWidth / 2;
    tip.style.left = Math.max(half, Math.min(box.width - half, s.left + s.width / 2 - box.left)) + "px";
  }
  function hide() { tip.hidden = true; slots.forEach(s => s.classList.remove("on")); }
  slots.forEach((slot, i) => slot.addEventListener("pointerenter", () => show(i)));
  chart.addEventListener("pointerleave", hide);
  chart.addEventListener("focus", () => show(at));
  chart.addEventListener("blur", hide);
  chart.addEventListener("keydown", e => {
    const step = {ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: slots.length - 1}[e.key];
    if (step !== undefined) { e.preventDefault(); show(step); }
    if (e.key === "Escape") hide();
  });
});
