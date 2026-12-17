import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { VIEW, clicked, describe, frame, imageSvg, logR, move, nearest, sphereNearest, sphereSvg, turn } from '../src/scripts/rice-figure.js';

const rice = JSON.parse(readFileSync(new URL('../src/data/atlas/rice.json', import.meta.url)));
const cams = rice.devices.flatMap((d) => d.cams).filter((c) => c.samples);
const close = (a, b, tol = 1e-8) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < tol, `${a} vs ${b}`));

test('frames and log(R) match the fixture of python/tests/test_rice.py', () => {
  close(logR(frame([7.5 - 127.5, 7.5 - 127.5, 200])), [0.463468932, -0.530113524, 0.128373462]);
  close(logR(frame([55.5 - 127.5, 247.5 - 127.5, 200])), [-0.508762666, -0.337886020, -0.088788159]);
  close(logR(frame([0, 0, 1])), [0, 0, 0]);
  close(logR(frame([1, 0, 0])), [0, Math.PI / 2, 0]);
  close(logR(frame([0, 0, -1])).map(Math.abs), [0, Math.PI, 0]);       // half turn about the vertical axis
});

test('the cross-view pairs carry the same log(R) as Python', () => {
  for (const p of rice.cross_view.pairs) for (const k of ['cam0', 'cam1']) close(logR(frame(p[k].ray)), p[k].log_R_c, 2e-5);
});

test('every drawn camera renders without NaN', () => {
  assert.equal(cams.length, 10);
  for (const c of cams) {
    const i = nearest(c, 0, 0), svg = imageSvg(c, i) + sphereSvg(c, i);
    assert.doesNotMatch(svg + JSON.stringify(describe(i)), /NaN|undefined/);
  }
});

test('arrow keys move one cell and stop at the border', () => {
  const c = cams[0], i = nearest(c, 360, 270), r = move(c, i, 1, 0);
  assert.equal(r[0] - i[0], c.step * 16);
  assert.equal(r[1], i[1]);
  assert.equal(move(c, r, -1, 0), i);
  const last = nearest(c, 1e4, 270);
  assert.equal(move(c, last, 1, 0), last);
});

test('a click on the sphere finds the frame drawn there', () => {
  const c = cams[0];
  for (const i of [c.samples[0], c.samples[40], c.samples.at(-1)]) {
    const [x, y] = turn(i.slice(2, 5), VIEW);
    assert.equal(sphereNearest(c, 100 * x, 100 * y, VIEW), i);
  }
  close(turn([0, 0, 1], { yaw: 0, pitch: 0 }), [0, 0, 1]);               // seen from behind the camera
});

test('a click on a patch without a ray selects that patch, not a far one', () => {
  const c = rice.devices.find((d) => d.slug === 'virig-4imus-3cams').cams[1];      // round fisheye image, 848 x 800
  const p = clicked(c, 17, 17), q = clicked(c, 424, 400);
  assert.deepEqual(p, [23.5, 23.5, 0, 0, 0, 0]);
  assert.deepEqual(describe(p), { where: 'Patch at pixel (23.5, 23.5)', ray: '', log: 'none', status: 'the model gives no ray' });
  assert.doesNotMatch(sphereSvg(c, p), /NaN|rf-big/);
  assert.ok(imageSvg(c, p).includes('rf-sel'));
  assert.deepEqual(clicked(c, -5, 900), [7.5, 791.5, 0, 0, 0, 0]);                  // just outside: the border patch
  assert.equal(q, nearest(c, 424, 400));
  assert.notEqual(move(c, p, 1, 0), p);
  // every patch: the class found by the click is the one of the run lengths
  c.classes.forEach((row, r) => row.reduce((col, _, j) => {
    if (j % 2) return col;
    for (let k = 0; k < row[j + 1]; k++) assert.equal(!clicked(c, (col + k) * 16 + 8, r * 16 + 8)[5], !row[j]);
    return col + row[j + 1];
  }, 0));
});

test('the camera count typed in the description and in llms.txt is the one in the data', () => {
  const n = rice.devices.flatMap((d) => d.cams).length;
  for (const f of ['../src/content/docs/concepts/atlas-rice.mdx', '../public/llms.txt']) {
    assert.match(readFileSync(new URL(f, import.meta.url), 'utf8'), new RegExp(`on ${n} calibrated cameras`));
  }
});

test('every drawn camera has its photo', () => {
  for (const d of rice.devices) for (const c of d.cams) if (c.samples) {
    const f = `../public/media/concepts/atlas-rice/${d.slug}-cam${c.id}.jpg`;
    assert.ok(existsSync(new URL(f, import.meta.url)), f);
  }
});
