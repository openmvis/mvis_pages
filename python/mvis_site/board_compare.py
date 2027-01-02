"""/benchmark/boards/: one camera calibrated once per board pattern, and how far the answers lie apart.

Reads <root>/<run folder>/cam_imu/cam_imu.json (SETS names each board's run folder and recording date) and writes
the page's JSON and its figure.
Only numbers and board ids leave a result file: its input, mvisdb, diagnostics and board blocks hold paths.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import yaml

from . import lint

VERSION = 2  # 2: each row carries its recording date, and the spreads are per recording date
# (folder id, label, short label for the figure, points, what is measured: corner | dot, coded, pattern image)
BOARDS = (
    ("aprilgrid", "AprilGrid 6×6", "AprilGrid", 144, "corner", True, "aprilgrid_6x6_2560x1440.png"),
    ("charuco", "ChArUco 14×9", "ChArUco", 104, "corner", True, "charuco_14x9_2560x1440.png"),
    ("chessboard", "Chessboard 10×7", "Chessboard", 54, "corner", False, "chessboard_10x7_2560x1440.png"),
    ("dot", "Circle grid 5×7", "Circles", 35, "dot", False, "dotboard_5x7_2560x1440.png"),
    ("dot_big", "Circle grid 5×7, big dots", "Big circles", 35, "dot", False, "dotboard_5x7_big_2560x1440.png"),
    ("coded12x7", "Size-coded dots 12×7", "Coded 12×7", 84, "dot", True, "coded_dotboard_12x7_2560x1440.png"),
    ("coded15x8", "Size-coded dots 15×8", "Coded 15×8", 120, "dot", True, "coded_dotboard_15x8_2560x1440.png"),
    ("coded20x11", "Size-coded dots 20×11", "Coded 20×11", 220, "dot", True, "coded_dotboard_20x11_2560x1440.png"),
    ("hollow12x7", "Hollow-coded dots 12×7", "Hollow 12×7", 84, "dot", True, "hollow_dotboard_12x7_2560x1440.png"),
    ("hollow15x8", "Hollow-coded dots 15×8", "Hollow 15×8", 120, "dot", True, "coded_dotboard_hollow_15x8_2560x1440.png"),
    ("hollow20x11", "Hollow-coded dots 20×11", "Hollow 20×11", 220, "dot", True, "coded_dotboard_hollow_20x11_2560x1440.png"),
)
_FIRST, _HOLLOW, _RETAKE = "board_comparison_20261228", "hollow_boards_20261231", "board_retakes_20270101"
# The only folders ever read: per camera, board id -> (run folder under the results folder, recording date).
# Boards of one camera with the same date were recorded on the same day; a spread never crosses days, and a day
# with one board has no spread and no mean line.
# "repeats": another take of a board of that camera, for the page's text only: no table row, no figure mark, no spread.
SETS = {
    "i9": {"camera": "stereo camera", "runs": {
        "coded12x7": (f"{_FIRST}/i9_main/coded12x7", "2026-12-28"),
        "hollow12x7": (f"{_HOLLOW}/h12x7", "2026-12-31"), "hollow15x8": (f"{_HOLLOW}/h15x8_r2", "2026-12-31"),
        "hollow20x11": (f"{_HOLLOW}/h20x11", "2026-12-31"),
        **{b: (f"{_RETAKE}/i9_{b}", "2027-01-01") for b in ("aprilgrid", "charuco", "chessboard", "dot", "dot_big", "coded15x8", "coded20x11")}},
        "repeats": {"hollow12x7": ("hollow_board_20261230/a", "2026-12-30")}},
    "x6": {"camera": "360° camera", "runs": {
        **{b: (f"{_FIRST}/x6_main/{b}", "2026-12-28") for b in ("charuco", "coded20x11")},
        **{b: (f"{_RETAKE}/x6_{b}", "2027-01-01") for b in ("aprilgrid", "dot", "dot_big", "coded12x7", "coded15x8")},
        # one accelerometer state in every row; the takes of the day before, in the other state, are the repeats
        **{b: (f"{_RETAKE}/x6app_{b}", "2027-01-02") for b in ("chessboard", "hollow15x8", "hollow20x11")},
        "hollow12x7": ("hollow_board_20261230/x6", "2026-12-30")},
        "repeats": {b: (f"{_RETAKE}/x6e_{b}", "2027-01-01") for b in ("chessboard", "hollow15x8", "hollow20x11")}},
}
REQUIRED = "i9"  # every board of this set must be solved, or nothing is written
DECIMALS = {"fx": 2, "cx": 2, "cy": 2, "baseline_mm": 2, "colour_mm": 2, "t_ga_ms": 3, "td_ms": 3, "readout_ms": 2, "median_px": 3, "rms_px": 3, "cam_rms_px": 3}
PER_CAM = ("fx", "cx", "cy", "td_ms", "readout_ms", "cam_rms_px")
# figure panels: (key, camera index or None, title)
PANELS = (("fx", 0, "Left focal length (px)"), ("baseline_mm", None, "Stereo baseline (mm)"), ("t_ga_ms", None, "Gyro–accel time offset (ms)"))
COLOUR = {"corner": "#2a78d6", "dot": "#eb6834"}
MAX_RMS_PX = 5.0  # a run above this, in total or on one camera, is not shown as a result
THUMB_W = 480


def run_dir(root: Path, set_id: str, board: str) -> Path:
    """The folder of one board's run under the results folder."""
    return Path(root) / SETS[set_id]["runs"][board][0]


