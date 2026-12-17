// The ray figure of /concepts/atlas-rice/: one camera's patches on the image, and the same rays and frames on a unit
// sphere. Pure functions that return SVG text, so the page has the figure without JavaScript and the browser redraws it
// with the same code. Data: src/data/atlas/rice.json. Camera frame: x right, y down, z forward.
// A patch is one row of `samples`: [u, v, ray x, y, z, class]; a patch without a ray is [u, v, 0, 0, 0, 0].

export const STATUS = [
  'the model gives no ray',
  'ray, but no board corner was found near this patch',
  'ray, but the frame turns sharply to the next patch',
  'ray, and a board corner was found near this patch',
];

const norm = (a) => { const n = Math.hypot(...a); return a.map((v) => v / n); };
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

// The RICE frame of a ray: z along it, x = e_y x z, y = z x x.
export function frame(d) {
  const z = norm(d), x = norm([z[2], 0, -z[0]]);
  return [x, cross(z, x), z];
}

// log(R) in rad of the rotation with columns x, y, z. Through the quaternion, so it also holds near a half turn.
export function logR([x, y, z]) {
  const q = [1 + x[0] + y[1] + z[2], 1 + x[0] - y[1] - z[2], 1 - x[0] + y[1] - z[2], 1 - x[0] - y[1] + z[2]];
  const k = q.indexOf(Math.max(...q));
  const a = y[2] - z[1], b = z[0] - x[2], c = x[1] - y[0], d = y[0] + x[1], e = z[0] + x[2], f = z[1] + y[2];
  let [w, i, j, l] = [[q[0], a, b, c], [a, q[1], d, e], [b, d, q[2], f], [c, e, f, q[3]]][k];
  if (w < 0) [w, i, j, l] = [-w, -i, -j, -l];
  const s = Math.hypot(i, j, l), g = s ? (2 * Math.atan2(s, w)) / s : 0;
  return [i * g, j * g, l * g];
}

const deg = (r) => (r * 180) / Math.PI;
const n1 = (v) => +v.toFixed(1);
const minus = (s) => String(s).replace(/-/g, '−');

export function describe([u, v, x, y, z, k]) {
  const where = `Patch at pixel (${u}, ${v})`;
  if (!k) return { where, ray: '', log: 'none', status: STATUS[0] };
  const w = logR(frame([x, y, z])).map((a) => minus(a.toFixed(3))).join(', ');
  return {
    where,
    ray: `${deg(Math.atan2(Math.hypot(x, y), z)).toFixed(1)}° off the optical axis, ${deg(Math.atan2(Math.hypot(x, z), Math.abs(y))).toFixed(1)}° from the image's vertical axis`,
    log: `[${w}] rad`,
    status: STATUS[k],
  };
}

// The drawn patch nearest to a pixel.
export function nearest(cam, u, v) {
  let best, d = Infinity;
  for (const s of cam.samples) { const e = Math.hypot(s[0] - u, s[1] - v); if (e < d) { d = e; best = s; } }
  return best;
}

const PATCH = 16;
const origin = (cam) => cam.size.map((n, i) => (n - PATCH * cam.grid[i]) / 2);

// What a click on the image selects: the patch under it if the model gives it no ray, else the nearest drawn patch.
export function clicked(cam, u, v) {
  const o = origin(cam), [c, r] = [u, v].map((p, i) => Math.max(0, Math.min(cam.grid[i] - 1, Math.floor((p - o[i]) / PATCH))));
  const row = cam.classes[r];
  let j = 0;
  for (let end = row[1]; end <= c; end += row[j + 1]) j += 2;
  return row[j] ? nearest(cam, u, v) : [o[0] + c * PATCH + 7.5, o[1] + r * PATCH + 7.5, 0, 0, 0, 0];
}

// The next drawn patch in an arrow direction: the closest one inside the 45 degree cone; the same one at the border.
export function move(cam, sel, dx, dy) {
  const [u, v] = sel;
  let best = sel, d = Infinity;
  for (const s of cam.samples) {
    const a = (s[0] - u) * dx + (s[1] - v) * dy, b = Math.abs((s[0] - u) * dy) + Math.abs((s[1] - v) * dx);
    if (a > 0 && b <= a && a + b < d) { d = a + b; best = s; }
  }
  return best;
}

export function imageSvg(cam, sel, src = '') {
  const [w, h] = cam.size, [x0, y0] = origin(cam);
  const by = ['', '', '', ''];
  cam.classes.forEach((row, r) => {
    for (let j = 0, c = 0; j < row.length; c += row[j + 1], j += 2) {
      by[row[j]] += `M${x0 + c * PATCH},${y0 + r * PATCH}h${row[j + 1] * PATCH}v${PATCH}h${-row[j + 1] * PATCH}z`;
    }
  });
  const s = cam.step * PATCH, k = w / 420;     // k: one screen pixel at the usual width, in image pixels
  let grid = '';
  for (let x = x0; x <= w; x += s) grid += `M${x},${y0}V${h - y0}`;
  for (let y = y0; y <= h; y += s) grid += `M${x0},${y}H${w - x0}`;
  const dots = cam.samples.map(([u, v]) => `M${u - 7.5},${v - 7.5}h16v16h-16z`).join('');
  const [u, v] = sel, half = Math.max(PATCH / 2, 7 * k);
  const hatch = (id, gap, angle) => `<pattern id="${id}" width="${gap * k}" height="${gap * k}" patternUnits="userSpaceOnUse" patternTransform="rotate(${angle})">`
    + `<rect width="${gap * k}" height="${gap * k}"/><path d="M0,0V${gap * k}" stroke-width="${1.6 * k}"/></pattern>`;
  return `<svg viewBox="0 0 ${w} ${h}" style="aspect-ratio:${w}/${h}" role="img" aria-label="Image of ${w} by ${h} pixels with its patches, coloured by status">`
    + `<defs>${hatch('rf-h0', 5, 45)}${hatch('rf-h1', 9, -45)}</defs>`
    + (src ? `<image href="${src}" width="${w}" height="${h}"/>` : `<rect class="rf-blank" width="${w}" height="${h}"/>`)
    + `<path class="rf-c0" d="${by[0]}"/><path class="rf-c1" d="${by[1]}"/><path class="rf-c2" d="${by[2]}"/>`
    + `<path class="rf-edge" d="${grid}${dots}"/>`
    + `<path class="rf-grid" d="${grid}"/><path class="rf-dots" d="${dots}"/>`
    + `<rect class="rf-halo" x="${u + 0.5 - half}" y="${v + 0.5 - half}" width="${2 * half}" height="${2 * half}"/>`
    + `<rect class="rf-sel" x="${u + 0.5 - half}" y="${v + 0.5 - half}" width="${2 * half}" height="${2 * half}"/></svg>`;
}

