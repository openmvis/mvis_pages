// node --test site/scripts/model-figs.test.mjs   (no packages needed; Node 22.18+ loads the .ts by stripping types)
// The camera-model figures draw from model-figs/geometry.ts. Its projections must give MVIS's pixels: the fixture
// holds what MVIS's own camera classes return (scripts/model_figs_ref.py), including where they give no pixel.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  DEG, PARAMS, project, radius, unitRadius, slope0, kbFold, radiusPeak, tanRadius, sampleCurve,
  kbConstruction, hitOnPlane, eucmConstruction, dsConstruction, omniConstruction,
  KB4, EUCM, UCM, DS, OMNI, KB4_FX, DS_FX, OMNI_FX, fmt, path, svgId,
} from '../src/components/model-figs/geometry.ts';
import * as EX from '../src/components/model-figs/calibrationExample.ts';

const REF = JSON.parse(readFileSync(new URL('./fixtures/model-figs-ref.json', import.meta.url), 'utf8'));
const point = ([th, phi, d]) => {
  const t = th * DEG;
  return [d * Math.sin(t) * Math.cos(phi), d * Math.sin(t) * Math.sin(phi), d * Math.cos(t)];
};

test('every projection matches MVIS, and has no pixel exactly where MVIS has none', () => {
  let worst = 0;
  for (const c of REF.cases) {
    REF.rays.forEach((ray, i) => {
      const want = c.m[i], got = project(c.model, point(ray), c.params);
      const where = `${c.model} ${JSON.stringify(c.params)} theta ${ray[0]}° phi ${ray[1]}`;
      assert.equal(got === null, want === null, `${where}: ${got === null ? 'no pixel' : 'a pixel'}, MVIS ${want === null ? 'none' : 'one'}`);
      if (want) {
        const err = Math.hypot(got[0] - want[0], got[1] - want[1]) / Math.max(1, Math.hypot(...want));
        worst = Math.max(worst, err);
        assert.ok(err < 1e-12, `${where}: off by ${err}`);
      }
    });
  }
  console.log(`# max relative difference from MVIS: ${worst.toExponential(2)}`);
});

test('the same 60 degree ray lands on the three comparison pixels', () => {
  const ray = [Math.sqrt(3), 0, 1];
  for (const [model, params, expectedRadius, u] of [
    ['pinhole_radtan', { k1: 0, k2: 0, p1: 0, p2: 0 }, Math.sqrt(3), 580],
    ['kb4', { k1: 0, k2: 0, k3: 0, k4: 0 }, Math.PI / 3, 477],
    ['eucm', UCM, 2 / Math.sqrt(3), 493],
  ]) {
    const [x, y] = project(model, ray, params);
    assert.ok(Math.abs(x - expectedRadius) < 1e-12);
    assert.deepEqual([Math.round(x * 150 + 320), y * 150 + 240], [u, 240]);
  }
});

test('FOV preserves direction, has a pinhole limit and rejects points behind the camera', () => {
  const omega = 1.4, a = Math.atan(2 * Math.tan(omega / 2)) / omega;
  const [x, y] = project('fov', [3, 4, 5], { omega });
  assert.ok(Math.hypot(x - 0.6 * a, y - 0.8 * a) < 1e-12);
  assert.deepEqual(project('fov', [3, 4, 5], { omega: 0 }), [0.6, 0.8]);
  assert.deepEqual(project('fov', [0, 0, 1]), [0, 0]);
  assert.equal(project('fov', [1, 0, 0]), null);
  assert.equal(project('fov', [1, 0, -1]), null);
  assert.ok(Math.abs(unitRadius('fov', 1e-6) / 1e-6 - 1) < 1e-9);
});

test('the kb4 fold matches MVIS _kb_fold', () => {
  for (const f of REF.folds) assert.ok(Math.abs(kbFold(f.k) - f.fold) < 1e-10, `${JSON.stringify(f.k)}: ${kbFold(f.k)} vs ${f.fold}`);
});

test('the constructions land where the models put the pixel', () => {
  for (let d = 1; d <= 175; d += 2) {
    const t = d * DEG;
    const near = (a, b, msg) => assert.ok(Math.abs(a - b) < 1e-12 * Math.max(1, Math.abs(b)), `${msg} at ${d}°: ${a} vs ${b}`);
    const k = kbConstruction(t, KB4);
    if (k.m !== null) near(k.hit, k.m, 'kb4');
    const e = eucmConstruction(t, EUCM);
    if (e.m !== null) near(e.hit, e.m, 'eucm');
    const s = dsConstruction(t, DS);
    if (s.m !== null) near(s.hit, s.m, 'double sphere');
    const o = omniConstruction(t, OMNI);
    if (o.m !== null) near(Math.hypot(...project('omni_radtan', [Math.sin(t), 0, Math.cos(t)], OMNI)), o.m, 'omni');
    near(o.hit, Math.sin(t) / (Math.cos(t) + OMNI.xi), 'omni plane');
    if (s.m !== null) near(hitOnPlane(s, s.planeZ), s.hit, 'hitOnPlane on its own plane');
    near(hitOnPlane(e, 1 + (1 - e.centre[1])), 2 * e.hit, 'hitOnPlane scales with distance');
  }
});

