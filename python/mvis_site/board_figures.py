"""Figures of the board guide that show what each field of a `board:` block measures, one per board type.

    python3 site/scripts/make_board_figures.py        (needs the calibration toolbox with the hollow board importable)

Each figure is a small board with dimension lines labelled by the config field; the pattern comes from the toolbox's
print generator (mvis.boards.vector.board_shapes), so a figure shows what the toolbox draws for the block beside it.
Writes site/public/media/guides/board-setup/board-fields-<id>.svg and site/src/data/boards/fields.json (the block of
each figure, line by line, with the colour role of its key). The files are committed: the site build needs no toolbox.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

COUNT, LENGTH, NAME = "#1565c0", "#c2410c", "#6d28d9"      # rows / cols; sizes in metres; names and codes
ROLE = {COUNT: "count", LENGTH: "length", NAME: "name"}
BOARD_W = 360                                               # px the pattern is drawn wide
ML, MT, MR, MB = 112, 50, 250, 92                           # margins for the labels
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


class Fig:
    """A board drawn from MVIS's shapes, with dimension lines on top. Coordinates given in metres."""

    def __init__(self, block: dict):
        from mvis.boards.vector import board_shapes
        self.shapes, self.W, self.H, _ = board_shapes(block, marks=False)
        self.k = BOARD_W / self.W
        self.w, self.h = ML + BOARD_W + MR, MT + self.H * self.k + MB
        self.items: list[str] = []

    def X(self, x): return ML + x * self.k
    def Y(self, y): return MT + y * self.k

    # -- drawing ---------------------------------------------------------------------------------------------
    def _line(self, x0, y0, x1, y1, c, w=1.6, dash=None, halo=True):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        if halo:
            self.items.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#fff" '
                              f'stroke-width="{w + 3}" stroke-linecap="round"/>')
        self.items.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{c}" '
                          f'stroke-width="{w}"{d} stroke-linecap="round"/>')

    def _text(self, x, y, key, c, note="", anchor="start"):
        t = f'<tspan font-weight="700" fill="{c}">{html.escape(key)}</tspan>'
        if note:
            t += f'<tspan fill="#444" font-family="system-ui, sans-serif" dx="6">{html.escape(note)}</tspan>'
        self.items.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="12.5" font-family="{FONT}" '
                          f'text-anchor="{anchor}" paint-order="stroke" stroke="#fff" stroke-width="3">{t}</text>')

    def hdim(self, x0, x1, key, c, note="", level=0, y_from=None, top=False, anchor="middle", dx=0):
        """Horizontal dimension from x0 to x1 (m): below the board, or above it with top=True."""
        edge = self.Y(0) if top else self.Y(self.H)
        y = edge - 16 - 22 * level if top else edge + 16 + 30 * level
        a, b = self.X(x0), self.X(x1)
        for x in (a, b):                                    # extension lines back to what is measured
            self._line(x, self.Y(y_from) if y_from is not None else edge, x, y, c, 0.9, "3 3", halo=y_from is not None)
            self._line(x, y - 5, x, y + 5, c)
        self._line(a, y, b, y, c)
        tx = {"middle": (a + b) / 2, "start": a, "end": b}[anchor] + dx
        self._text(tx, y - 7 if top else y + 17, key, c, note, anchor)

    def vdim(self, y0, y1, key, c, note="", level=0, x_from=None, left=False, dy=0):
        """Vertical dimension from y0 to y1 (m): right of the board, or left of it with left=True."""
        edge = self.X(0) if left else self.X(self.W)
        x = edge - 16 - 22 * level if left else edge + 16 + 24 * level
        a, b = self.Y(y0), self.Y(y1)
        for y in (a, b):
            self._line(self.X(x_from) if x_from is not None else edge, y, x, y, c, 0.9, "3 3", halo=x_from is not None)
            self._line(x - 5, y, x + 5, y, c)
        self._line(x, a, x, b, c)
        if left:
            self._text(x - 9, (a + b) / 2 + 4 + dy, key, c, note, "end")
        else:
            self._text(x + 10, (a + b) / 2 + 4 + dy, key, c, note)

    def callout(self, x, y, key, c, note="", ty=None):
        """A leader from a point of the board (m) to a label in the right margin at height ty (px)."""
        px, py = self.X(x), self.Y(y)
        tx, ty = self.X(self.W) + 26, py if ty is None else ty
        self.items.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{c}" stroke="#fff" stroke-width="1.5"/>')
        self._line(px, py, tx - 6, ty, c, 1.2)
        self._text(tx, ty + 4, key, c, note)

    def note(self, y, key, c, note=""):
        """A label in the right margin at height y (m), without a leader."""
        self._text(self.X(self.W) + 26, self.Y(y) + 4, key, c, note)

    def mark(self, x, y, c=COUNT, r=4.5):
        self.items.append(f'<circle cx="{self.X(x):.1f}" cy="{self.Y(y):.1f}" r="{r}" fill="{c}" stroke="#fff" '
                          'stroke-width="1.6"/>')

    def digit(self, x, y, s, fill):
        self.items.append(f'<text x="{self.X(x):.1f}" y="{self.Y(y) + 4.5:.1f}" font-size="13" font-weight="700" '
                          f'font-family="{FONT}" text-anchor="middle" fill="{fill}">{s}</text>')

    def svg(self, title: str) -> str:
        body = []
        for sh in self.shapes:
            g = "#000" if sh[-1] == 0.0 else "#fff"
            if sh[0] == "rect":
                body.append(f'<rect x="{self.X(sh[1]):.2f}" y="{self.Y(sh[2]):.2f}" width="{sh[3] * self.k + 0.3:.2f}" '
                            f'height="{sh[4] * self.k + 0.3:.2f}" fill="{g}" shape-rendering="crispEdges"/>')
            else:
                body.append(f'<circle cx="{self.X(sh[1]):.2f}" cy="{self.Y(sh[2]):.2f}" r="{sh[3] * self.k / 2:.2f}" fill="{g}"/>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w:.0f} {self.h:.0f}" role="img" '
                f'aria-label="{html.escape(title)}"><rect width="100%" height="100%" rx="10" fill="#fff"/>'
                + "".join(body) + "".join(self.items) + "</svg>")