export const VIEW = { yaw: -32, pitch: 24 };   // start view: behind the camera, a little to the left and above
const R = 100;

// Camera frame -> screen [right, down, away from the viewer]. At yaw 0, pitch 0 the viewer stands behind the camera.
export function turn([x, y, z], { yaw, pitch }) {
  const a = (yaw * Math.PI) / 180, b = (pitch * Math.PI) / 180;
  const X = x * Math.cos(a) + z * Math.sin(a), Z = -x * Math.sin(a) + z * Math.cos(a);
  return [X, y * Math.cos(b) - Z * Math.sin(b), y * Math.sin(b) + Z * Math.cos(b)];
}

export function sphereNearest(cam, px, py, view) {
  let best, d = Infinity;
  for (const s of cam.samples) {
    const p = turn(s.slice(2, 5), view), e = Math.hypot(p[0] * R - px, p[1] * R - py);
    if (e < d) { d = e; best = s; }
  }
  return best;
}

export function sphereSvg(cam, sel, view = VIEW) {
  const at = (p) => turn(p, view).slice(0, 2).map((v) => n1(v * R)).join(',');
  const ring = (f) => 'M' + Array.from({ length: 73 }, (_, i) => at(f((i * Math.PI) / 36))).join('L');
  // Axis length from the spacing of two drawn neighbours, so frames never overlap.
  const a = cam.samples[cam.samples.length >> 1], b = move(cam, a, 1, 0);
  const len = Math.min(0.1, Math.max(0.035, 0.55 * Math.hypot(a[2] - b[2], a[3] - b[3], a[4] - b[4])));
  const paths = { x: '', y: '', z: '', off: '' };
  let dots = '';
  cam.samples.forEach((s) => {
    const p = s.slice(2, 5), F = frame(p);
    ['x', 'y', 'z'].forEach((name, i) => {
      paths[s[5] === 1 ? 'off' : name] += `M${at(p)}L${at(p.map((v, j) => v + F[i][j] * len))}`;
    });
    if (s[5] === 2) { const [cx, cy] = at(p).split(','); dots += `<circle class="rf-turn" cx="${cx}" cy="${cy}" r="2.6"/>`; }
  });
  const d = sel.slice(2, 5), F = frame(d);
  const big = !sel[5] ? '' : `<path class="rf-ray" d="M0,0L${at(d)}"/>` + ['x', 'y', 'z'].map((name, i) => {
    const end = d.map((v, j) => v + F[i][j] * 0.3), [lx, ly] = at(d.map((v, j) => v + F[i][j] * 0.4)).split(',');
    return `<path class="rf-halo" d="M${at(d)}L${at(end)}"/><path class="rf-${name} rf-big" d="M${at(d)}L${at(end)}"/>`
      + `<text class="rf-l${name}" x="${lx}" y="${+ly + 4}">${name}</text>`;
  }).join('');
  const label = (p, t) => { const [x, y] = at(p).split(','); return `<text class="rf-lab" x="${x}" y="${+y + 3}">${t}</text>`; };
  // "forward" sits outside the ball where the view allows it, clear of the small frames.
  const ahead = Math.min(1.8, Math.max(1.28, 1.2 / Math.hypot(...turn([0, 0, 1], view).slice(0, 2))));
  return `<svg viewBox="-142 -142 284 284" role="img" aria-label="Unit sphere with the ray and the x, y, z frame of each drawn patch">`
    + `<circle class="rf-ball" r="${R}"/>`
    + `<path class="rf-ring" d="${ring((t) => [Math.cos(t), 0, Math.sin(t)])}${ring((t) => [0, Math.cos(t), Math.sin(t)])}"/>`
    + `<path class="rf-rim" d="${ring((t) => [Math.cos(t), Math.sin(t), 0])}"/>`
    + `<path class="rf-axis" d="M${at([0, -1.14, 0])}L${at([0, 1.14, 0])}M${at([0, 0, 0])}L${at([0, 0, ahead - 0.14])}"/>`
    + `<path class="rf-off" d="${paths.off}"/>` + ['x', 'y', 'z'].map((n) => `<path class="rf-${n}" d="${paths[n]}"/>`).join('') + dots
    + label([0, 1.26, 0], 'image down') + label([0, 0, ahead], 'forward')
    + `${big}</svg>`;
}
