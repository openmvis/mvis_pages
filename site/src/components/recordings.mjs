// The download table of one recording set: one row per recording, one column per form (full, lite, ROS 2, raw).
// Plain JS so the node tests (scripts/components.test.mjs) can call it; RecordingTable.astro draws it.
// Rows and columns come from the download list's `form`, `set` and `recording` fields (python/mvis_site/downloads.py).

// The default form first (stage 3c, 2026-12-10): lite, then its ROS 2 copy, then full and raw.
export const FORMS = ['lite', 'ros2', 'full', 'raw'];
export const HEAD = { full: 'Full', lite: 'Lite', ros2: 'ROS 2', raw: 'Raw' };

// A size in a table cell: GB with the unit in the column head. Two decimals under 1 GB, one under 10, whole above
// (0.93, 1.5, 28); 0.997 GB is 1.0, not 1.00.
export function gb(bytes) {
  const v = bytes / 1e9;
  if (v < 0.995) return v.toFixed(2);
  if (v < 9.95) return v.toFixed(1);
  return v.toFixed(0);
}

const natural = (a, b) => a.localeCompare(b, 'en', { numeric: true });

// The row labels: the recording names with the part all of them share cut off, cut only at "_" and never to empty
// (one recording keeps its whole name). "4imus_4cams_01".."15" -> "01".."15".
export function labels(names) {
  if (names.length < 2) return names.slice();
  const parts = names.map((n) => n.split('_'));
  let k = 0;
  while (parts.every((p) => p.length > k + 1 && p[k] === parts[0][k])) k++;
  return parts.map((p) => p.slice(k).join('_'));
}

// What a click on a cell is counted as: the folder the file sits in, as the folded tables counted it, so the counts
// go on; ROS 2 links get their own name.
export const clickName = (repo, f) =>
  `dl-${repo}-${f.path.slice(0, f.path.lastIndexOf('/'))}${f.form === 'ros2' ? '-ros2' : ''}`;

// The recording sets under one top folder of a repository (a device folder in calibench-vi/community), in natural order.
export const setsUnder = (files, folder) =>
  [...new Set(files.filter((f) => f.folder === folder && f.form).map((f) => f.set))].sort(natural);

// { cols, rows: [{ label, recording, cells: {form: file} }], totals: {form: bytes}, count }
// A column is there only if some row has a file for it. `prefix` keeps only the recordings whose name starts with it,
// for groups that share a folder (Looper's arm and chessboard takes). Throws when nothing is left, so a page cannot
// show an empty table.
export function table(files, set, prefix = '') {
  const byRec = new Map();
  for (const f of files) {
    if (f.set !== set || !f.form || !f.recording.startsWith(prefix)) continue;
    if (!byRec.has(f.recording)) byRec.set(f.recording, {});
    byRec.get(f.recording)[f.form] = f;
  }
  if (!byRec.size) throw new Error(`no recordings ${prefix}* of ${set} in the download list (run export_downloads.py?)`);
  const names = [...byRec.keys()].sort(natural);
  const cols = FORMS.filter((c) => names.some((n) => byRec.get(n)[c]));
  const lab = labels(names);
  const rows = names.map((n, i) => ({ label: lab[i], recording: n, cells: byRec.get(n) }));
  // a sweep's labels are signed offsets ("-50ms" .. "+50ms"): in order of value, not of text
  if (rows.every((r) => /^[+-]\d/.test(r.label))) rows.sort((a, b) => parseFloat(a.label) - parseFloat(b.label));
  const totals = Object.fromEntries(cols.map((c) => [c, rows.reduce((s, r) => s + (r.cells[c]?.bytes ?? 0), 0)]));
  return { cols, rows, totals, count: rows.length };
}

// The Result and Config columns (datasets cleanup stages 3b, 3c): per row, the MVIS results of that recording from
// site/src/data/recording_results.json (python/mvis_site/recording_results.py). Returns null when no row has one, so
// the table draws no columns. `version` is the OpenMVIS version most results in the table name, printed once under
// the table; a result made with another version gets that version's mark (`marks`: 1, 2, ..., drawn as <sup>, since
// the math check bans Unicode superscripts outside KaTeX).
export const versionText = (v) => (v ? `OpenMVIS ${v}` : 'version not recorded');

export function results(map, repo, set, rows) {
  const s = map[`${repo}/${set}`];
  if (!s) return null;
  const byRow = rows.map((r) => s.rows[r.recording] ?? []);
  if (!byRow.some((e) => e.length)) return null;
  const count = new Map();
  for (const e of byRow.flat()) count.set(e.version, (count.get(e.version) ?? 0) + 1);
  const version = [...count.entries()].sort((a, b) => b[1] - a[1])[0][0];
  const marks = {};
  for (const v of count.keys()) if (v !== version) marks[v] = String(Object.keys(marks).length + 1);
  return { page: s.page, byRow, version, marks };
}

// The runs of one row as short links for the Result and Config columns: { res: [{href, text, version}],
// cfg: [{href, text}] }. One unnamed run: "open" and "yaml". Several: the run names, an unnamed one as "main", with
// " run" and " IMU model" cut ("device run" -> "device"). Runs with no result folder of their own (the leaderboard
// sets) all link the results page, so they share one Result link there ("open", or "results" beside runs that have
// their own folder) and keep their names on the configs. `paired`: res[k] and cfg[k] are the same run (no shared link),
// so a narrow table can show them on one line.
export function runs(entries, page) {
  const name = (e) => e.label.replace(/ (run|IMU model)$/, '') || (entries.length > 1 ? 'main' : '');
  const cfg = entries.map((e) => ({ href: e.config, text: name(e) || 'yaml' }));
  const board = entries.filter((e) => !e.result);
  const own = entries.filter((e) => e.result).map((e) => ({ href: e.result, text: name(e) || 'open', version: e.version }));
  if (!board.length) return { res: own, cfg, paired: true };
  return { res: [{ href: page, text: own.length ? 'results' : 'open', version: board[0].version }, ...own], cfg, paired: false };
}

// Grouping of a long set (stage 3c): `kind` splits the rows by the kind word in the recording name, under a heading
// per kind, in this order; the row label becomes the id ("MGC02") over the rest ("camcalib02 · take 1"). Rows of no
// known kind go last under "Other". Without a rule: one group with no heading.
const KINDS = [['camcalib', 'Camera calibration'], ['imucalib', 'IMU calibration'], ['magcalib', 'Magnetometer']];
export function groups(rows, rule) {
  if (!rule) return [{ name: '', rows: rows.map((r, i) => ({ ...r, index: i })) }];
  if (rule !== 'kind') throw new Error(`unknown group rule ${rule}`);
  const kind = (r) => KINDS.find(([k]) => r.recording.includes(k))?.[1] ?? 'Other';
  const split = (r) => {
    const m = r.recording.match(/^([^_]+)_(.+?)(?:_(\d+))?$/);
    return m ? { id: m[1], sub: m[3] ? `${m[2]} · take ${m[3]}` : m[2] } : { id: r.label, sub: '' };
  };
  const out = [...KINDS.map(([, n]) => n), 'Other'].map((name) => ({
    name, rows: rows.map((r, i) => ({ ...r, index: i, ...split(r) })).filter((r) => kind(r) === name),
  }));
  return out.filter((g) => g.rows.length);
}