def read_run(path: Path) -> dict | None:
    """One cam_imu.json as a dict; None when the board has no result file. The rolling-shutter readout time of each
    camera is not in that file: it comes from cam_imu_calib.yaml next to it, as readout_ms (0 for a global shutter)."""
    path = Path(path)
    if not path.is_file():
        return None
    run, calib = json.loads(path.read_text()), path.with_name("cam_imu_calib.yaml")
    if calib.is_file():
        run["readout_ms"] = [1e3 * float(c["rolling_shutter_readout"]) for c in yaml.safe_load(calib.read_text())["cameras"]]
    return run


def status(run: dict | None) -> str:
    """The ok flag alone is not a verdict: a solve also needs every shown number present and finite, at least one
    point, and an RMS error of at most MAX_RMS_PX in total and on each camera."""
    if run is None:
        return "no result"
    if run.get("ok") is not True:
        return "no valid solve"
    try:
        v = board_values(run)
    except (KeyError, IndexError, TypeError):  # a missing field, fewer than two cameras, a null value
        return "no valid solve"
    nums = [x for val in v.values() for x in (val if isinstance(val, list) else [val])]
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in nums):
        return "no valid solve"
    return "solved" if v["n_corners"] > 0 and max(v["rms_px"], *v["cam_rms_px"]) <= MAX_RMS_PX else "no valid solve"


def board_values(run: dict) -> dict:
    """The unrounded numbers of one solved run. Baseline is the distance between the first two cameras;
    colour_mm, with a third camera, is its distance to the first."""
    cams = run["cams"]
    third = {"colour_mm": math.dist(cams[0]["p_CinI_mm"], cams[2]["p_CinI_mm"])} if len(cams) > 2 else {}
    return {**third, "fx": [c["intr"][0] for c in cams], "cx": [c["intr"][2] for c in cams], "cy": [c["intr"][3] for c in cams],
            "baseline_mm": math.dist(cams[0]["p_CinI_mm"], cams[1]["p_CinI_mm"]), "t_ga_ms": run["t_ga_ms"],
            "td_ms": [c["td_ms"] for c in cams], "readout_ms": [run["readout_ms"][i] for i in range(len(cams))], "median_px": run["reproj_median_px"], "rms_px": run["reproj_rms_px"],
            "cam_rms_px": [c["reproj"] for c in cams], "n_corners": run["reproj_n_corners"]}


