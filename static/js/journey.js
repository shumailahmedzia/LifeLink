// The landing page. The scroll position decides what you see: "progress" runs from 0
// (the drop) to 5.6 (the heart). journey-draw.js does the drawing.
const $ = selector => document.querySelector(selector);
const limit = n => Math.max(0, Math.min(1, n));  // keeps n between 0 and 1

// Goes gently from 0 to 1 while x goes from a to b. With a > b it goes from 1 to 0.
function ease(a, b, x) {
  const part = limit((x - a) / (b - a));
  return part * part * (3 - 2 * part);
}

// Some people switch off animation in their system settings. They get still pictures.
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const journey = $("#journey"), frame = $("#frame"), glow = $(".glow");
const acts = [...document.querySelectorAll(".act")];
const ticks = [...document.querySelectorAll("#ticks button")];

// The browser opens the pictures in the background, so the page never freezes
async function load(name) {
  const file = await fetch(journey.dataset[name]);
  if (!file.ok) throw new Error(name + " did not load");
  return createImageBitmap(await file.blob(), {premultiplyAlpha: "premultiply"});
}

const space = $("#space"), cells = $("#cells"), first = $("#first");
let product = $("#product");
const pictures = [];        // the drop, the bag and the heart, once they are loaded
let paint, drawSpace;       // the functions that draw, once they are ready

const END = 5.6;                        // progress at the bottom of the page
const SCENES = [0, 1.32, 3.64, 4.98];   // where each scene looks best
let W, H, range;                        // the size of the frame, and how far you can scroll
let target = 0, progress = 0;           // progress follows target with a small delay
let scene = -1, volume = -1;            // what is shown now
let mouseX = 0, mouseY = 0, toX = 0, toY = 0;  // from -0.5 to 0.5, also with a delay
let clock = 0, last = 0, request = 0;

function wake() {
  if (!request && document.visibilityState !== "hidden") request = requestAnimationFrame(run);
}

function measure() {
  document.documentElement.style.setProperty("--height", innerHeight + "px");
  W = frame.clientWidth;
  H = frame.clientHeight;
  range = journey.offsetHeight - H;
  // Sharp on phones, but never so many pixels that it gets slow
  const sharp = Math.min(devicePixelRatio || 1, 1.75, Math.sqrt(2380000 / (W * H)));
  for (const canvas of [product, space, cells]) {
    canvas.width = Math.round(W * sharp);
    canvas.height = Math.round(H * sharp);
  }
  scrolled();
  progress = target;
}

function scrolled() {
  target = END * limit(scrollY / range);
  wake();
}

// ---------- The bar at the bottom ----------

function goTo(n) {
  scrollTo({top: SCENES[n] / END * range, behavior: calm.matches ? "instant" : "smooth"});
}

function announce(n) {
  scene = n;
  $("#number").textContent = "0" + (n + 1);
  ticks.forEach((tick, i) => tick.setAttribute("aria-current", i === n));
  $("#next-text").textContent = acts[n].dataset.label;
  $("#next").setAttribute("aria-label", acts[n].dataset.label);
  $("#next").classList.toggle("end", n === 3);
}

ticks.forEach((tick, i) => tick.onclick = () => goTo(i));
$("#next").onclick = () => scene < 3 ? goTo(scene + 1) : location.assign(journey.dataset.end);

const track = $("#track"), sound = $("#sound");
track.volume = 0.52;
track.onplay = track.onpause = () => {
  sound.setAttribute("aria-pressed", !track.paused);
  $("#sound-text").textContent = track.paused ? "Sound off" : "Sound on";
};
sound.onclick = () => track.paused ? track.play().catch(() => {}) : track.pause();

// ---------- One picture ----------

function show(n, opacity, shift = 0, scale = 1) {
  const act = acts[n];
  act.style.visibility = opacity > 0.005 ? "visible" : "hidden";
  act.style.opacity = opacity;
  act.style.translate = `0 ${shift}px`;
  act.style.scale = scale;
  act.inert = opacity < 0.45;  // no clicks on a text that is hardly there
}