# -- the seven boards ------------------------------------------------------------------------------------------
def apriltag():
    t, sp = 0.088, 0.3
    b = dict(board_type="apriltag", rows=2, cols=3, tag_size=t, tag_spacing=sp, tag_family="t36h11")
    f, g = Fig(b), sp * t
    x = lambda c: g + c * (t + g)
    f.hdim(x(0), x(2) + t, "cols: 3", COUNT, "tags across", top=True)
    f.vdim(x(0), x(1) + t, "rows: 2", COUNT, left=True)
    f.hdim(x(0), x(0) + t, "tag_size", LENGTH, "black edge to black edge", anchor="start")
    f.vdim(x(0) + t, x(1), "tag_spacing × tag_size", LENGTH, "the gap", x_from=x(2) + t)
    f.callout(x(2) + 0.62 * t, x(0) + 0.3 * t, "tag_family", NAME, "the tags' bit pattern", ty=f.Y(x(0) + 0.1 * t))
    return b, f, "AprilGrid"


def chessboard():
    s = 0.03
    b = dict(board_type="chessboard", rows=3, cols=5, square_size=s)
    f = Fig(b)
    for i in range(1, 6):
        for j in range(1, 4):
            f.mark(i * s, j * s)
    f.hdim(s, 5 * s, "cols: 5", COUNT, "inner corners", top=True, y_from=s)
    f.vdim(s, 3 * s, "rows: 3", COUNT, left=True, x_from=s)
    f.hdim(0, s, "square_size", LENGTH, "one square", anchor="start")
    return b, f, "Chessboard"


def charuco():
    s, m = 0.04, 0.03
    b = dict(board_type="charuco", rows=4, cols=5, square_size=s, marker_size=m, aruco_dict="DICT_5X5_250")
    f = Fig(b)
    black = {(round(sh[2] / s), round(sh[1] / s)) for sh in f.shapes if sh[0] == "rect" and abs(sh[3] - s) < 1e-9}
    white = [r for r in range(4) if (r, 4) not in black]          # squares of the last column that hold a marker
    r0, r1 = white[0], white[-1]
    i = (s - m) / 2
    f.hdim(0, 5 * s, "cols: 5", COUNT, "squares", top=True)
    f.vdim(0, 4 * s, "rows: 4", COUNT, left=True)
    f.hdim(0, s, "square_size", LENGTH, "one square", anchor="start")
    f.vdim(r1 * s + i, r1 * s + i + m, "marker_size", LENGTH, "one marker", x_from=4 * s + i + m)
    f.callout(4 * s + s / 2, r0 * s + s / 2, "aruco_dict", NAME, "the markers' dictionary", ty=f.Y(r0 * s + 0.2 * s))
    return b, f, "ChArUco"


def aruco():
    m, g = 0.04, 0.01
    b = dict(board_type="aruco", rows=2, cols=3, marker_size=m, marker_separation=g, aruco_dict="DICT_6X6_250")
    f = Fig(b)
    f.hdim(0, f.W, "cols: 3", COUNT, "markers across", top=True)
    f.vdim(0, f.H, "rows: 2", COUNT, left=True)
    f.hdim(0, m, "marker_size", LENGTH, "one marker", anchor="start")
    f.vdim(m, m + g, "marker_separation", LENGTH, "the gap")
    f.callout(2 * (m + g) + 0.6 * m, 0.3 * m, "aruco_dict", NAME, "the markers' dictionary", ty=f.Y(0.1 * m))
    return b, f, "ArUco grid"


