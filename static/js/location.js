// Finds where the visitor is. Used on three pages:
//   Ask for blood: picks the nearest hospital. The position stays in this browser.
//   Profile and New request: a hospital saves its own exact location.

const NEAR_KM = 25;        // a hospital further away than this is never picked for you
const CITY_KM = 60;        // closer than this to the middle of a city counts as being in it
const ROUGH_METRES = 1000; // too rough to tell which hospital is the nearest
const PIN_METRES = 300;    // a hospital's own location has to be better than this

// Asks the browser for the position. It asks the visitor for permission first.
const position = exact => new Promise((done, failed) =>
  navigator.geolocation.getCurrentPosition(place => done(place.coords), failed,
    {enableHighAccuracy: exact, timeout: 10000, maximumAge: 60000}));

const BLOCKED = 1;  // the browser's error code for "permission denied"

// Tries the exact position first. If the device has none, a rough one still helps.
const locate = () => position(true).catch(error => {
  if (error.code === BLOCKED) throw error;
  return position(false);
});

const problem = error => error.code === BLOCKED
  ? "Location is blocked. Allow it for this site in your browser."
  : "Your device did not give a location. Turn on location in its settings, then try again.";

// Straight-line distance, the same formula as km_between in patterns/chain.py
function kmBetween(lat1, lon1, lat2, lon2) {
  const rad = degrees => degrees * Math.PI / 180;
  const h = Math.sin(rad(lat2 - lat1) / 2) ** 2
    + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lon2 - lon1) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

const showKm = km => km < 1 ? "less than 1 km" : `${km < 10 ? km.toFixed(1) : Math.round(km)} km`;
const showMetres = m => m < 1000 ? `${Math.round(m)} m` : `${Math.round(m / 1000)} km`;

// Shows a button that needs the position, and runs "use" with it after a click
function onLocate(button, note, use) {
  if (!button || !navigator.geolocation) return;  // the button stays hidden
  button.hidden = false;
  button.addEventListener("click", async () => {
    button.disabled = true;
    note.textContent = "Finding your location…";
    try {
      note.textContent = use(await locate());
    } catch (error) {
      note.textContent = problem(error) + (button.dataset.fallback || "");
    }
    button.disabled = false;
  });
}

// ---------- Ask for blood ----------

onLocate($("nearest"), $("nearest-note"), here => {
  const list = $("hospital");
  const places = [...list.options].filter(option => option.value).map(option => {
    option.dataset.name ??= option.textContent;
    const km = kmBetween(here.latitude, here.longitude, +option.dataset.lat, +option.dataset.lng);
    // Without an exact location, only the distance to the middle of its city is known
    const exact = "exact" in option.dataset;
    return {option, km, exact, near: exact && km <= NEAR_KM};
  });
  // Hospitals that are surely near come first, then the rest by distance
  places.sort((a, b) => b.near - a.near || a.km - b.km);
  for (const {option, km, exact} of places) {
    option.textContent = option.dataset.name + (exact ? ` (${showKm(km)})` : "");
    list.append(option);  // moves it to the end, so the list ends up in this order
  }
  const first = places[0];
  if (here.accuracy > ROUGH_METRES)
    return "Your location is only approximate. The closest hospitals are now at the top. Please choose one.";
  if (!first.near)
    return "No hospital near you has saved its exact location. The closest cities are now at the top. Please choose one.";
  list.value = first.option.value;
  // The right hospital may be one that has not saved its location, so say so
  const unsure = places.some(place => !place.exact && place.km <= CITY_KM);
  return `Nearest: ${first.option.dataset.name}, ${showKm(first.km)} away. Check that the patient is being treated there.`
    + (unsure ? " Hospitals without a distance in the list have not saved their location." : "");
});

// ---------- Profile of a hospital, and New request ----------

onLocate($("pin"), $("pin-note"), here => {
  if (here.accuracy > PIN_METRES)
    return `This device only knows its location to within ${showMetres(here.accuracy)}. Please try on a phone with location turned on.`;
  const form = $("pin").form;
  form.lat.value = here.latitude;
  form.lng.value = here.longitude;
  form.submit();
  return "Saving…";
});
