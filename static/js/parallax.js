// Hand-written parallax: no libraries, works without internet.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const canvas = document.getElementById("cells"), ctx = canvas.getContext("2d");
const drop = document.getElementById("drop"), run = document.getElementById("run");
const race = document.getElementById("race");
let mouseX = 0, mouseY = 0, smooth = scrollY, cells = [];

function resize() {
  canvas.width = innerWidth; canvas.height = innerHeight;
  cells = Array.from({length: Math.min(70, innerWidth / 18)}, () => ({
    x: Math.random() * innerWidth, y: Math.random() * innerHeight,
    z: 0.2 + Math.random() * 0.8, a: Math.random() * 6.3 }));
  cells.sort((p, q) => p.z - q.z);
}
addEventListener("resize", resize); resize();
addEventListener("mousemove", e => {
  mouseX = e.clientX / innerWidth - 0.5; mouseY = e.clientY / innerHeight - 0.5;
});

// Red blood cells: nearer cells (larger z) are bigger and move faster
function drawCells(t) {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const stream = document.getElementById("bloodstream").getBoundingClientRect();
  const boost = Math.max(0, 1 - Math.abs(stream.top) / innerHeight);
  for (const c of cells) {
    const h = canvas.height + 100;
    const y = ((c.y - smooth * c.z * 0.6 - t * 0.008 * c.z) % h + h) % h - 50;
    const x = c.x + mouseX * 60 * c.z + Math.sin(t / 1800 + c.a) * 14;
    const r = 6 + c.z * 20;
    ctx.save(); ctx.translate(x, y); ctx.rotate(c.a + t / 4000);
    ctx.globalAlpha = (0.1 + c.z * 0.25) * (1 + boost);
    ctx.fillStyle = "#d1123a";
    ctx.beginPath(); ctx.ellipse(0, 0, r, r * 0.7, 0, 0, 6.3); ctx.fill();
    ctx.fillStyle = "#6d0019";
    ctx.beginPath(); ctx.ellipse(0, 0, r * 0.45, r * 0.28, 0, 0, 6.3); ctx.fill();
    ctx.restore();
  }
}

function frame(t) {
  smooth += (scrollY - smooth) * 0.08;
  for (const el of document.querySelectorAll(".layer")) {
    const box = el.parentElement.getBoundingClientRect();
    const offset = box.top + (scrollY - smooth);
    const speed = +el.dataset.speed;
    el.style.transform =
      `translate3d(${mouseX * speed * 60}px,${-offset * speed + mouseY * speed * 30}px,0)`;
  }
  // the drop swings from side to side as you travel down the page
  const p = smooth / (document.body.scrollHeight - innerHeight || 1);
  drop.style.left = (50 + 40 * Math.cos(p * Math.PI * 4)) + "%";
  drop.style.top = (14 + p * 62) + "%";
  drop.style.transform = `rotate(${Math.sin(p * 12) * 14}deg)`;
  const r = race.getBoundingClientRect();
  run.style.strokeDashoffset =
    1 - Math.min(1, Math.max(0, (innerHeight - r.top) / innerHeight));
  drawCells(t);
  requestAnimationFrame(frame);
}
if (calm) run.style.strokeDashoffset = 0; else requestAnimationFrame(frame);

// Scene 2: compatibility picker
function choose(group) {
  document.querySelectorAll("#pick button").forEach(b =>
    b.classList.toggle("on", b.dataset.g === group));
  document.querySelectorAll("#result span").forEach(s =>
    s.classList.toggle("on", COMPATIBLE[group].includes(s.dataset.g)));
}
document.getElementById("pick").addEventListener("click", e => {
  if (e.target.dataset.g) choose(e.target.dataset.g);
});
choose("A+");

// Scene 5: count up
document.querySelectorAll("[data-count]").forEach(el => {
  const obs = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    let n = 0; const end = +el.dataset.count;
    const id = setInterval(() => {
      el.textContent = Math.min(end, n);
      if (n++ >= end) clearInterval(id);
    }, 60);
    obs.disconnect();
  });
  obs.observe(el);
});
