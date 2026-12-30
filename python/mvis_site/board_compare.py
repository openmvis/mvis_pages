"""/benchmark/boards/: one camera calibrated once per board pattern, and how far the answers lie apart.

Reads <root>/<run folder>/cam_imu/cam_imu.json (run_dir() says where each board's run lies) and writes the page's
JSON and its figure.
Only numbers and board ids leave a result file: its input, mvisdb, diagnostics and board blocks hold paths.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import lint

VERSION = 1
# (folder id, label, short label for the figure, points, what is measured: corner | dot, coded, pattern image)
BOARDS = (
    ("aprilgrid", "AprilGrid 6×6", "AprilGrid", 144, "corner", True, "aprilgrid_6x6_2560x1440.png"),
    ("charuco", "ChArUco 14×9", "ChArUco", 104, "corner", True, "charuco_14x9_2560x1440.png"),
    ("chessboard", "Chessboard 10×7", "Chessboard", 54, "corner", False, "chessboard_10x7_2560x1440.png"),
    ("dot", "Circle grid 5×7", "Circles", 35, "dot", False, "dotboard_5x7_2560x1440.png"),
    ("dot_big", "Circle grid 5×7, big dots", "Big circles", 35, "dot", False, "dotboard_5x7_big_2560x1440.png"),
    ("coded10x6", "Size-coded dots 10×6", "Coded 10×6", 60, "dot", True, "coded_dotboard_10x6_2560x1440.png"),
    ("coded12x7", "Size-coded dots 12×7", "Coded 12×7", 84, "dot", True, "coded_dotboard_12x7_2560x1440.png"),
    ("coded20x11", "Size-coded dots 20×11", "Coded 20×11", 220, "dot", True, "coded_dotboard_20x11_2560x1440.png"),
    ("hollow12x7", "Hollow-coded dots 12×7", "Hollow 12×7", 84, "dot", True, "hollow_dotboard_12x7_2560x1440.png"),
)
# The only folders ever read: <dir>/<board> under the results folder, except the boards of LATER.
# "skip" lists boards that were not recorded with that camera.
SETS = {"i9": {"camera": "stereo camera", "skip": (), "dir": "board_comparison_20261228/i9_main"},
        "x6": {"camera": "360° camera", "skip": ("coded10x6",), "dir": "board_comparison_20261228/x6_main"}}
# Boards recorded two days after the rest of their set: shown as a row, kept out of the spread and the figure.
LATER = {("i9", "hollow12x7"): "hollow_board_20261230/a", ("x6", "hollow12x7"): "hollow_board_20261230/x6"}
REQUIRED = "i9"  # every board of this set must be solved, or nothing is written
DECIMALS = {"fx": 2, "cx": 2, "cy": 2, "baseline_mm": 2, "colour_mm": 2, "t_ga_ms": 3, "td_ms": 3, "median_px": 3, "rms_px": 3, "cam_rms_px": 3}
PER_CAM = ("fx", "cx", "cy", "td_ms", "cam_rms_px")
# figure panels: (key, camera index or None, title)
PANELS = (("fx", 0, "Left focal length (px)"), ("baseline_mm", None, "Stereo baseline (mm)"), ("t_ga_ms", None, "Gyro–accel time offset (ms)"))
COLOUR = {"corner": "#2a78d6", "dot": "#eb6834"}
MAX_RMS_PX = 5.0  # a run above this, in total or on one camera, is not shown as a result
THUMB_W = 480


def run_dir(root: Path, set_id: str, board: str) -> Path:
    """The folder of one board's run under the results folder."""
    return Path(root) / (LATER.get((set_id, board)) or f'{SETS[set_id]["dir"]}/{board}')


def read_run(path: Path) -> dict | None:
    """One cam_imu.json as a dict; None when the board has no result file."""
    path = Path(path)
    return json.loads(path.read_text()) if path.is_file() else None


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
            "td_ms": [c["td_ms"] for c in cams], "median_px": run["reproj_median_px"], "rms_px": run["reproj_rms_px"],
            "cam_rms_px": [c["reproj"] for c in cams], "n_corners": run["reproj_n_corners"]}


