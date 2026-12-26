// "Our story": hand-written parallax. No libraries, and it works without internet.
// Parallax means that near things move faster than far things, which looks 3D.

// Some people switch off animation in their system settings. Respect that.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const canvas = document.getElementById("cells"), ctx = canvas.getContext("2d");
const drop = document.getElementById("drop"), run = document.getElementById("run");
const race = document.getElementById("race");
let mouseX = 0, mouseY = 0;  // mouse position, from -0.5 to 0.5
let smooth = scrollY;        // follows the scroll position with a small delay
let cells = [];              // the red blood cells

// ---------- Red blood cells in the background ----------

// Creates the cells. x, y = position, z = nearness (0.2 to 1), a = angle.
function resize() {
  canvas.width = innerWidth;
  canvas.height = innerHeight;
  cells = Array.from({length: Math.min(70, innerWidth / 18)}, () => ({
    x: Math.random() * innerWidth,
    y: Math.random() * innerHeight,
    z: 0.2 + Math.random() * 0.8,
    a: Math.random() * 6.3,  // about a full circle (2 x pi)
  }));
  cells.sort((p, q) => p.z - q.z);  // draw far cells first, near cells on top
}
addEventListener("resize", resize);
resize();

addEventListener("mousemove", event => {
  mouseX = event.clientX / innerWidth - 0.5;
  mouseY = event.clientY / innerHeight - 0.5;
});

// Nearer cells (larger z) are bigger and move faster. t is the time in ms.
function drawCells(t) {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  // Cells become brighter while the bloodstream scene is on screen
  const stream = document.getElementById("bloodstream").getBoundingClientRect();
  const boost = Math.max(0, 1 - Math.abs(stream.top) / innerHeight);
  for (const c of cells) {
    // The double % makes a cell that leaves the screen come back on the other side
    const h = canvas.height + 100;
    const y = ((c.y - smooth * c.z * 0.6 - t * 0.008 * c.z) % h + h) % h - 50;
    const x = c.x + mouseX * 60 * c.z + Math.sin(t / 1800 + c.a) * 14;
    const r = 6 + c.z * 20;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(c.a + t / 4000);
    ctx.globalAlpha = (0.1 + c.z * 0.25) * (1 + boost);
    // The cell
    ctx.fillStyle = "#d1123a";
    ctx.beginPath();
    ctx.ellipse(0, 0, r, r * 0.7, 0, 0, 6.3);
    ctx.fill();
    // Its darker centre
    ctx.fillStyle = "#6d0019";
    ctx.beginPath();
    ctx.ellipse(0, 0, r * 0.45, r * 0.28, 0, 0, 6.3);
    ctx.fill();
    ctx.restore();
  }
}

// ---------- One frame of the animation, about 60 times a second ----------

function frame(t) {
  smooth += (scrollY - smooth) * 0.08;  // move 8% closer to the real position

  // Move each background layer at its own speed (data-speed in index.html)
  for (const layer of document.querySelectorAll(".layer")) {
    const scene = layer.parentElement.getBoundingClientRect();
    const offset = scene.top + (scrollY - smooth);
    const speed = +layer.dataset.speed;
    const x = mouseX * speed * 60;
    const y = -offset * speed + mouseY * speed * 30;
    layer.style.transform = `translate3d(${x}px,${y}px,0)`;
  }

  // The drop swings from side to side as you travel down the page.
  // progress goes from 0 at the top of the page to 1 at the bottom.
  const progress = smooth / (document.body.scrollHeight - innerHeight || 1);
  drop.style.left = (50 + 40 * Math.cos(progress * Math.PI * 4)) + "%";
  drop.style.top = (14 + progress * 62) + "%";
  drop.style.transform = `rotate(${Math.sin(progress * 12) * 14}deg)`;

  // Scene 4: the route is drawn as the scene scrolls into view
  const sceneTop = race.getBoundingClientRect().top;
  const visible = Math.min(1, Math.max(0, (innerHeight - sceneTop) / innerHeight));
  run.style.strokeDashoffset = 1 - visible;

  drawCells(t);
  requestAnimationFrame(frame);
}

if (calm) {
  run.style.strokeDashoffset = 0;  // no animation: show the finished route
} else {
  requestAnimationFrame(frame);
}

// ---------- Scene 2: pick a patient's group, and donor groups light up ----------

function choose(group) {
  document.querySelectorAll("#pick button").forEach(button =>
    button.classList.toggle("on", button.dataset.g === group));
  document.querySelectorAll("#result span").forEach(chip =>
    chip.classList.toggle("on", COMPATIBLE[group].includes(chip.dataset.g)));
}
document.getElementById("pick").addEventListener("click", event => {
  if (event.target.dataset.g) choose(event.target.dataset.g);
});
choose("A+");

// ---------- Scene 5: the numbers count up when they come into view ----------

document.querySelectorAll("[data-count]").forEach(number => {
  const observer = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    const end = +number.dataset.count;
    let n = 0;
    const timer = setInterval(() => {
      number.textContent = Math.min(end, n);
      if (n >= end) clearInterval(timer);
      n++;
    }, 60);
    observer.disconnect();  // count only once
  });
  observer.observe(number);
});
