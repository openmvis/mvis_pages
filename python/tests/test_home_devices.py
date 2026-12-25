"""Homepage device band: every device page has its small photo, the photos stay small, and they are cut out."""
import json
from pathlib import Path

from PIL import Image

SITE = Path(__file__).resolve().parents[2] / "site"
THUMBS = SITE / "public/media/home-devices"


def test_every_device_page_has_a_home_photo():
    slugs = {f.stem for f in (SITE / "src/data/sensors").glob("*.json")} | {"virig"}
    have = {f.stem for f in THUMBS.glob("*.webp")}
    assert slugs - have == set(), "run python site/scripts/export_home_devices.py"
    assert have - slugs == set(), "photo for a device page that is gone"


def test_home_photos_stay_small():
    assert sum(f.stat().st_size for f in THUMBS.glob("*.webp")) < 160_000   # 153 kB with the XGRIDS Lixel K2 (2026-12-24)
    for f in (SITE / "src/data/sensors").glob("*.json"):
        assert json.loads(f.read_text())["card"]["maker"]


def test_device_photos_are_cut_out():
    """A photo with its own background would hide the card's theme plate (white in light, dark grey in dark).
    Covers the homepage thumbnails, the device cards and headers, and the example cards."""
    cards = [SITE / "public" / json.loads(f.read_text())["card"]["image"].lstrip("/") for f in (SITE / "src/data/sensors").glob("*.json")]
    assert all(c.suffix == ".webp" for c in cards), "device photos are cut-outs: python site/scripts/cutout_photos.py <slug>"
    photos = [*THUMBS.glob("*.webp"), *(SITE / "public/media/sensors").glob("*/*.webp"), *(SITE / "public/media/examples").glob("*/*.webp")]
    assert len(photos) > 50
    for f in photos:
        im = Image.open(f)
        assert im.mode == "RGBA" and im.getchannel("A").getextrema()[0] == 0, f"{f.name}: make a transparent cut-out first"
