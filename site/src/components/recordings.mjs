// The download table of one recording set: one row per recording, one column per form (full, lite, ROS 2, raw).
// Plain JS so the node tests (scripts/components.test.mjs) can call it; RecordingTable.astro draws it.
// Rows and columns come from the download list's `form`, `set` and `recording` fields (python/mvis_site/downloads.py).

export const FORMS = ['full', 'lite', 'ros2', 'raw'];
export const HEAD = { full: 'Full', lite: 'Lite', ros2: 'ROS 2', raw: 'Raw' };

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

// The Results column (datasets cleanup stage 3b): per row, the MVIS results of that recording from
// site/src/data/recording_results.json (python/mvis_site/recording_results.py). Returns null when no row has one, so
// the table draws no column. `version` is the OpenMVIS version most results in the table name, printed once under
// the table; a result shows its own version only when it differs. `mixed` tells whether any does.
export const versionText = (v) => (v ? `OpenMVIS ${v}` : 'version not recorded');

export function results(map, repo, set, rows) {
  const s = map[`${repo}/${set}`];
  if (!s) return null;
  const byRow = rows.map((r) => s.rows[r.recording] ?? []);
  if (!byRow.some((e) => e.length)) return null;
  const count = new Map();
  for (const e of byRow.flat()) count.set(e.version, (count.get(e.version) ?? 0) + 1);
  const version = [...count.entries()].sort((a, b) => b[1] - a[1])[0][0];
  return { page: s.page, byRow, version, mixed: count.size > 1 };
}
