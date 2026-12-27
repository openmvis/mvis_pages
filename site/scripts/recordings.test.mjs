// The download table logic (src/components/recordings.mjs): rows, columns, labels, totals and click names.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { table, labels, clickName, setsUnder, results, versionText, gb, runs, groups } from '../src/components/recordings.mjs';

const f = (path, form, set, recording, bytes = 10) => ({ path, form, set, recording, bytes, url: `u/${path}` });

test('a column is drawn only if some recording has that form; a missing file is an empty cell', () => {
  const t = table([
    f('v/a_lite.bag', 'lite', 'v', 'a'), f('v/full/a.bag', 'full', 'v', 'a', 50), f('v/full/b.bag', 'full', 'v', 'b', 40),
    f('v/april.yaml', '', '', ''), f('w/full/c.bag', 'full', 'w', 'c'),
  ], 'v');
  assert.deepEqual(t.cols, ['lite', 'full']);                      // no ROS 2 or raw column, the default form first
  assert.equal(t.count, 2);
  assert.equal(t.rows[1].cells.lite, undefined);                   // b has no lite file: a dash
  assert.deepEqual(t.totals, { lite: 10, full: 90 });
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
  assert.throws(() => table([f('v/full/a.bag', 'full', 'v', 'a')], 'nope'), /no recordings \* of nope/);
});

test('a prefix keeps one group of a shared folder: the Looper arm, chessboard and circle-grid takes', () => {
  const files = JSON.parse(readFileSync(new URL('../public/downloads/community.json', import.meta.url))).files;
  const t = (prefix) => table(files, 'looper-insight9/data', prefix);
  const [arm, board, board10, dots] = ['looper_robot_arm_', 'looper_chessboard_0', 'looper_chessboard_1', 'looper_dotboard_'].map(t);
  assert.deepEqual([arm.count, board.count, board10.count, dots.count], [2, 4, 1, 3]);
  assert.deepEqual(board.rows.map((r) => r.label), ['01', '02', '03', '04']);
  assert.throws(() => table(files, 'looper-insight9/data', 'looper_hand_'), /no recordings looper_hand_\* of/);
});

test('a sweep is in order of its offsets', () => {
  const t = table(['+0ms', '-10ms', '+2ms', '-2ms', '+10ms'].map((o) => f(`s/x_tga_${o}.bag`, 'full', 's', `x_tga_${o}`)), 's');
  assert.deepEqual(t.rows.map((r) => r.label), ['-10ms', '-2ms', '+0ms', '+2ms', '+10ms']);
});

test('clicks keep the folded tables\' names; ROS 2 gets its own', () => {
  assert.equal(clickName('datasets', f('v/a_lite.bag', 'lite')), 'dl-datasets-v');
  assert.equal(clickName('datasets', f('v/full/a_raw.bag', 'raw')), 'dl-datasets-v/full');
  assert.equal(clickName('datasets', f('v/a_lite.mcap', 'ros2')), 'dl-datasets-v-ros2');
});

test('the published list draws the three VI-Rig tables with their forms', () => {
  const files = JSON.parse(readFileSync(new URL('../public/downloads/datasets.json', import.meta.url))).files;
  assert.deepEqual(table(files, 'virig-4imus-4cams').cols, ['lite', 'ros2', 'full', 'raw']);
  assert.deepEqual(table(files, 'virig-4imus-3cams').cols, ['lite', 'ros2', 'full']);
  assert.deepEqual(table(files, 'virig-4imus-3cams-aruco').cols, ['full']);
  assert.equal(table(files, 'virig-4imus-4cams').count, 15);
});

test('a device folder gives one table per recording folder: Insta360 X6 two, the others one', () => {
  const files = JSON.parse(readFileSync(new URL('../public/downloads/community.json', import.meta.url))).files;
  assert.deepEqual(setsUnder(files, 'insta360-x6'), ['insta360-x6', 'insta360-x6/both-lenses-1920']);
  assert.deepEqual(setsUnder(files, 'xq20'), ['xq20/data']);
  assert.deepEqual(table(files, 'xq20/data').cols, ['lite', 'full']);
  assert.deepEqual(setsUnder(files, 'no-such-device'), []);
});

test('the Results column: none without results; the common version once, the others per result', () => {
  const rows = [{ recording: 'a' }, { recording: 'b' }, { recording: 'c' }];
  const map = { 'community/x/data': { page: '', rows: {
    a: [{ label: 'full', result: 'r1', config: 'c1', version: '0.4.0' }, { label: 'lite', result: 'r2', config: 'c2', version: '0.4.4' }],
    b: [{ label: '', result: 'r3', config: 'c3', version: '0.4.0' }],
  } } };
  assert.equal(results(map, 'community', 'y/data', rows), null);
  assert.equal(results({ 'community/x/data': { page: '', rows: {} } }, 'community', 'x/data', rows), null);
  const r = results(map, 'community', 'x/data', rows);
  assert.equal(r.version, '0.4.0');
  assert.deepEqual(r.marks, { '0.4.4': '1' });                      // the other version gets the first mark
  assert.deepEqual(r.byRow.map((e) => e.length), [2, 1, 0]);
  assert.equal(versionText(''), 'version not recorded');
  assert.equal(versionText('main 02e58594'), 'OpenMVIS main 02e58594');
});