def dotboard():
    s, d = 0.02, 0.01
    b = dict(board_type="dotboard", rows=5, cols=3, square_size=s, dot_diameter=d)
    f, h = Fig(b), d / 2
    f.hdim(0, 4 * s + d, "cols: 3", COUNT, "dots in one row", top=True)
    f.vdim(0, f.H, "rows: 5", COUNT, "odd", left=True)
    f.hdim(h, h + 2 * s, "2 × square_size", LENGTH, "dot to dot in one row", anchor="start", dx=5)
    f.hdim(h, h + s, "square_size", LENGTH, "sideways shift of the next row", level=1, anchor="start", dx=5)
    f.vdim(h, h + s, "square_size", LENGTH, "row to row", x_from=4 * s + d)
    f.vdim(3 * s, 3 * s + d, "dot_diameter", LENGTH)
    return b, f, "Circle grid"


CODE = ("101110", "000110", "000011", "010100")           # a corner of the shipped 12 x 7 code, for the figures


def _coded(hollow: bool):
    s, dl, ds = 0.03, 0.0192, 0.012
    b = dict(board_type="coded_dotboard", rows=4, cols=6, square_size=s, dot_diameter=dl, code="\n".join(CODE))
    b.update(dict(code_kind="hollow", hole_diameter=dl / 2) if hollow else dict(dot_diameter_small=ds))
    f, h = Fig(b), dl / 2
    for r in range(4):
        for c in range(6):
            bit = int(CODE[r][c])
            f.digit(c * s + h, r * s + h, bit, NAME if (hollow and bit) else "#fff")
    f.hdim(0, 5 * s + dl, "cols: 6", COUNT, "dots across", top=True)
    f.vdim(0, f.H, "rows: 4", COUNT, left=True)
    f.hdim(h, h + s, "square_size", LENGTH, "centre to centre", anchor="start")
    big = [r for r in range(4) if CODE[r][5] == "1"][0]            # a 1 and a 0 in the last column
    small = [r for r in range(4) if CODE[r][5] == "0"][0]
    if hollow:
        f.vdim(small * s, small * s + dl, "dot_diameter", LENGTH, "every dot")
        f.vdim(big * s + h / 2, big * s + h + h / 2, "hole_diameter", LENGTH, "the hole of a ring")
        f.note(f.H - 0.2 * h, "code", NAME, "1 = ring, 0 = solid dot")
    else:
        f.vdim(big * s, big * s + dl, "dot_diameter", LENGTH, "a large dot")
        f.vdim(small * s + h - ds / 2, small * s + h + ds / 2, "dot_diameter_small", LENGTH, x_from=5 * s + h + ds / 2)
        f.note(f.H - 0.2 * h, "code", NAME, "1 = large dot, 0 = small")
    return b, f


def coded():
    b, f = _coded(False)
    return b, f, "Size-coded dots"


def hollow():
    b, f = _coded(True)
    return b, f, "Hollow-coded dots"


# -- the block beside each figure ----------------------------------------------------------------------------------
KIND = {"rows": COUNT, "cols": COUNT, "tag_size": LENGTH, "square_size": LENGTH, "marker_size": LENGTH,
        "marker_separation": LENGTH, "dot_diameter": LENGTH, "dot_diameter_small": LENGTH, "hole_diameter": LENGTH,
        "tag_spacing": LENGTH, "tag_family": NAME, "aruco_dict": NAME, "code": NAME, "code_kind": NAME}
NOTE = {"tag_size": "metres", "square_size": "metres", "marker_size": "metres", "marker_separation": "metres",
        "dot_diameter": "metres", "dot_diameter_small": "metres", "hole_diameter": "metres",
        "tag_spacing": "gap ÷ tag size"}
ORDER = ["board_type", "code_kind", "rows", "cols", "tag_size", "tag_spacing", "tag_family", "square_size",
         "marker_size", "marker_separation", "aruco_dict", "dot_diameter", "dot_diameter_small", "hole_diameter", "code"]
BOARDS = (hollow, coded, apriltag, charuco, aruco, chessboard, dotboard)      # page order, our pick first


def block_lines(b: dict) -> list[dict]:
    """The block as lines for the page: key, value, the key's colour role (or None) and a short comment."""
    out = []
    for k in ORDER:
        if k not in b:
            continue
        role = ROLE.get(KIND.get(k))
        if k == "code":
            out.append({"key": k, "value": "|-", "role": role, "note": None, "more": b[k].splitlines()})
            continue
        v = f"{b[k]:g}" if isinstance(b[k], float) else str(b[k])
        out.append({"key": k, "value": v, "role": role, "note": NOTE.get(k)})
    return out


def build() -> list[dict]:
    """One entry per board type: id, title, board_type, the figure (SVG text) and the block's lines."""
    out = []
    for make in BOARDS:
        b, f, title = make()
        out.append({"id": make.__name__, "title": title, "board_type": b["board_type"],
                    "svg": f.svg(f"{title}: what the fields of its board block measure"), "block": block_lines(b)})
    return out


def export(media: Path, data: Path) -> list[dict]:
    """Write the figures into `media` and the list (without the SVG text) to `data`. Returns the list."""
    rows = build()
    Path(media).mkdir(parents=True, exist_ok=True)
    for r in rows:
        r["figure"] = f"board-fields-{r['id']}.svg"
        (Path(media) / r["figure"]).write_text(r.pop("svg") + "\n")
    Path(data).parent.mkdir(parents=True, exist_ok=True)
    Path(data).write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
    return rows
