// Draws the turning blood cells of the landing page on the graphics card (WebGL 2).
//
// cells.webp has 48 pictures of a cell, each turned 3.75 degrees further. Showing them one
// after the other looks like jumping. cells-depth.png says how near every point of those
// pictures is. With that, the shader works out where each point is at any angle between two
// pictures and moves it there, so a cell turns smoothly.

const CELL_CORNERS = [[-1, -1], [1, -1], [-1, 1], [-1, 1], [1, -1], [1, 1]];  // two triangles
const CELL_MARGIN = 1.24;  // room around a cell for its blurred edge

const CELL_VERTEX = `#version 300 es
in vec2 place;   // on the screen, from -1 to 1
in vec2 corner;  // in the picture of the cell, from 0 to 1 (a little more with the margin)
in vec4 look;    // turn (in pictures), strength, blur, level of detail
out vec2 at;
flat out vec4 cell;
void main() {
  at = corner;
  cell = look;
  gl_Position = vec4(place, 0., 1.);
}`;

const CELL_FRAGMENT = `#version 300 es
precision highp float;
uniform sampler2D colours, depths;
in vec2 at;
flat in vec4 cell;
out vec4 result;
const float STEP = 3.14159265 / 48.;  // the angle between two pictures
const float SIZE = 2.16;              // the width of a picture, when a cell has radius 1

// From a point in picture number n to the point in the whole file (8 x 6 pictures)
vec2 inFile(float n, vec2 p) {
  n = mod(n, 48.);
  return (vec2(mod(n, 8.), floor(n / 8.)) + clamp(p, .006, .994)) / vec2(8., 6.);
}

// How far the point that ends up at p is moved, when a cell turns by "angle" from picture n
float moved(float n, float angle, vec2 p) {
  float y = (.5 - p.y) * SIZE, from = y, s = sin(angle), c = cos(angle);
  for (int i = 0; i < 2; i++) {
    float z = (textureLod(depths, inFile(n, vec2(p.x, .5 - from / SIZE)), 0.).r * 2. - 1.) * 1.1;
    from = (y + z * s) / c;
  }
  return (y - from) / SIZE;
}

vec4 colour(float n, vec2 p) {
  vec2 inside = step(vec2(0.), p) * step(p, vec2(1.));
  return textureLod(colours, inFile(n, p), cell.w) * inside.x * inside.y;
}

void main() {
  float away = length(at - .5);
  if (away > .48 + cell.z * 2.) discard;  // outside the cell, whatever its angle
  float n = floor(cell.x), part = cell.x - n;
  vec2 a = at + vec2(0., moved(n, part * STEP, at));
  vec2 b = at + vec2(0., moved(n + 1., (part - 1.) * STEP, at));
  vec4 one = colour(n, a), two = colour(n + 1., b);
  vec4 sum = mix(one, two, part);
  // At the edge, a point can be in only one of the two pictures. Then it is either there
  // or not. Half of it would show as a second, faint edge.
  float sure = mix(sum.a, smoothstep(.35, .65, sum.a), abs(one.a - two.a));
  sum *= sure / max(sum.a, .001);
  if (cell.z > 0.) {
    // Blur: the average of points around this one, in the pattern of a sunflower
    int count = cell.z < .015 ? 7 : 14;
    float total = 1.;
    for (int i = 0; i < count; i++) {
      float angle = float(i) * 2.39996, r = sqrt((float(i) + 1.) / float(count)) * 1.8;
      float weight = exp(-.5 * r * r);
      vec2 aside = vec2(cos(angle), sin(angle)) * r * cell.z;
      sum += mix(colour(n, a + aside), colour(n + 1., b + aside), part) * weight;
      total += weight;
    }
    sum /= total;
  }
  result = sum * cell.y;
}`;

// Gives a function that draws a list of cells, or null when this device cannot do it.
// Each cell is [x, y, width, roll, turn, strength, blur], far cells first.
// "loading" brings the two pictures. The program is made ready while they load.
async function cellRenderer(canvas, loading) {
  const gl = canvas.getContext("webgl2", {premultipliedAlpha: true, antialias: false, depth: false});
  if (!gl) return null;
  let ready = false, points;

  function shader(type, code) {
    const id = gl.createShader(type);
    gl.shaderSource(id, code);
    gl.compileShader(id);
    return id;
  }

  function picture(slot, image, small) {
    gl.activeTexture(gl.TEXTURE0 + slot);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, small ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, small ? 4 : 0);
    if (small) gl.generateMipmap(gl.TEXTURE_2D);  // smaller copies, for cells far away
  }

  function newProgram() {
    const program = gl.createProgram();
    gl.attachShader(program, shader(gl.VERTEX_SHADER, CELL_VERTEX));
    gl.attachShader(program, shader(gl.FRAGMENT_SHADER, CELL_FRAGMENT));
    gl.linkProgram(program);
    return program;
  }

  function setUp(program) {
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return false;
    gl.useProgram(program);
    picture(0, atlas, true);
    picture(1, depth, false);
    gl.uniform1i(gl.getUniformLocation(program, "colours"), 0);
    gl.uniform1i(gl.getUniformLocation(program, "depths"), 1);
    points = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, points);
    [["place", 2, 0], ["corner", 2, 8], ["look", 4, 16]].forEach(([name, size, start]) => {
      const id = gl.getAttribLocation(program, name);
      gl.enableVertexAttribArray(id);
      gl.vertexAttribPointer(id, size, gl.FLOAT, false, 32, start);
    });
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    return ready = true;
  }

  const program = newProgram();
  const [atlas, depth] = await loading;
  await programReady(gl, program);

  // A phone may take the graphics card away from a page in the background
  canvas.addEventListener("webglcontextlost", event => { event.preventDefault(); ready = false; });
  canvas.addEventListener("webglcontextrestored", () => setUp(newProgram()));
  if (!setUp(program)) return null;

  return (list, W, H) => {
    if (!ready) return;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT);
    if (!list.length) return;
    const data = new Float32Array(list.length * 48);
    let i = 0;
    for (const [x, y, D, roll, turn, strength, blur] of list) {
      const cos = Math.cos(roll), sin = Math.sin(roll), room = blur ? CELL_MARGIN : 1;
      const spread = blur * 1.7 / 208;  // as a part of the picture
      const pixels = D * canvas.width / W;
      const detail = Math.max(0, Math.log2(320 / pixels), blur ? Math.log2(spread * 320 * 0.7) : 0);
      for (const [a, b] of CELL_CORNERS) {
        const u = a * room * D / 2, v = b * room * D / 2;
        data.set([(x + u * cos - v * sin) / W * 2 - 1, 1 - (y + u * sin + v * cos) / H * 2,
                  0.5 + a * room / 2, 0.5 + b * room / 2, turn, strength, spread, detail], i);
        i += 8;
      }
    }
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    gl.drawArrays(gl.TRIANGLES, 0, list.length * 6);
  };
}
