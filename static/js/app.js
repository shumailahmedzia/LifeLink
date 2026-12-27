// Shared by every app page: helpers, account switch, theme, alerts and search.
// It loads first, so the other scripts can use $, make and toast.

// ---------- Small helpers ----------

// Finds an element by its id
const $ = id => document.getElementById(id);

// Creates an element. textContent is used, never innerHTML, so a name that
// contains HTML is shown as plain text and cannot run as code.
const make = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.textContent = text ?? "";
  return node;
};

// Shows a short message in the corner for 6 seconds. With a url it is a link.
function toast(text, url) {
  const box = make(url ? "a" : "div", "toast", text);
  if (url) box.href = url;
  $("toasts").append(box);
  fade(box);
}
function fade(box) {
  setTimeout(() => box.remove(), 6000);
}
// Messages that came with the page disappear too
document.querySelectorAll(".toast").forEach(fade);

// ---------- Header and forms ----------

// Test mode: switch between demo accounts
$("account")?.addEventListener("change", event => {
  if (event.target.value) location.href = "/as/" + event.target.value;
});

// Forms with data-confirm ask "are you sure?" first
document.querySelectorAll("form[data-confirm]").forEach(form => {
  form.addEventListener("submit", event => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});

// Light or dark. try/catch is needed because some browsers block localStorage.
$("theme")?.addEventListener("click", () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.theme = root.dataset.theme; } catch (error) {}
});

// The bar at the top hides on the way down and comes back after a little scrolling up
const topBar = document.querySelector(".topbar");
if (topBar) {
  const listOpen = () => $("alerts") && !$("alerts").hidden;  // the alerts hang under the bar
  const hideBar = away => document.body.classList.toggle("bar-away", away && !listOpen());
  let last = scrollY;
  addEventListener("scroll", () => {
    const nearTop = scrollY <= topBar.offsetHeight;
    if (!nearTop && Math.abs(scrollY - last) < 8) return;  // ignore tiny movements
    hideBar(!nearTop && scrollY > last);
    last = scrollY;
  }, {passive: true});
  topBar.addEventListener("focusin", () => hideBar(false));  // reached with the Tab key
}

// ---------- Only for pages with an account: menu, alerts and search ----------

if ($("bell")) {
  const side = $("side"), menu = $("menu"), bell = $("bell"), panel = $("alerts");

  function toggleMenu(open) {
    side.classList.toggle("open", open);
    menu.setAttribute("aria-expanded", open);
  }
  function togglePanel(open) {
    panel.hidden = !open;
    bell.setAttribute("aria-expanded", open);
  }
  menu.addEventListener("click", () => toggleMenu(!side.classList.contains("open")));

  // ----- Alerts: checked every 15 seconds -----

  let live = {inbox: [], requests: []};  // the latest answer from the server
  let first = true;                      // the first check must not show a toast
  let newest = 0;                        // id of the newest alert

  // The last alert this user has seen is remembered in this browser
  const seenKey = () => "seen-" + live.user;
  function lastSeen() {
    try { return +localStorage[seenKey()] || 0; } catch (error) { return newest; }
  }

  // The notification bar: the newest alert in words, and how many are new
  function showUnread() {
    const unread = live.inbox.filter(message => message.id > lastSeen()).length;
    const text = unread ? live.inbox[0].message : "No new alerts";
    $("latest").textContent = text;
    $("unread").hidden = unread === 0;
    $("unread").textContent = unread;
    bell.classList.toggle("new", unread > 0);
    bell.setAttribute("aria-label", unread ? `Alerts, ${unread} new. ${text}` : text);
  }

  // The server knows which request an alert is about, and opens it
  const alertUrl = message => "/alert/" + message.id;

  function alertRow(message) {
    const row = make("a", "alert");
    row.href = alertUrl(message);
    row.append(make("small", "", message.when),
               make("p", "", message.message));
    return row;
  }

  async function refresh() {
    try {
      const reply = await fetch("/api/live");
      if (!reply.ok || reply.redirected) return;
      live = await reply.json();
    } catch (error) {
      return;  // no connection: try again at the next check
    }
    const top = live.inbox[0]?.id || 0;
    // The bar shows a new alert. Only when its text is out of sight, a message pops up too.
    const barHidden = document.body.classList.contains("bar-away") || !$("latest").offsetParent;
    if (!first && top > newest && barHidden) toast(live.inbox[0].message, alertUrl(live.inbox[0]));
    newest = top;
    first = false;
    showUnread();
    const rows = live.inbox.length
      ? live.inbox.map(alertRow)
      : [make("p", "empty", "No alerts yet.")];
    $("alert-list").replaceChildren(...rows);
  }
  refresh();
  setInterval(() => {
    if (!document.hidden) refresh();  // do not check while the tab is in the background
  }, 15000);

  bell.addEventListener("click", () => {
    togglePanel(panel.hidden);
    if (!panel.hidden) {
      // Opening the panel marks everything as seen
      try { localStorage[seenKey()] = newest; } catch (error) {}
      showUnread();
    }
  });

  // A click anywhere else closes what is open
  document.addEventListener("click", event => {
    if (!event.target.closest("#bell,#alerts")) togglePanel(false);
    if (!event.target.closest("#side,#menu")) toggleMenu(false);
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      togglePanel(false);
      toggleMenu(false);
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      openSearch();
    }
  });

  // ----- Search: the pages in the menu plus this account's requests -----

  const box = $("search"), input = $("search-input"), results = $("search-results");
  const pages = [...side.querySelectorAll("a:not(.logo)")].map(link => ({
    text: link.textContent.trim(), kind: "Page", url: link.getAttribute("href")}));
  let picked = 0;  // which result is highlighted

  function openSearch() {
    if (box.open) return;
    input.value = "";
    showResults();
    box.showModal();
    input.focus();
  }

  function resultLink(item) {
    const link = make("a");
    link.href = item.url;
    link.append(make("span", "", item.text), make("small", "", item.kind));
    return link;
  }

  function showResults() {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    const requests = live.requests.map(r => ({
      text: `#${r.id} ${r.group} in ${r.city}, ${r.hospital}`,
      kind: r.state,
      url: "/request/" + r.id}));
    // Keep the items that contain every typed word, at most 12
    const found = pages.concat(requests).filter(item => {
      const text = (item.text + " " + item.kind).toLowerCase();
      return words.every(word => text.includes(word));
    }).slice(0, 12);
    const rows = found.length
      ? found.map(resultLink)
      : [make("p", "empty", "Nothing found. Try a blood group such as A+ or a city.")];
    results.replaceChildren(...rows);
    picked = 0;
    highlight();
  }

  function highlight() {
    results.querySelectorAll("a").forEach((link, i) => {
      link.classList.toggle("on", i === picked);
      if (i === picked) link.scrollIntoView({block: "nearest"});
    });
  }

  $("open-search").addEventListener("click", openSearch);
  input.addEventListener("input", showResults);
  input.addEventListener("keydown", event => {
    const links = results.querySelectorAll("a");
    if (event.key === "Enter") {
      event.preventDefault();
      links[picked]?.click();
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = picked + (event.key === "ArrowDown" ? 1 : -1);
      picked = Math.max(0, Math.min(links.length - 1, next));  // stay inside the list
      highlight();
    }
  });
  // A click on the dark area around the box closes it
  box.addEventListener("click", event => {
    if (event.target === box) box.close();
  });
}
