"""Rolling-shutter readout clip for the homepage 360° camera band.

A real fisheye frame is built up row by row: a line sweeps from the top to the bottom row in the solved readout
time, slowed down so a reader can follow it. Rows the line has passed show the new frame; rows below it still show
the previous frame, dimmed. A timer gives the readout time of the row under the line, and once the line has
passed the board a bracket gives the time span over which the board's rows were read.

Pure numpy + Pillow (the CI has no OpenCV); site/scripts/render_readout_video.py feeds the frames and runs ffmpeg.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

LINE = (96, 165, 250)        # sky-400: the readout line and bracket
OLD_DIM = 0.45               # brightness of rows not read yet (still the previous frame)


@dataclass(frozen=True)
class Timing:
    readout_ms: float = 14.6     # solved readout, top row to bottom row
    fps: int = 30
    lead_s: float = 0.5          # still frame before the sweep
    sweep_s: float = 3.0         # the readout, slowed down
    hold_s: float = 1.0          # finished frame after the sweep

    @property
    def n_frames(self) -> int:
        return round((self.lead_s + self.sweep_s + self.hold_s) * self.fps)

    @property
    def slowdown(self) -> float:
        return self.sweep_s * 1000.0 / self.readout_ms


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


def board_rows(uv: list[list[float]]) -> tuple[float, float]:
    """Top and bottom image rows of the detected board corners."""
    v = np.asarray(uv, float).reshape(-1, 2)[:, 1]
    if v.size == 0:
        raise ValueError("no board corners")
    return float(v.min()), float(v.max())


def _font(px: int, bold: bool = False):
    names = (["Inter-SemiBold.otf", "DejaVuSans-Bold.ttf"] if bold else ["Inter-Medium.otf", "DejaVuSans.ttf"])
    for d in ("/usr/share/fonts/opentype/inter/", "/usr/share/fonts/truetype/inter/", "/usr/share/fonts/truetype/dejavu/"):
        for n in names:
            try:
                return ImageFont.truetype(d + n, px)
            except OSError:
                continue
    return ImageFont.load_default()


def render_frame(old: np.ndarray, new: np.ndarray, k: int, tm: Timing, board: tuple[float, float], size: int) -> Image.Image:
    """Video frame k at size × size: composite, readout line, timer, board bracket. old/new are square greyscale."""
    h = old.shape[0]
    row = line_row(k, h, tm)
    img = Image.fromarray(compose(old, new, row)).convert("RGB").resize((size, size), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    s = size / h
    big, small = _font(round(size * 0.065), True), _font(round(size * 0.048))
    if 0 <= row < h:
        y = row * s
        d.rectangle([0, y - size * 0.006, size, y + size * 0.006], fill=LINE)
    t_ms = row_time_ms(max(row, 0.0), h, tm.readout_ms)
    pad = size * 0.03
    d.text((size - pad, pad), f"{t_ms:4.1f} ms", font=big, fill=(255, 255, 255), anchor="ra")
    d.text((size - pad, pad + size * 0.08), f"of {tm.readout_ms:g} ms", font=small, fill=(200, 200, 200), anchor="ra")
    d.text((pad, size - pad), f"slowed about {round(tm.slowdown, -2):.0f}×", font=small, fill=(200, 200, 200), anchor="ld")
    top, bot = board
    if row > top:
        x = size - pad - size * 0.02
        y0, y1 = top * s, min(row, bot) * s
        w = max(2, round(size * 0.005))
        d.line([(x - size * 0.02, y0), (x, y0), (x, y1), (x - size * 0.02, y1)], fill=LINE, width=w)
        if row >= bot:
            t0, t1 = row_time_ms(top, h, tm.readout_ms), row_time_ms(bot, h, tm.readout_ms)
            ym = (y0 + y1) / 2
            d.text((x - size * 0.035, ym - size * 0.035), "board", font=small, fill=(255, 255, 255), anchor="rm")
            d.text((x - size * 0.035, ym + size * 0.03), f"{t0:.1f}–{t1:.1f} ms", font=small, fill=(255, 255, 255), anchor="rm")
    return img
