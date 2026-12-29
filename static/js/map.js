// Map page. MAP (hospitals and cities) is written into the page by map.html.
// The streets come from OpenStreetMap, so that part needs internet.
const map = L.map("map", {scrollWheelZoom: false}).setView([30.2, 69.8], 5);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 18,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

const units = n => `${n} unit${n === 1 ? "" : "s"}`;

// Ready donors: one circle per city. Never the place of one person.
for (const city of MAP.cities) {
  L.circleMarker([city.lat, city.lon], {
    radius: 14 + Math.min(16, 3 * Math.sqrt(city.donors)),
    color: "#1f6b3d", weight: 2, fillOpacity: .15,
  }).bindTooltip(`${city.name}: ${city.donors} ready donor${city.donors === 1 ? "" : "s"}`).addTo(map);
}

// Hospitals without an exact location share the middle of their city, so spread them
// in a small circle around it
const inCity = {};
for (const place of MAP.places) if (!place.exact) (inCity[place.city] ??= []).push(place);
for (const group of Object.values(inCity)) {
  group.forEach((place, i) => {
    const angle = 2 * Math.PI * i / group.length;
    place.at = [place.at[0] + .035 * Math.sin(angle), place.at[1] + .035 * Math.cos(angle)];
  });
}

function popup(place) {
  const box = make("div");
  box.append(make("b", "", place.name), make("small", "", place.city));
  for (const need of place.needs) {
    const line = make(need.id ? "a" : "span", "",
      `${need.group}: ${units(need.units)}${need.critical ? ", critical" : ""}`);
    if (need.id) line.href = "/request/" + need.id;
    box.append(line);
  }
  if (!place.needs.length) box.append(make("span", "", "No open request"));
  return box;
}

// Hospitals that need blood are drawn last, so they lie on top
const weight = place => place.needs.length ? place.needs.some(n => n.critical) ? 2 : 1 : 0;
for (const place of [...MAP.places].sort((a, b) => weight(a) - weight(b))) {
  L.circleMarker(place.at, {
    radius: weight(place) ? 10 : 7,
    color: "#fff", weight: 2, dashArray: place.exact ? null : "3 3",
    fillColor: ["#8d7478", "#e0a030", "#b80018"][weight(place)], fillOpacity: 1,
  }).bindPopup(popup(place)).addTo(map);
}

// Start with everything in view
const all = [...MAP.places.map(p => p.at), ...MAP.cities.map(c => [c.lat, c.lon])];
if (all.length) map.fitBounds(all, {padding: [40, 40], maxZoom: 11});
