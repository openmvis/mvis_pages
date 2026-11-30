"""Small photos for the homepage device band: one 360×240 WebP per device page, plus the VI-Rig, and each photo's
background tone, so the band shows dark backgrounds first, then light grey, then white (user, 2026-11-29).

    python site/scripts/export_home_devices.py      # writes site/public/media/home-devices/<slug>.webp
                                                    # and site/src/data/home-tone.json
"""
import json
from pathlib import Path

from PIL import Image, ImageOps

SITE = Path(__file__).resolve().parents[1]
OUT = SITE / "public/media/home-devices"
TONE = SITE / "src/data/home-tone.json"
SIZE = (360, 240)


def sources() -> dict[str, Path]:
    """slug -> full-size photo: every device card, and the VI-Rig photo."""
    out = {"virig": SITE / "src/assets/vi_rig.jpg"}
    for f in sorted((SITE / "src/data/sensors").glob("*.json")):
        out[f.stem] = SITE / "public" / json.loads(f.read_text())["card"]["image"].lstrip("/")
    return out


def thumb(src: Path, dst: Path) -> None:
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    ImageOps.fit(im, SIZE, Image.LANCZOS).save(dst, "WEBP", quality=72, method=6)


def tone(im: Image.Image) -> int:
    """0 dark, 1 light grey, 2 white: the median grey level of the photo's 3-pixel border."""
    g = im.convert("L")
    w, h = g.size
    px = g.load()
    edge = sorted([px[x, y] for x in range(w) for y in (0, 1, 2, h - 3, h - 2, h - 1)]
                  + [px[x, y] for y in range(h) for x in (0, 1, 2, w - 3, w - 2, w - 1)])
    med = edge[len(edge) // 2]
    return 0 if med < 128 else 1 if med < 230 else 2


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, src in sources().items():
        thumb(src, OUT / f"{slug}.webp")
        print(slug, (OUT / f"{slug}.webp").stat().st_size)
    tones = {f.stem: tone(Image.open(f)) for f in sorted(OUT.glob("*.webp"))}
    TONE.write_text(json.dumps(tones, indent=1) + "\n", encoding="utf-8")
