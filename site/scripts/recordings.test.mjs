// The download table logic (src/components/recordings.mjs): rows, columns, labels, totals and click names.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { table, labels, clickName } from '../src/components/recordings.mjs';

const f = (path, form, set, recording, bytes = 10) => ({ path, form, set, recording, bytes, url: `u/${path}` });

test('a column is drawn only if some recording has that form; a missing file is an empty cell', () => {
  const t = table([
    f('v/a_lite.bag', 'lite', 'v', 'a'), f('v/full/a.bag', 'full', 'v', 'a', 50), f('v/full/b.bag', 'full', 'v', 'b', 40),
    f('v/april.yaml', '', '', ''), f('w/full/c.bag', 'full', 'w', 'c'),
  ], 'v');
  assert.deepEqual(t.cols, ['full', 'lite']);                      // no ROS 2 or raw column, full before lite
  assert.equal(t.count, 2);
  assert.equal(t.rows[1].cells.lite, undefined);                   // b has no lite file: a dash
  assert.deepEqual(t.totals, { full: 90, lite: 10 });
});

test('rows are in natural order and labelled by the part the names do not share', () => {
  const t = table(['10', '2', '1'].map((n) => f(`v/full/x_y_${n}.bag`, 'full', 'v', `x_y_${n}`)), 'v');
  assert.deepEqual(t.rows.map((r) => r.label), ['1', '2', '10']);
  assert.deepEqual(labels(['4imus_4cams_01', '4imus_4cams_15']), ['01', '15']);
  assert.deepEqual(labels(['april_01_t265_tga_+5ms', 'april_01_t265_tga_-5ms']), ['+5ms', '-5ms']);
  assert.deepEqual(labels(['zed_only']), ['zed_only']);           // one recording keeps its name
  assert.deepEqual(labels(['a_b', 'a_b_c']), ['b', 'b_c']);        // never cut to empty
  assert.deepEqual(labels(['MGC01_cam', 'MGC02_imu']), ['MGC01_cam', 'MGC02_imu']);
});

test('a set with no recordings stops the build', () => {
  assert.throws(() => table([f('v/full/a.bag', 'full', 'v', 'a')], 'nope'), /no recordings of nope/);
});

test('clicks keep the folded tables\' names; ROS 2 gets its own', () => {
  assert.equal(clickName('datasets', f('v/a_lite.bag', 'lite')), 'dl-datasets-v');
  assert.equal(clickName('datasets', f('v/full/a_raw.bag', 'raw')), 'dl-datasets-v/full');
  assert.equal(clickName('datasets', f('v/a_lite.mcap', 'ros2')), 'dl-datasets-v-ros2');
});

test('the published list draws the three VI-Rig tables with their forms', () => {
  const files = JSON.parse(readFileSync(new URL('../public/downloads/datasets.json', import.meta.url))).files;
  assert.deepEqual(table(files, 'virig-4imus-4cams').cols, ['full', 'lite', 'ros2', 'raw']);
  assert.deepEqual(table(files, 'virig-4imus-3cams').cols, ['full', 'lite', 'ros2']);
  assert.deepEqual(table(files, 'virig-4imus-3cams-aruco').cols, ['full']);
  assert.equal(table(files, 'virig-4imus-4cams').count, 15);
});