def rounded(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        d = DECIMALS.get(k)
        out[k] = v if d is None else [round(x, d) + 0.0 for x in v] if isinstance(v, list) else round(v, d) + 0.0  # + 0.0: no -0.0
    return out


def load_set(root: Path, set_id: str) -> list[dict]:
    """One row per board of the set, in page order. Unsolved boards carry their status and no numbers.
    A missing set folder stops the export: it is not the same as boards that are not solved yet."""
    if not (Path(root) / SETS[set_id]["dir"]).is_dir():
        raise SystemExit(f"no {set_id} folder under the results folder")
    rows = []
    for bid, label, short, points, kind, coded, _ in BOARDS:
        if bid in SETS[set_id]["skip"]:
            continue
        run = read_run(run_dir(root, set_id, bid) / "cam_imu" / "cam_imu.json")
        row = {"board": bid, "label": label, "short": short, "points": points, "kind": kind, "coded": coded, "status": status(run)}
        if (set_id, bid) in LATER:
            row["later"] = True
        if row["status"] == "solved":
            row.update(board_values(run))
        rows.append(row)
    return rows


def same_session(rows: list[dict]) -> list[dict]:
    """The rows without the boards of LATER: what the spread and the figure are made of."""
    return [r for r in rows if not r.get("later")]


def _value(row: dict, key: str, cam: int | None):
    return row[key] if cam is None else row[key][cam]


def spread(rows: list[dict], key: str, cam: int | None = None) -> dict | None:
    """min, max, range and n of one value over the solved rows of the one session; None with fewer than two.
    The range is taken from the rounded ends, so the three published numbers agree."""
    xs = [_value(r, key, cam) for r in same_session(rows) if r["status"] == "solved"]
    if len(xs) < 2:
        return None
    d = DECIMALS[key]
    lo, hi = round(min(xs), d), round(max(xs), d)
    return {"min": lo, "max": hi, "range": round(hi - lo, d), "n": len(xs)}


def spreads(rows: list[dict]) -> dict:
    solved = [r for r in same_session(rows) if r["status"] == "solved"]
    if len(solved) < 2:
        return {}
    n_cam = min(len(r["fx"]) for r in solved)
    return {k: [spread(rows, k, i) for i in range(n_cam)] if k in PER_CAM else spread(rows, k)
            for k in DECIMALS if all(k in r for r in solved)}          # colour_mm: only with a third camera


def build(root: Path) -> dict:
    sets = {}
    for sid, s in SETS.items():
        rows = load_set(root, sid)
        sets[sid] = {"camera": s["camera"], "rows": [rounded(r) for r in rows], "spread": spreads(rows)}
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
    """One panel: a column per board, a mark per solved board (circle = corner board, square = dot-centre board),
    a grey line at the mean."""
    top, bottom, left = 44, 250, 50
    solved = [r for r in rows if r["status"] == "solved"]
    xs = [_value(r, key, cam) for r in solved]
    ticks, dec = _ticks(min(xs), max(xs))
    lo, hi = ticks[0], ticks[-1]
    y = lambda v: bottom - (v - lo) / (hi - lo) * (bottom - top)
    xa, xb = x0 + left, x0 + width - 10
    col = (xb - xa) / len(rows)
    o = [f'<text x="{(xa + xb) / 2:.1f}" y="26" text-anchor="middle" fill="#888" font-weight="600">{title}</text>']
    for t in ticks:
        o.append(f'<line x1="{xa:.1f}" x2="{xb:.1f}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#888" stroke-opacity="0.3"/>'
                 f'<text x="{xa - 8:.1f}" y="{y(t) + 4:.1f}" text-anchor="end" fill="#888">{_num(t, dec)}</text>')
    mean = sum(xs) / len(xs)
    o.append(f'<line x1="{xa:.1f}" x2="{xb:.1f}" y1="{y(mean):.1f}" y2="{y(mean):.1f}" stroke="#888" stroke-width="2">'
             f'<title>Mean: {_num(mean, DECIMALS[key])}</title></line>')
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
         "<title>Eight board patterns on one stereo camera: focal length, baseline and gyro–accel time offset</title>"]
    o += [panel_svg(rows, key, cam, title, i * w, w) for i, (key, cam, title) in enumerate(PANELS)]
    mid = w * n / 2
    o.append(f'<circle cx="{mid - 210:.1f}" cy="356" r="5.5" fill="{COLOUR["corner"]}"/>'
             f'<text x="{mid - 198:.1f}" y="360.5" fill="#888">corner board</text>'
             f'<rect x="{mid - 85:.1f}" y="351" width="10" height="10" fill="{COLOUR["dot"]}"/>'
             f'<text x="{mid - 68:.1f}" y="360.5" fill="#888">dot-centre board</text>'
             f'<line x1="{mid + 70:.1f}" x2="{mid + 94:.1f}" y1="356" y2="356" stroke="#888" stroke-width="2"/>'
             f'<text x="{mid + 102:.1f}" y="360.5" fill="#888">mean of the eight</text>')
    return "".join(o) + "</svg>\n"


def export(root: Path, out_json: Path, out_svg: Path) -> list[Path]:
    """Write the page's JSON and figure. Refuses when a board of the REQUIRED set has no valid solve, and when the
    output holds a path, a login name or a banned word."""
    data = build(root)
    rows = data["sets"][REQUIRED]["rows"]
    bad = [r["board"] for r in rows if r["status"] != "solved"]
    if bad:
        raise SystemExit(f"refusing to write: {REQUIRED} has no valid solve for {', '.join(bad)}")
    text, fig = dumps(data), figure_svg(same_session(rows))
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