test('every recording in recording_results.json is a row of a download table', () => {
  const map = JSON.parse(readFileSync(new URL('../src/data/recording_results.json', import.meta.url), 'utf8'));
  for (const [key, s] of Object.entries(map)) {
    const [repo, ...set] = key.split('/');
    const list = JSON.parse(readFileSync(new URL(`../public/downloads/${repo}.json`, import.meta.url), 'utf8')).files;
    const names = new Set(list.filter((f) => f.set === set.join('/')).map((f) => f.recording));
    for (const [rec, entries] of Object.entries(s.rows)) {
      assert.ok(names.has(rec), `${key}: ${rec} is not in the ${repo} list`);
      for (const e of entries) assert.ok(e.config.includes('/blob/main/') && (e.result === '' ? s.page : e.result.includes('/tree/main/')), `${key} ${rec}`);
    }
  }
});

test('every datasets folder a device page shows exists in the download list', () => {
  const extra = JSON.parse(readFileSync(new URL('../src/data/device-datasets.json', import.meta.url), 'utf8'));
  const list = JSON.parse(readFileSync(new URL('../public/downloads/datasets.json', import.meta.url), 'utf8')).files;
  for (const [dev, folders] of Object.entries(extra)) {
    if (dev.startsWith('_')) continue;
    for (const d of folders) assert.ok(list.some((f) => f.path.startsWith(d + '/')), `${dev}: ${d}`);
  }
});

test('sizes: GB, two decimals under 1, one under 10, whole above; no 1.00', () => {
  assert.deepEqual([93.9e6, 926.7e6, 997e6, 1.04e9, 5.25e9, 9.96e9, 27.8e9].map(gb),
    ['0.09', '0.93', '1.0', '1.0', '5.3', '10', '28']);
});

test('runs: one unnamed run is open / yaml; several keep their names; leaderboard runs share one open', () => {
  const e = (label, result, version = 'v') => ({ label, result, config: `c-${label}`, version });
  assert.deepEqual(runs([e('', 'r')], 'P'), { res: [{ href: 'r', text: 'open', version: 'v' }], cfg: [{ href: 'c-', text: 'yaml' }], paired: true });
  const two = runs([e('', 'r1'), e('device run', 'r2', 'old')], 'P');
  assert.deepEqual(two.res.map((x) => x.text), ['main', 'device']);
  assert.deepEqual(two.cfg.map((x) => x.text), ['main', 'device']);
  assert.deepEqual(runs([e('Kalibr IMU model', 'r')], 'P').res[0].text, 'Kalibr');
  const lb = runs([e('T1', ''), e('T2', '')], 'P');
  assert.deepEqual(lb.res, [{ href: 'P', text: 'open', version: 'v' }]);
  assert.deepEqual(lb.cfg.map((x) => x.text), ['T1', 'T2']);
  const mixed = runs([e('T6', ''), e('T6c t265', ''), e('device run', 'r', 'old')], 'P');
  assert.deepEqual(mixed.res.map((x) => [x.href, x.text]), [['P', 'results'], ['r', 'device']]);
  assert.equal(mixed.cfg.length, 3);
  assert.equal(mixed.paired, false);
  assert.deepEqual(runs([], 'P'), { res: [], cfg: [], paired: true });
});

test('grouping by kind: MGC splits into camera, IMU and magnetometer, labels as id over the rest', () => {
  const files = JSON.parse(readFileSync(new URL('../public/downloads/datasets.json', import.meta.url))).files;
  const t = table(files, 'converted/monado_mgc');
  const g = groups(t.rows, 'kind');
  assert.deepEqual(g.map((x) => [x.name, x.rows.length]), [['Camera calibration', 12], ['IMU calibration', 12], ['Magnetometer', 4]]);
  assert.deepEqual([g[0].rows[1].id, g[0].rows[1].sub], ['MGC02', 'camcalib02 · take 1']);
  assert.equal(g.flatMap((x) => x.rows).length, t.count);           // no row lost
  assert.equal(t.rows[g[1].rows[0].index].recording, g[1].rows[0].recording);
  assert.deepEqual(groups(t.rows).map((x) => [x.name, x.rows.length]), [['', 28]]);
  assert.deepEqual(groups([{ recording: 'zed_only', label: 'zed_only' }], 'kind').map((x) => x.name), ['Other']);
  assert.throws(() => groups(t.rows, 'size'), /unknown group rule/);
});