// p = progress, t = time in seconds
function render(p, t) {
  const still = calm.matches;
  const portrait = W / H <= 0.9, phone = W / H <= 0.75;
  const now = p < 0.74 ? 0 : p < 2.12 ? 1 : p < 4.19 ? 2 : 3;
  if (now !== scene) announce(now);
  if (still) p = SCENES[now];

  // A heartbeat is a strong beat and a weaker one shortly after it
  const wave = phase => Math.exp(-(((t % 1 - phase) / 0.076) ** 2));
  const pulse = still ? 0 : wave(0.22) + 0.52 * wave(0.44);

  const fly = ease(0.03, 0.94, p);                             // into the drop
  const flow = ease(0.54, 1.03, p) * ease(2.66, 1.8, p);       // through the bloodstream
  const bag = ease(1.89, 2.39, p) * ease(4.27, 3.94, p);
  const full = ease(2.26, 3.59, p);                            // how full the bag is
  const heart = ease(4.09, 4.56, p);
  const fadeIn = ease(0.77, 1.11, p), fadeOut = ease(1.75, 2.07, p);

  show(0, ease(0.43, 0, p), 0, 1 + fly * 0.56);
  show(1, fadeIn * (1 - fadeOut), 45 * (1 - fadeIn) - 50 * fadeOut);
  show(2, ease(2.06, 2.44, p) * ease(4.18, 3.9, p), 42 * (1 - bag));
  show(3, ease(4.24, 4.64, p), 32 * (1 - heart));

  const ml = Math.round(450 * full);
  if (ml !== volume) $("#volume").textContent = volume = ml;
  glow.style.opacity = 0.12 + flow * 0.82 + Math.sin(fly * Math.PI) ** 5 * 0.65 + pulse * heart * 0.19;
  drawSpace?.(W, H, p, t, mouseX, mouseY, flow, ease(3.94, 4.16, p));

  // Only one object shows at a time: 0 = the drop, 1 = the bag, 2 = the heart
  const id = p < 1.55 ? 0 : p < 4.18 ? 1 : 2;
  const opacity = [ease(0.94, 0.59, p), bag * ease(4.18, 4.07, p), ease(4.18, 4.49, p)][id];
  const visible = paint && pictures[id] && opacity > 0;
  first.hidden = visible || p > 0.1;  // the small picture of the drop has done its job
  product.style.opacity = visible ? opacity : 0;
  if (!visible) return;

  // x, y = its centre, h = its height, spin = turning like a door, roll = leaning over
  let x, y, h, spin, roll;
  const bob = still ? 0 : Math.sin(t * 1.4);
  if (id === 0) {
    const start = phone ? Math.min(W * 0.97, H * 0.484) : Math.min(H * 0.595, W * 0.525);
    h = start * (1 + 6.4 * fly ** 3);
    x = W * 0.5 + mouseX * 7 - Math.sin(fly * Math.PI * 2) * W * 0.038;
    y = H * (phone ? 0.362 : 0.46) + bob * 5 + mouseY * 5 - (h - start) * 0.117;
    spin = (still ? 0 : Math.sin(t * 0.5) * 0.034) + mouseX * 0.065 + Math.sin(fly * 6.28) * 0.24;
    roll = fly * 0.18;
  } else if (id === 1) {
    const intro = 1 - ease(1.89, 2.57, p), outro = ease(3.86, 4.38, p);
    h = (portrait ? Math.min(H * 0.42, W * 0.77) : Math.min(H * 0.76, W * 0.51))
      * (1 + intro * 1.72 + outro * 0.9);
    x = W * (portrait ? 0.5 : 0.727) + mouseX * 10 - 30 * intro - Math.min(W * 0.045, 52) * (0.5 - full);
    y = H * (portrait ? 0.328 : 0.493) + bob * 4 + mouseY * 9;
    spin = 0.48 * intro + (0.5 - full) * 0.87 - 0.24 * outro + mouseX * 0.12
      + (still ? 0 : Math.sin(t * 0.7) * 0.055);
    roll = -0.21 * intro - 0.094 + 0.14 * full + 0.21 * outro + mouseX * 0.032;
  } else {
    h = (portrait ? Math.min(H * 0.39, W * 0.79) : Math.min(H * 0.68, W * 0.5)) * (1 + (1 - heart) * 0.47);
    x = W * (portrait ? 0.5 : 0.726) + mouseX * 10;
    y = H * (portrait ? 0.316 : 0.5) + mouseY * 8;
    spin = (1 - heart) * 0.26 - 0.22 * (p - 4.84) + mouseX * 0.09;
    roll = -0.075 + (p - 4.85) * 0.135;
  }
  paint(id, W, H, x, y, h, spin, roll, id === 2 ? pulse : 0, full, t);
}

// ---------- The animation ----------

function run(now) {
  request = 0;
  const still = calm.matches, passed = Math.min(70, now - last);
  last = now;
  clock += passed / 1000;
  progress += (target - progress) * (still ? 1 : 1 - Math.exp(-passed / 64));
  if (Math.abs(progress - target) < 0.0005) progress = target;
  mouseX += (toX - mouseX) * 0.08;
  mouseY += (toY - mouseY) * 0.08;
  render(progress, still ? 0 : clock);
  if (!still) wake();
}

addEventListener("pointermove", event => {
  if (event.pointerType !== "mouse" || calm.matches) return;
  toX = event.clientX / W - 0.5;
  toY = event.clientY / H - 0.5;
});
addEventListener("resize", measure);
addEventListener("scroll", () => range && scrolled(), {passive: true});
document.addEventListener("visibilitychange", () => document.hidden ? track.pause() : wake());
calm.addEventListener("change", wake);

// ---------- Loading, in the order in which people see things ----------

// 1. The drop. Without WebGL, the pictures are drawn flat.
async function loadDrop() {
  const picture = load("drop");
  let draw;
  try {
    draw = await studio(product, pictures);
  } catch (error) {
    const fresh = product.cloneNode();  // a canvas cannot change its kind of drawing
    product.replaceWith(fresh);
    product = fresh;
    draw = studioFallback(product, pictures);
  }
  pictures[0] = await picture;
  paint = draw;
  wake();
}

// 2. The blood cells, which fade in
async function loadCells() {
  const loading = Promise.all([load("cells"), load("depth")]);
  const drawCells = await cellRenderer(cells, loading);
  drawSpace = spaceRenderer(space, (await loading)[0], drawCells);
  cells.classList.add("ready");
  wake();
}

// 3. The bag and the heart, which show later
async function loadRest() {
  for (const [id, name] of [[1, "bag"], [2, "heart"]]) {
    pictures[id] = await load(name);
    await new Promise(requestAnimationFrame);
    paint.prepare?.(id);
  }
  wake();
}

// Preparing the 3D drawing takes a moment. The browser shows the page first, with the small
// picture of the drop, and only then starts: the timer runs right after the first picture.
requestAnimationFrame(() => setTimeout(async () => {
  measure();
  await loadDrop();
  // At the same time, so that a slow start of the cells never holds up the bag. The page
  // also works when one of them fails.
  loadCells().catch(console.warn);
  loadRest().catch(console.warn);
}));
