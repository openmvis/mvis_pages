"""Rolling-shutter readout clip for the homepage 360° camera band.

A real fisheye frame is built up row by row. The image height is drawn as a time axis: a horizontal guide line
every millisecond of readout, matched by a ruler on the side away from the board. A line sweeps from the top row
to the bottom row, slowed down; rows it has passed show the new frame, rows below still show the previous frame,
dimmed. Guides turn from dashed to solid once read, and each board tag gets a dot when its row is read, so the
board fills in row by row. A badge gives how far the camera turns during one readout (from the gyro).

Pure numpy + Pillow (the CI has no OpenCV); site/scripts/render_readout_video.py feeds the frames and runs ffmpeg.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

BLUE = (96, 165, 250)        # sky-400: time now (line, pill, read guides, progress)
AMBER = (255, 200, 80)       # board (the front lens's colour on the site)
WHITE = (255, 255, 255)
BOX = (8, 12, 20, 190)       # backing for text, so guide lines never cross letters
OLD_DIM = 0.45               # brightness of rows not read yet (still the previous frame)
RULER = 0.14                 # ruler width, share of the frame


@dataclass(frozen=True)
class Timing:
    readout_ms: float = 14.565   # solved readout, top row to bottom row (scene meta)
    fps: int = 30
    lead_s: float = 0.4          # still frame before the sweep
    sweep_s: float = 3.0         # the readout, slowed down
    hold_s: float = 1.0          # finished frame after the sweep

    @property
    def n_frames(self) -> int:
        return round((self.lead_s + self.sweep_s + self.hold_s) * self.fps)

    @property
    def slowdown(self) -> float:
        return self.sweep_s * 1000.0 / self.readout_ms


@dataclass(frozen=True)
class Board:
    uv: np.ndarray               # (n, 2) detected corners in the new frame, image px
    tags: np.ndarray             # (m, 2) tag centres
    deg_per_readout: float       # camera rotation during one readout


def row_time_ms(row: float, height: int, readout_ms: float) -> float:
    """Readout time of an image row, 0 at the top row, readout_ms at the bottom edge."""
    return readout_ms * row / height


def line_row(k: int, height: int, tm: Timing) -> float:
    """Image row the readout line is on in video frame k: -1 before the sweep, height after it."""
    t = k / tm.fps - tm.lead_s
    if t < 0:
        return -1.0
    return min(height, height * t / tm.sweep_s)


def compose(old: np.ndarray, new: np.ndarray, row: float) -> np.ndarray:
    """Rows above `row` from `new`, the rest from `old` dimmed (row < 0: all old, row >= height: all new)."""
    if old.shape != new.shape:
        raise ValueError(f"frame shapes differ: {old.shape} vs {new.shape}")
    out = old.astype(np.float32) * OLD_DIM
    r = int(np.clip(np.ceil(row), 0, old.shape[0]))
    out[:r] = new[:r]
    return out.round().clip(0, 255).astype(np.uint8)


def guide_rows(height: int, readout_ms: float, step_ms: float = 1.0) -> list[tuple[float, float]]:
    """(ms, row) of a guide every step_ms, without the top edge (0 ms) and strictly inside the image."""
    out, i = [], 1
    while i * step_ms < readout_ms:
        out.append((i * step_ms, i * step_ms / readout_ms * height))
        i += 1
    return out


def tag_centres(ids, uv) -> np.ndarray:
    """Mean of each AprilTag's detected corners (corner id // 4 = tag id), in tag-id order."""
    ids = np.asarray(ids, int)
    uv = np.asarray(uv, float).reshape(-1, 2)
    if ids.size != len(uv) or ids.size == 0:
        raise ValueError("need one id per corner, at least one corner")
    return np.array([uv[ids // 4 == g].mean(0) for g in np.unique(ids // 4)])


def ruler_right(uv, width: int) -> bool:
    """Ruler on the right unless the board sits right of the image centre."""
    return float(np.asarray(uv, float).reshape(-1, 2)[:, 0].mean()) < width / 2


def clamp(y: float, half: float, size: float) -> float:
    """Keep a box of half-height `half` centred at y inside 0..size."""
    return min(max(y, half), size - half)


def degrees_per_readout(t: np.ndarray, gyro: np.ndarray, t0: float, readout_s: float) -> float:
    """Mean gyro rate over [t0, t0 + readout] times the readout, in degrees. gyro is (n, 3) rad/s."""
    m = (t >= t0) & (t <= t0 + readout_s)
    if not m.any():
        raise ValueError("no gyro samples in the readout window")
    return float(np.degrees(np.linalg.norm(gyro[m].mean(0)) * readout_s))


def _font(px: int, bold: bool = False):
    names = ["Inter-SemiBold.otf", "DejaVuSans-Bold.ttf"] if bold else ["Inter-Medium.otf", "DejaVuSans.ttf"]
    for d in ("/usr/share/fonts/opentype/inter/", "/usr/share/fonts/truetype/inter/", "/usr/share/fonts/truetype/dejavu/"):
        for n in names:
            try:
                return ImageFont.truetype(d + n, px)
            except OSError:
                continue
    return ImageFont.load_default(px)          # Pillow >= 10.1: a scalable bundled font, so CI needs no system fonts


def render_frame(old: np.ndarray, new: np.ndarray, k: int, tm: Timing, board: Board, size: int) -> Image.Image:
    """Video frame k at size × size. old/new are square greyscale frames of the same size."""
    h = old.shape[0]
    s, z = size / h, size / 800                       # image px -> video px; layout unit (sizes tuned at 800)
    row = line_row(k, h, tm)
    yl = max(row, 0) * s
    img = Image.fromarray(compose(old, new, row)).convert("RGB").resize((size, size), Image.LANCZOS).convert("RGBA")
    ov = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    right = ruler_right(board.uv, h)
    rw = RULER * size
    x0, x1 = (size - rw, size) if right else (0, rw)
    gx0, gx1 = (0, x0) if right else (x1, size)       # guide area
    inner, sg = (x0, 1) if right else (x1, -1)        # ruler edge facing the image, and the way into the ruler
    an = "l" if right else "r"
    d.rectangle([x0, 0, x1, size], fill=(10, 14, 22, 180))

    # guides: dashed white until read, then solid blue; ticks on the ruler
    for ms, gr in guide_rows(h, tm.readout_ms):
        y, major, read = gr * s, round(ms) % 5 == 0, gr <= row
        w = round((5 if major else 4) * z)
        if read:
            d.line([(gx0, y), (gx1, y)], fill=BLUE + (230 if major else 170,), width=w)
        else:
            dash, x = 16 * z, gx0
            while x < gx1:
                d.line([(x, y), (min(x + dash, gx1), y)], fill=WHITE + (150 if major else 120,), width=w)
                x += 2 * dash
        d.line([(inner, y), (inner + sg * (30 if major else 16) * z, y)], fill=WHITE + (240 if read else 150,), width=w)
    if row > 0:
        xa, xb = sorted([inner, inner + sg * 7 * z])
        d.rectangle([xa, 0, xb, yl], fill=BLUE + (255,))   # progress bar

    fl, tx = _font(round(36 * z), True), inner + sg * 40 * z
    if yl > 110 * z:                                        # the pill covers "0" and "ms" near the top
        d.text((tx, 6 * z), "0", font=fl, fill=WHITE + (235,), anchor=an + "t")
        d.text((tx, 60 * z), "ms", font=_font(round(32 * z)), fill=(210, 210, 210, 235), anchor=an + "t")
    for ms in (5, 10):
        d.text((tx, ms / tm.readout_ms * size), str(ms), font=fl, fill=WHITE + (235,), anchor=an + "m")
    if yl < size - 90 * z:                                  # the pill takes over the end label
        d.text((tx, size - 6 * z), f"{tm.readout_ms:.1f}", font=fl, fill=WHITE + (235,), anchor=an + "d")

    # board: amber span on the ruler, a dot per tag once its row is read, first/last row times
    top, bot = float(board.uv[:, 1].min()), float(board.uv[:, 1].max())
    if row > top:
        xa, xb = sorted([inner + sg * 16 * z, inner + sg * 25 * z])
        d.rectangle([xa, top * s, xb, min(row, bot) * s], fill=AMBER + (255,))
    r = 8 * z
    for u, v in board.tags:
        if v <= row:
            d.ellipse([u * s - r, v * s - r, u * s + r, v * s + r], fill=AMBER + (255,), outline=(0, 0, 0, 220), width=max(1, round(2 * z)))
    ft = _font(round(36 * z), True)

    def label(u, v, txt, dy):
        w = d.textlength(txt, font=ft) + 22 * z
        xa = min(max(u + 12 * z, gx0 + 6 * z), gx1 - w - 6 * z)
        d.rounded_rectangle([xa, v + dy - 25 * z, xa + w, v + dy + 25 * z], 9 * z, fill=BOX)
        d.text((xa + w / 2, v + dy), txt, font=ft, fill=AMBER + (255,), anchor="mm")
    if row >= top:
        u, v = board.uv[np.argmin(board.uv[:, 1])] * s
        label(u, v, f"{row_time_ms(top, h, tm.readout_ms):.1f} ms", -38 * z)
    if row >= bot:
        u, v = board.uv[np.argmax(board.uv[:, 1])] * s
        label(u, v, f"{row_time_ms(bot, h, tm.readout_ms):.1f} ms", 38 * z)

    # readout line, "previous frame" chip under it, time pill on the ruler
    if 0 <= row < h:
        d.rectangle([gx0, yl - 3 * z, gx1, yl + 3 * z], fill=BLUE + (255,))
        if yl < size - 230 * z:
            fp, txt = _font(round(40 * z)), "previous frame"
            w = d.textlength(txt, font=fp) + 22 * z
            bx = gx0 + 14 * z
            d.rounded_rectangle([bx, yl + 12 * z, bx + w, yl + 62 * z], 9 * z, fill=BOX)
            d.text((bx + w / 2, yl + 37 * z), txt, font=fp, fill=(205, 205, 205, 255), anchor="mm")
    pw, ph = 104 * z, 50 * z
    py = clamp(yl, ph / 2 + 2 * z, size)
    px = x1 - 4 * z - pw if right else x0 + 4 * z
    d.rounded_rectangle([px, py - ph / 2, px + pw, py + ph / 2], 11 * z, fill=BLUE + (255,))
    d.text((px + pw / 2, py), f"{row_time_ms(max(row, 0), h, tm.readout_ms):.1f}", font=_font(round(34 * z), True),
           fill=(8, 18, 36, 255), anchor="mm")

    # badge in the guide area, away from the ruler
    fb = _font(round(36 * z), True)
    txt = f"camera turns about {board.deg_per_readout:.0f}° per readout"
    w = d.textlength(txt, font=fb) + 32 * z
    bx = gx0 + 14 * z if right else gx1 - 14 * z - w
    d.rounded_rectangle([bx, size - 76 * z, bx + w, size - 14 * z], 11 * z, fill=BOX)
    d.text((bx + w / 2, size - 45 * z), txt, font=fb, fill=WHITE + (255,), anchor="mm")
    return Image.alpha_composite(img, ov).convert("RGB")
