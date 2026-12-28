// "Our story": hand-written parallax. No libraries, and it works without internet.
// Parallax means that near things move faster than far things, which looks 3D.

// Some people switch off animation in their system settings. Respect that.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const canvas = document.getElementById("cells"), ctx = canvas.getContext("2d");
const drop = document.getElementById("drop"), dropGroup = document.getElementById("drop-group");
const run = document.getElementById("run"), race = document.getElementById("race");
const scenes = [...document.querySelectorAll(".scene")];
const layers = [...document.querySelectorAll(".layer")];
const steps = [...document.querySelectorAll(".steps li")];
const runLength = run.getTotalLength();
let mouseX = 0, mouseY = 0;  // mouse position, from -0.5 to 0.5
let smooth = scrollY;        // follows the scroll position with a small delay
let cells = [];              // the red blood cells

const limit = n => Math.min(1, Math.max(0, n));       // keeps n between 0 and 1
const mix = (a, b, part) => a + (b - a) * part;       // part 0 gives a, part 1 gives b
const ease = n => n * n * (3 - 2 * n);                // starts and stops gently

// ---------- Red blood cells ----------

// Four pictures of a cell. Each is also stored blurred, for cells that are very far
// or very near. Blurring once here is much faster than blurring in every frame.
const pictures = [];
for (let i = 1; i <= 4; i++) {
  const image = new Image();
  image.onload = () => {
    pictures.push([0, 7].map(blur => {
      const copy = document.createElement("canvas");
      copy.width = image.width + 40;
      copy.height = image.height + 40;
      const pen = copy.getContext("2d");
      if (blur) pen.filter = `blur(${blur}px)`;
      pen.drawImage(image, 20, 20);
      return copy;
    }));
    if (calm) drawCells(0);
  };
  image.src = canvas.dataset.src + i + ".webp";
}

// Creates the cells. x, y = position, z = nearness (0 to 1), a = angle.
function resize() {
  // Phones have 2 or 3 real pixels for each CSS pixel. Drawing with 2 keeps the cells
  // sharp, and more than 2 would only make it slower.
  const sharp = Math.min(devicePixelRatio || 1, 2);
  canvas.width = Math.round(innerWidth * sharp);
  canvas.height = Math.round(innerHeight * sharp);
  canvas.style.width = innerWidth + "px";
  canvas.style.height = innerHeight + "px";
  ctx.scale(sharp, sharp);  // so the rest of the code can keep using CSS pixels
  ctx.imageSmoothingQuality = "high";
  cells = Array.from({length: Math.min(52, innerWidth / 22)}, (_, i) => {
    const z = Math.random() ** 1.6;
    // Big cells stay on the right, away from the text
    const x = z > 0.45 ? 0.55 + Math.random() * 0.5 : Math.random();
    return {x: x * innerWidth, y: Math.random(), z, a: Math.random() * 6.3, picture: i % 4};
  });
  cells.sort((p, q) => p.z - q.z);  // draw far cells first, near cells on top
}
addEventListener("resize", resize);
resize();

addEventListener("mousemove", event => {
  mouseX = event.clientX / innerWidth - 0.5;
  mouseY = event.clientY / innerHeight - 0.5;
});

// How strongly the cells show now: a mix of the scenes on screen (data-cells)
function cellStrength() {
  let strength = 0;
  for (const scene of scenes) {
    const box = scene.getBoundingClientRect();
    const seen = Math.min(box.bottom, innerHeight) - Math.max(box.top, 0);
    if (seen > 0) strength += scene.dataset.cells * seen / innerHeight;
  }
  return limit(strength);
}

// Nearer cells (larger z) are bigger and move faster. t is the time in ms.
function drawCells(t) {
  ctx.clearRect(0, 0, innerWidth, innerHeight);
  const strength = cellStrength();
  if (strength < 0.02 || pictures.length < 4) return;
  const h = innerHeight + 400;
  for (const c of cells) {
    // The double % makes a cell that leaves the screen come back on the other side
    const speed = 0.15 + c.z * 1.1;
    const y = ((c.y * h - smooth * speed - t * 0.02 * speed) % h + h) % h - 200;
    const x = c.x + mouseX * 90 * c.z + Math.sin(t / 2400 + c.a) * 18;
    const picture = pictures[c.picture][c.z < 0.12 || c.z > 0.7 ? 1 : 0];
    const size = (26 + c.z * 210) / picture.width;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(c.a + t / 9000);
    // Squeezing one side makes the disc look as if it tumbles
    ctx.scale(size, size * (0.8 + 0.2 * Math.sin(t / 2600 + c.a)));
    ctx.globalAlpha = strength * (0.45 + c.z * 0.5);
    ctx.drawImage(picture, -picture.width / 2, -picture.height / 2);
    ctx.restore();
  }
}

// ---------- The drop ----------

// Where the drop is in each scene: x and y in % of the screen, and its size.
// In scene 4 it follows the vessel instead. In scene 5 it falls into the hills.
const wide = [[75, 47, 1], [80, 50, .72], [77, 25, .3], null, [72, 92, 0]];
const narrow = [[62, 72, .55], [80, 86, .28], [80, 46, .2], null, [60, 92, 0]];

