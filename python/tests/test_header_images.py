"""Results and dataset pages lead with a photo of the device, not an MVIS solve view (the /media/hero/hero_* demo
frames are for the homepage and the example clips). User, 2026-12-19."""
import json
import re
from pathlib import Path

import yaml

from mvis_site import SITE

DATA = Path(__file__).resolve().parents[1] / "data"
PAGES = yaml.safe_load((DATA / "public_results.yaml").read_text(encoding="utf-8"))["datasets"]


def test_results_pages_lead_with_a_device_photo():
    for p in PAGES:
        src = p.get("image", {}).get("src", "")
        assert src and not src.startswith("/media/hero/hero_"), f"{p['slug']}: needs a device photo, not '{src or 'none'}'"
        assert (SITE / "public" / src.lstrip("/")).is_file(), src
        page = json.loads((SITE / f"src/data/eval/{p['slug']}.json").read_text(encoding="utf-8"))
        assert page.get("image") == p["image"], f"{p['slug']}: eval JSON image differs from public_results.yaml"


def test_dataset_pages_show_no_solve_view():
    for f in sorted((SITE / "src/content/docs/datasets").glob("*.mdx")):
        assert not re.search(r"/media/hero/hero_\w+\.(jpg|webp|png)", f.read_text(encoding="utf-8")), f.name
