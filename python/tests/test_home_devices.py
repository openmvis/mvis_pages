"""Homepage device band: every device page has its small photo, the photos stay small, and each has its tone."""
import importlib.util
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
    assert sum(f.stat().st_size for f in THUMBS.glob("*.webp")) < 150_000
    for f in (SITE / "src/data/sensors").glob("*.json"):
        assert json.loads(f.read_text())["card"]["maker"]


def test_every_photo_has_a_tone_and_tone_reads_the_border():
    tones = json.loads((SITE / "src/data/home-tone.json").read_text())
    assert set(tones) == {f.stem for f in THUMBS.glob("*.webp")} and set(tones.values()) <= {0, 1, 2}
    spec = importlib.util.spec_from_file_location("ehd", SITE / "scripts/export_home_devices.py")
    ehd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ehd)
    framed = Image.new("RGB", (40, 30), (255, 255, 255))
    framed.paste((0, 0, 0), (5, 5, 35, 25))  # a dark object on white: the border decides
    assert [ehd.tone(Image.new("RGB", (40, 30), c)) for c in ((10, 10, 10), (180, 180, 180), (252, 252, 252))] == [0, 1, 2]
    assert ehd.tone(framed) == 2