function pose(i, raceDone) {
  if (i === 3) {
    // The end of the filled part of the vessel. The drop stops just before the edge of
    // the screen, so it stays in view while the last bit fills.
    const point = run.getPointAtLength(runLength * Math.min(raceDone, 0.94));
    const box = run.ownerSVGElement.getBoundingClientRect();
    const scaleX = box.width / 1000, scaleY = box.height / 220;  // from the viewBox in index.html
    // The stage is not in place yet while the scene scrolls in, so correct for that
    const stage = run.closest(".stage").getBoundingClientRect().top;
    const size = innerWidth > 800 ? 0.24 : 0.13;
    return {x: point.x * scaleX, y: box.top - stage + point.y * scaleY - innerHeight * size * 0.2, size};
  }
  const [x, y, size] = (innerWidth > 800 ? wide : narrow)[i];
  return {x: x / 100 * innerWidth, y: y / 100 * innerHeight, size};
}

function moveDrop(t, raceDone) {
  // Find the scene we are in. The drop travels on during the last screen of a scene.
  let i = scenes.length - 1;
  while (i > 0 && smooth < scenes[i].offsetTop) i--;
  const next = scenes[i + 1];
  const part = next ? ease(limit((smooth - next.offsetTop + innerHeight) / innerHeight)) : 0;
  const from = pose(i, raceDone), to = next ? pose(i + 1, raceDone) : from;
  const beat = 1 + 0.025 * Math.max(0, Math.sin(t / 260)) * Math.max(0, Math.sin(t / 520));
  const size = mix(from.size, to.size, part) * beat;
  const x = mix(from.x, to.x, part) + mouseX * 40 * size;
  const y = mix(from.y, to.y, part) + mouseY * 40 * size;
  const tilt = Math.sin(part * Math.PI) * 12 + mouseX * 6;
  drop.style.transform =
    `translate(${x}px,${y}px) translate(-50%,-50%) rotate(${tilt}deg) scale(${size})`;
  // The patient's blood group is only readable in scene 2
  dropGroup.style.opacity = i === 1 ? 1 - part * 2 : i === 0 ? part * 2 - 1 : 0;
}

// ---------- One frame of the animation, about 60 times a second ----------

function frame(t) {
  smooth += (scrollY - smooth) * 0.1;  // move 10% closer to the real position

  // Move each layer at its own speed (data-speed in index.html)
  for (const layer of layers) {
    const offset = layer.parentElement.offsetTop - smooth;
    if (Math.abs(offset) > innerHeight * 1.3) continue;  // not on screen
    const speed = +layer.dataset.speed;
    const x = mouseX * speed * -70;
    const y = -offset * speed + mouseY * speed * -30;
    layer.style.transform = `translate3d(${x}px,${y}px,0)`;
  }

  // Scene 4: the vessel fills while the scene stays in place. It is full after 85% of
  // the way, so you see it full before the scene moves on.
  const raceDone = limit((smooth - race.offsetTop) / (race.offsetHeight - innerHeight) / 0.85);
  const filled = 0.06 + raceDone * 0.94;
  run.style.strokeDasharray = `${runLength * filled} ${runLength}`;

  // Each step turns red when the drop reaches it: at the start, halfway and at the end
  steps.forEach((step, i) => step.classList.toggle("on", raceDone >= [0, 0.45, 0.9][i]));

  moveDrop(t, filled);
  drawCells(t);
  requestAnimationFrame(frame);
}

if (calm) {
  moveDrop(0, 0);  // no animation: one still picture
} else {
  requestAnimationFrame(frame);
}

// After the first bit of scrolling, the bar at the top gets a background and the
// hint to scroll vanishes
const bar = document.querySelector("nav"), hint = document.querySelector(".scroll");
const showBar = () => {
  bar.classList.toggle("moved", scrollY > 40);
  hint.classList.toggle("gone", scrollY > 40);
};
addEventListener("scroll", showBar);
showBar();

// ---------- Scene 2: pick a patient's group, and donor groups light up ----------

function choose(group) {
  document.querySelectorAll("#pick button").forEach(button => {
    button.classList.toggle("on", button.dataset.g === group);
    button.setAttribute("aria-pressed", button.dataset.g === group);
  });
  document.querySelectorAll("#result span").forEach(chip =>
    chip.classList.toggle("on", COMPATIBLE[group].includes(chip.dataset.g)));
  dropGroup.textContent = group;
  dropGroup.classList.toggle("long", group.length > 2);
}
document.getElementById("pick").addEventListener("click", event => {
  if (event.target.dataset.g) choose(event.target.dataset.g);
});
choose("A+");

// ---------- Scene 5: the numbers count up when they come into view ----------

if (!calm) document.querySelectorAll("[data-count]").forEach(number => {
  const observer = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    observer.disconnect();  // count only once
    const end = +number.dataset.count, start = performance.now();
    const timer = setInterval(() => {
      const part = limit((performance.now() - start) / 1200);
      number.textContent = Math.round(end * ease(part));
      if (part === 1) clearInterval(timer);
    }, 30);
  });
  observer.observe(number);
});