def rounded(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        d = DECIMALS.get(k)
        out[k] = v if d is None else [round(x, d) + 0.0 for x in v] if isinstance(v, list) else round(v, d) + 0.0  # + 0.0: no -0.0
    return out


def load_set(root: Path, set_id: str, which: str = "runs") -> list[dict]:
    """One row per board of the set (which="repeats": per repeat take), in page order, each with its recording date.
    Unsolved boards carry their status and no numbers. A results folder that holds none of the set's folders stops
    the export: it is not the same as boards that are not solved yet."""
    runs = SETS[set_id][which]
    if not runs:
        return []
    if not any((Path(root) / Path(folder).parts[0]).is_dir() for folder, _ in runs.values()):
        raise SystemExit(f"no {set_id} folder under the results folder")
    rows = []
    for bid, label, short, points, kind, coded, _ in BOARDS:
        if bid not in runs:
            continue
        run = read_run(Path(root) / runs[bid][0] / "cam_imu" / "cam_imu.json")
        row = {"board": bid, "label": label, "short": short, "points": points, "kind": kind, "coded": coded,
               "date": runs[bid][1], "status": status(run)}
        if row["status"] == "solved":
            row.update(board_values(run))
        rows.append(row)
    return rows


def by_date(rows: list[dict]) -> dict[str, list[dict]]:
    """The rows of each recording date, oldest date first, page order within a date."""
    return {d: [r for r in rows if r["date"] == d] for d in sorted({r["date"] for r in rows})}


def _value(row: dict, key: str, cam: int | None):
    return row[key] if cam is None else row[key][cam]


def spread(rows: list[dict], key: str, cam: int | None = None) -> dict | None:
    """min, max, range and n of one value over the solved rows given (one recording day); None with fewer than two.
    The range is taken from the rounded ends, so the three published numbers agree."""
    xs = [_value(r, key, cam) for r in rows if r["status"] == "solved"]
    if len(xs) < 2:
        return None
    d = DECIMALS[key]
    lo, hi = round(min(xs), d), round(max(xs), d)
    return {"min": lo, "max": hi, "range": round(hi - lo, d), "n": len(xs)}


def spreads(rows: list[dict]) -> dict:
    """Recording date -> the spread of every value over that date's solved rows; dates with fewer than two are left out."""
    out = {}
    for date, day in by_date(rows).items():
        solved = [r for r in day if r["status"] == "solved"]
        if len(solved) < 2:
            continue
        n_cam = min(len(r["fx"]) for r in solved)
        out[date] = {k: [spread(day, k, i) for i in range(n_cam)] if k in PER_CAM else spread(day, k)
                     for k in DECIMALS if all(k in r for r in solved)}          # colour_mm: only with a third camera
    return out


def build(root: Path) -> dict:
    sets = {}
    for sid, s in SETS.items():
        rows = load_set(root, sid)
        sets[sid] = {"camera": s["camera"], "rows": [rounded(r) for r in rows], "spread": spreads(rows),
                     "repeats": [rounded(r) for r in load_set(root, sid, "repeats")]}
    return {"version": VERSION, "sets": sets}


def check_public(text: str, figure: str = "") -> list[str]:
    """Problems that stop the export: a local path or login name anywhere, a banned word in the JSON's strings or the figure."""
    return [*lint.refusals(text + figure), *lint.public_problems(lint.process_strings(text)), *lint.public_problems(figure)]


def dumps(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, allow_nan=False) + "\n"


def _num(v: float, dec: int) -> str:
    """A number for the figure, with a true minus sign as in the page's table."""
    return f"{v:.{dec}f}".replace("-", "−")


def _ticks(lo: float, hi: float, n: int = 5) -> tuple[list[float], int]:
    """About n round tick values that enclose lo..hi, and the decimals they need."""
    if hi <= lo:
        lo, hi = lo - 0.5, lo + 0.5
    raw = (hi - lo) / (n - 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw * (1 - 1e-9))
    dec = max(0, -math.floor(math.log10(step) + 1e-9))
    first = math.floor(lo / step + 1e-9)
    last = math.ceil(hi / step - 1e-9)
    return [round(i * step, dec) for i in range(first, last + 1)], dec


def panel_svg(rows: list[dict], key: str, cam: int | None, title: str, x0: float, width: float) -> str:
    """One panel: a column per board, a mark per solved board (circle = corner board, square = dot-centre board).
    The boards of one recording date stand together under their date (month-day), with a grey line at their mean
    when the date has more than one solved board."""
    top, bottom, left = 62, 250, 50
    groups = by_date(rows)
    rows = [r for g in groups.values() for r in g]
    xs = [_value(r, key, cam) for r in rows if r["status"] == "solved"]
    ticks, dec = _ticks(min(xs), max(xs))
    lo, hi = ticks[0], ticks[-1]
    y = lambda v: bottom - (v - lo) / (hi - lo) * (bottom - top)
    xa, xb = x0 + left, x0 + width - 10
    col = (xb - xa) / len(rows)
    o = [f'<text x="{(xa + xb) / 2:.1f}" y="26" text-anchor="middle" fill="#888" font-weight="600">{title}</text>']
    for t in ticks:
        o.append(f'<line x1="{xa:.1f}" x2="{xb:.1f}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#888" stroke-opacity="0.3"/>'
                 f'<text x="{xa - 8:.1f}" y="{y(t) + 4:.1f}" text-anchor="end" fill="#888">{_num(t, dec)}</text>')
    i0 = 0
    for date, g in groups.items():
        ga, gb = xa + i0 * col, xa + (i0 + len(g)) * col
        i0 += len(g)
        if len(groups) > 1:
            o.append(f'<text x="{(ga + gb) / 2:.1f}" y="50" text-anchor="middle" fill="#888" font-size="11">{date[5:]}</text>')
            if gb < xb - 1:
                o.append(f'<line x1="{gb:.1f}" x2="{gb:.1f}" y1="{top - 6}" y2="{bottom}" stroke="#888" stroke-dasharray="3 3"/>')
        gx = [_value(r, key, cam) for r in g if r["status"] == "solved"]
        if len(gx) > 1:
            mean = sum(gx) / len(gx)
            o.append(f'<line x1="{ga + 3:.1f}" x2="{gb - 3:.1f}" y1="{y(mean):.1f}" y2="{y(mean):.1f}" stroke="#888" stroke-width="2">'
                     f'<title>Mean, {date}: {_num(mean, DECIMALS[key])}</title></line>')
    for i, r in enumerate(rows):
        cx = xa + (i + 0.5) * col
        o.append(f'<text x="{cx:.1f}" y="{bottom + 16}" transform="rotate(-45 {cx:.1f} {bottom + 16})" text-anchor="end" '
                 f'fill="#888" font-size="12">{r["short"]}</text>')
        if r["status"] != "solved":
            continue
        v = _value(r, key, cam)
        tip = f'<title>{r["label"]}: {_num(v, DECIMALS[key])}</title>'
        if r["kind"] == "dot":
            o.append(f'<rect x="{cx - 5:.1f}" y="{y(v) - 5:.1f}" width="10" height="10" fill="{COLOUR["dot"]}">{tip}</rect>')
        else:
            o.append(f'<circle cx="{cx:.1f}" cy="{y(v):.1f}" r="5.5" fill="{COLOUR["corner"]}">{tip}</circle>')
    return "".join(o)


def figure_svg(rows: list[dict]) -> str:
    """The stereo-camera figure: one panel per entry of PANELS, side by side, and a key for the two mark shapes."""
    w, n = 320, len(PANELS)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w * n} 372" font-family="system-ui,sans-serif" font-size="13">'
         f"<title>{len(rows)} board patterns on one stereo camera: focal length, baseline and gyro–accel time offset</title>"]
    o += [panel_svg(rows, key, cam, title, i * w, w) for i, (key, cam, title) in enumerate(PANELS)]
    mid = w * n / 2
    o.append(f'<circle cx="{mid - 240:.1f}" cy="356" r="5.5" fill="{COLOUR["corner"]}"/>'
             f'<text x="{mid - 228:.1f}" y="360.5" fill="#888">corner board</text>'
             f'<rect x="{mid - 115:.1f}" y="351" width="10" height="10" fill="{COLOUR["dot"]}"/>'
             f'<text x="{mid - 98:.1f}" y="360.5" fill="#888">dot-centre board</text>'
             f'<line x1="{mid + 40:.1f}" x2="{mid + 64:.1f}" y1="356" y2="356" stroke="#888" stroke-width="2"/>'
             f'<text x="{mid + 72:.1f}" y="360.5" fill="#888">mean of one recording date</text>')
    return "".join(o) + "</svg>\n"


