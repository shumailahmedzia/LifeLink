// Shared by every app page: account switch, theme, alerts, search, toasts.
const $ = id => document.getElementById(id);
const make = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.textContent = text ?? "";   // textContent: no HTML injection
  return node;
};
function toast(text) { const t = make("div", "toast", text); $("toasts").append(t); fade(t); }
function fade(t) { setTimeout(() => t.remove(), 6000); }
document.querySelectorAll(".toast").forEach(fade);

// Test mode: switch between demo accounts
$("account")?.addEventListener("change", e => {
  if (e.target.value) location.href = "/as/" + e.target.value;
});
document.querySelectorAll("form[data-confirm]").forEach(f => f.addEventListener("submit", e => {
  if (!confirm(f.dataset.confirm)) e.preventDefault();
}));
$("theme")?.addEventListener("click", () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.theme = root.dataset.theme; } catch (e) {}
});

if ($("bell")) {
  const side = $("side"), menu = $("menu"), bell = $("bell"), panel = $("alerts");
  const toggleMenu = open => { side.classList.toggle("open", open); menu.setAttribute("aria-expanded", open); };
  const togglePanel = open => { panel.hidden = !open; bell.setAttribute("aria-expanded", open); };
  menu.addEventListener("click", () => toggleMenu(!side.classList.contains("open")));

  // Alerts: checked every 15 seconds; "seen" is remembered in this browser
  let live = {inbox: [], requests: []}, first = true, newest = 0;
  const key = () => "seen-" + live.user;
  const seen = () => { try { return +localStorage[key()] || 0; } catch (e) { return newest; } };
  function count() {
    const n = live.inbox.filter(m => m.id > seen()).length;
    $("unread").hidden = !n; $("unread").textContent = n;
    bell.setAttribute("aria-label", n ? `Alerts, ${n} new` : "Alerts");
  }
  async function refresh() {
    try {
      const reply = await fetch("/api/live");
      if (!reply.ok || reply.redirected) return;
      live = await reply.json();
    } catch (e) { return; }
    const top = live.inbox[0]?.id || 0;
    if (!first && top > newest) toast(live.inbox[0].message);
    newest = top; first = false; count();
    $("alert-list").replaceChildren(...(live.inbox.length ? live.inbox.map(m => {
      const row = make("div", "alert");
      row.append(make("small", "", `${m.channel} · ${m.when}`), make("p", "", m.message));
      return row;
    }) : [make("p", "empty", "No alerts yet.")]));
  }
  refresh(); setInterval(() => document.hidden || refresh(), 15000);
  bell.addEventListener("click", () => {
    togglePanel(panel.hidden);
    if (!panel.hidden) { try { localStorage[key()] = newest; } catch (e) {} count(); }
  });
  document.addEventListener("click", e => {
    if (!e.target.closest(".bell")) togglePanel(false);
    if (!e.target.closest("#side,#menu")) toggleMenu(false);
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") { togglePanel(false); toggleMenu(false); }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch(); }
  });

  // Search: pages plus this account's requests
  const box = $("search"), input = $("search-input"), results = $("search-results");
  const pages = [...side.querySelectorAll("a:not(.logo)")].map(a => ({text: a.textContent.trim(), kind: "Page", url: a.getAttribute("href")}));
  let picked = 0;
  function openSearch() { if (box.open) return; input.value = ""; list(); box.showModal(); input.focus(); }
  function list() {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    const all = pages.concat(live.requests.map(r => ({
      text: `#${r.id} ${r.group} in ${r.city}, ${r.hospital}`, kind: r.state, url: "/request/" + r.id})));
    const found = all.filter(x => words.every(w => (x.text + " " + x.kind).toLowerCase().includes(w))).slice(0, 12);
    picked = 0;
    results.replaceChildren(...(found.length ? found.map(x => {
      const a = make("a"); a.href = x.url;
      a.append(make("span", "", x.text), make("small", "", x.kind));
      return a;
    }) : [make("p", "empty", "Nothing found. Try a blood group such as A+ or a city.")]));
    mark();
  }
  function mark() { [...results.querySelectorAll("a")].forEach((a, i) => { a.classList.toggle("on", i === picked); if (i === picked) a.scrollIntoView({block: "nearest"}); }); }
  $("open-search").addEventListener("click", openSearch);
  input.addEventListener("input", list);
  input.addEventListener("keydown", e => {
    const links = results.querySelectorAll("a");
    if (e.key === "Enter") { e.preventDefault(); links[picked]?.click(); }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      picked = Math.max(0, Math.min(links.length - 1, picked + (e.key === "ArrowDown" ? 1 : -1))); mark();
    }
  });
  box.addEventListener("click", e => { if (e.target === box) box.close(); });
}
