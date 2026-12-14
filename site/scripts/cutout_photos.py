"""Cut device photos out of their background, so the card's theme plate shows behind them (white in light, dark grey
with a glow in dark). Writes python/data/photos/<slug>.webp (800x533, transparent) and replaces each copy of it under
site/public/media/{sensors,examples}/*/; then run export_home_devices.py for the homepage band.

Needs rembg with SAM (not part of the site build): conda create -n rembg python=3.11 && pip install "rembg[cpu]".

    python site/scripts/cutout_photos.py vi-rig tum-vi-rig      # named photos
    python site/scripts/cutout_photos.py                        # every photo in python/data/photos/cutout_prompts.json

Mask: SAM, one prompt per part (python/data/photos/cutout_prompts.json), or isnet when a photo has no prompts; a source
that is already transparent keeps its own alpha. Source:
python/data/photos/cutout_src/<slug>.jpg when present (1600 wide), else python/data/photos/<slug>.jpg|png.
Then: drop specks, fill small enclosed holes, closed-form matting in a thin band at the edge, unmix the old background
from edge pixels, and fit to the card. A side the photo itself crops stays on the card edge.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pymatting import estimate_alpha_cf, estimate_foreground_ml
from rembg import new_session, remove
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
PHOTOS = ROOT / "python/data/photos"
PUBLIC = ROOT / "site/public/media"
PROMPTS = {k: v for k, v in json.loads((PHOTOS / "cutout_prompts.json").read_text()).items() if not k.startswith("_")}
WORK, W, H, MARGIN, BAND = 1600, 800, 533, 0.06, 3


def source(slug: str) -> Image.Image:
    """RGB, or RGBA when the file is already cut out (a maker PNG with transparency)."""
    f = PHOTOS / "cutout_src" / f"{slug}.jpg"
    if not f.exists():
        f = next(p for p in (PHOTOS / f"{slug}.jpg", PHOTOS / f"{slug}.png") if p.exists())
    im = ImageOps.exif_transpose(Image.open(f))
    has_alpha = "A" in im.getbands() or "transparency" in im.info
    im = im.convert("RGBA") if has_alpha else im.convert("RGB")
    if has_alpha and np.asarray(im)[..., 3].min() == 255:
        im = im.convert("RGB")
    return im.resize((WORK, round(im.height * WORK / im.width)), Image.LANCZOS)


def mask(im: Image.Image, spec: dict | None, sam) -> np.ndarray:
    if spec is None:
        return np.asarray(remove(im, session=new_session("isnet-general-use"), only_mask=True)) > 127
    prep, m = sam.prepare_image(im), np.zeros((im.height, im.width), bool)
    for op, box, pos, neg in spec["parts"]:
        marks = [{"type": "rectangle", "label": 0, "data": [v * 2 for v in box]}] if box else []
        marks += [{"type": "point", "label": 1, "data": [x * 2, y * 2]} for x, y in pos]
        marks += [{"type": "point", "label": 0, "data": [x * 2, y * 2]} for x, y in neg]
        part = np.asarray(prep.predict(sam_prompt=marks)[0]) > 127
        m = m | part if op == "+" else m & ~part
    for x0, y0, x1, y1 in spec.get("fill", []):
        m[y0:y1, x0:x1] = True
    for x0, y0, x1, y1 in spec.get("erase", []):
        m[y0:y1, x0:x1] = False
    return m


def clean(m: np.ndarray, hole: int) -> np.ndarray:
    lab, n = ndi.label(m)
    sizes = ndi.sum(m, lab, range(1, n + 1))
    m = np.isin(lab, 1 + np.nonzero(sizes >= 0.003 * sizes.max())[0])      # specks
    holes = ndi.binary_fill_holes(m) & ~m
    lab, n = ndi.label(holes)
    if n:
        m |= np.isin(lab, 1 + np.nonzero(ndi.sum(holes, lab, range(1, n + 1)) <= hole)[0])
    return m


def matte(im: Image.Image, m: np.ndarray) -> np.ndarray:
    """RGBA in 0..1: alpha from closed-form matting in a BAND-px strip along the edge, colours with the background unmixed."""
    img = np.asarray(im).astype(np.float64) / 255
    fg, bg = ndi.binary_erosion(m, iterations=BAND), ~ndi.binary_dilation(m, iterations=BAND)
    tri = np.full(m.shape, 0.5)
    tri[fg], tri[bg] = 1.0, 0.0
    ys, xs = np.nonzero(tri == 0.5)
    y0, y1, x0, x1 = max(ys.min() - 8, 0), ys.max() + 9, max(xs.min() - 8, 0), xs.max() + 9
    alpha = tri.copy()
    alpha[y0:y1, x0:x1] = estimate_alpha_cf(img[y0:y1, x0:x1], tri[y0:y1, x0:x1]).clip(0, 1)
    alpha[fg], alpha[bg] = 1, 0
    return np.dstack([estimate_foreground_ml(img, alpha).clip(0, 1), alpha])


def card(rgba: np.ndarray) -> Image.Image:
    ys, xs = np.nonzero(rgba[..., 3] > 0.02)
    t0, t1, l0, l1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    cut = {"top": t0 <= 1, "bottom": t1 >= rgba.shape[0] - 1, "left": l0 <= 1, "right": l1 >= rgba.shape[1] - 1}
    im = Image.fromarray((rgba[t0:t1, l0:l1] * 255).round().astype(np.uint8))
    s = min(W * (1 - MARGIN * (2 - cut["left"] - cut["right"])) / im.width,
            H * (1 - MARGIN * (2 - cut["top"] - cut["bottom"])) / im.height)
    if cut["left"] and cut["right"] and (cut["top"] or cut["bottom"]):     # span the cropped axis, trim the other
        s = W / im.width                                                   # from its cropped side
    elif cut["top"] and cut["bottom"] and (cut["left"] or cut["right"]):
        s = H / im.height
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    if im.height > H:
        im = im.crop((0, im.height - H, im.width, im.height) if cut["top"] else (0, 0, im.width, H))
    if im.width > W:
        im = im.crop((im.width - W, 0, im.width, im.height) if cut["left"] else (0, 0, W, im.height))
    pick = lambda a, b, size, room: 0 if a and not b else room - size if b and not a else (room - size) // 2
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(im, (pick(cut["left"], cut["right"], im.width, W), pick(cut["top"], cut["bottom"], im.height, H)))
    return out


if __name__ == "__main__":
    sam = new_session("sam")
    for slug in sys.argv[1:] or list(PROMPTS):
        spec = PROMPTS.get(slug)
        im = source(slug)
        if im.mode == "RGBA":
            # already cut out: keep its alpha. Converting to RGB would bring back what the maker hid under
            # alpha 0 (alg-avs111c: a floor reflection, which isnet then cut as a ragged band under the device)
            out = card(np.asarray(im).astype(np.float64) / 255)
        else:
            out = card(matte(im, clean(mask(im, spec, sam), spec["hole"] if spec else 300)))
        dst = PHOTOS / f"{slug}.webp"
        out.save(dst, "WEBP", quality=88, method=6, alpha_quality=100)
        copies = [p for p in PUBLIC.glob(f"*/*/{slug}.webp") if p.parts[-3] in ("sensors", "examples")]
        for p in copies:
            p.write_bytes(dst.read_bytes())
        print(slug, "->", dst.name, "+", len(copies), "copies")