def export(root: Path, out_json: Path, out_svg: Path) -> list[Path]:
    """Write the page's JSON and figure. Refuses when a board of the REQUIRED set has no valid solve, and when the
    output holds a path, a login name or a banned word."""
    data = build(root)
    rows = data["sets"][REQUIRED]["rows"]
    bad = [r["board"] for r in rows + data["sets"][REQUIRED]["repeats"] if r["status"] != "solved"]  # the page quotes the repeats too
    if bad:
        raise SystemExit(f"refusing to write: {REQUIRED} has no valid solve for {', '.join(bad)}")
    text, fig = dumps(data), figure_svg(rows)
    problems = check_public(text, fig)
    if problems:
        raise SystemExit(f"refusing to write: {problems}")
    for path, body in ((Path(out_json), text), (Path(out_svg), fig)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    return [Path(out_json), Path(out_svg)]


def thumbnails(src: Path, out: Path) -> list[Path]:
    """The page's board pictures: each generated pattern image of BOARDS as a grey THUMB_W px wide <board id>.png."""
    from PIL import Image

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for b in BOARDS:
        im = Image.open(Path(src) / b[-1]).convert("L")
        im.resize((THUMB_W, round(THUMB_W * im.height / im.width)), Image.LANCZOS).save(out / f"{b[0]}.png", optimize=True)
        written.append(out / f"{b[0]}.png")
    return written