test('the UCM figure values are the stereographic projection, not the EUCM fit', () => {
  for (const d of [45, 90, 100]) {
    const t = d * DEG, want = 2 * Math.tan(t / 2);
    assert.ok(Math.abs(hitOnPlane(eucmConstruction(t, UCM), 1) - want) < 1e-12, `construction at ${d}°`);
    assert.ok(Math.abs(unitRadius('eucm', t, UCM) - want) < 1e-12, `radius at ${d}°`);
    assert.ok(Math.abs(unitRadius('eucm', t) - want) > 1e-3, `differs from the EUCM fit at ${d}°`);
  }
});

test('the timing example: row delay, clock offset and a rigid pair', () => {
  assert.equal(EX.rowDelay(0), 0);
  assert.equal(EX.rowDelay(EX.height), EX.readout);
  assert.equal(EX.start, EX.frame + EX.offset);
  assert.equal(EX.angle(0), -EX.angle(1));
  for (const f of [0, 0.3, 1]) {
    const pose = EX.rigPose(f);
    const [x0, y0, , , x1, y1] = pose.rays.match(/-?[\d.]+(?:e-?\d+)?/g).map(Number);
    assert.ok(Math.abs(Math.hypot(x1 - x0, y1 - y0) - EX.baseline) < 1e-9, `baseline at ${f}`);
    assert.ok(pose.transform.endsWith(`rotate(${EX.angle(f)})`));
    assert.deepEqual(pose.labels, [`rotate(${-EX.angle(f)})`, `rotate(${-EX.angle(f)} ${EX.baseline} 0)`]);
  }
});

test('unit-slope radii start like tan and agree across the four fits of the one lens', () => {
  for (const m of ['pinhole_radtan', 'kb4', 'eucm', 'double_sphere', 'omni_radtan']) {
    const h = 1e-5 * DEG;
    assert.ok(Math.abs(unitRadius(m, h) / h - 1) < 1e-6, `${m} slope at the axis`);
  }
  // the focal length the double sphere and omni fits keep in xi: fx * slope0 is the kb4 fx within 0.2 %
  assert.ok(Math.abs((DS_FX * slope0('double_sphere')) / KB4_FX - 1) < 2e-3);
  assert.ok(Math.abs((OMNI_FX * slope0('omni_radtan')) / KB4_FX - 1) < 2e-3);
  // same lens: in pixels the four curves stay within a few px of kb4 up to 95°
  for (let d = 5; d <= 95; d += 5) {
    const kb = KB4_FX * radius('kb4', d * DEG);
    for (const [m, fx] of [['eucm', 382.1866454013325], ['double_sphere', DS_FX], ['omni_radtan', OMNI_FX]])
      assert.ok(Math.abs(fx * radius(m, d * DEG) - kb) < 5, `${m} at ${d}°: ${fx * radius(m, d * DEG)} px vs kb4 ${kb} px`);
  }
});

test('domain edges: pinhole stops at 90°, kb4 goes past it, the fold and peaks are where expected', () => {
  assert.equal(radius('pinhole_radtan', 90.01 * DEG), null);   // at 90.000° cos is 6e-17 > 0, as in MVIS
  assert.equal(radius('equidistant', 95 * DEG), null);
  assert.ok(radius('kb4', 105 * DEG) > radius('kb4', 90 * DEG));
  assert.equal(tanRadius(90 * DEG), null);
  const fold = radiusPeak('kb4');
  assert.ok(fold === null || fold > 110 * DEG, 'the TUM-VI kb4 fit does not fold inside the plot');
  for (const m of ['eucm', 'double_sphere']) {
    const pk = radiusPeak(m);
    assert.ok(pk !== null && pk > 110 * DEG, `${m}: radius peaks past the plot`);
  }
  assert.equal(sampleCurve((t) => t, 110, 0.5).length, 221);
});

test('svg helpers', () => {
  assert.equal(fmt(-0.0001), '0');
  assert.equal(fmt(12.345, 2), '12.35');
  assert.equal(path([[0, 0], [1, 1], null, [2, 2], [3, 3]]), 'M0,0L1,1M2,2L3,3');
  assert.equal(path([[0, 0], [1, 500]], { x0: 0, y0: 0, x1: 10, y1: 10 }), 'M0,0');
  assert.equal(svgId('double_sphere', 'arrow'), 'mf-double-sphere-arrow');
  assert.ok(PARAMS.kb4 === KB4);
});
