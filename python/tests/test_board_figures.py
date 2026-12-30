"""The board guide's field figures: the committed figures and blocks agree with each other and with the guide."""
import json
import re
from pathlib import Path

import pytest

from mvis_site import board_figures as F

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "site/src/data/boards/fields.json"
MEDIA = ROOT / "site/public/media/guides/board-setup"
GUIDE = ROOT / "site/src/content/docs/guides/board-setup.mdx"


def test_every_field_of_a_block_is_drawn_in_its_figure():
    rows = json.loads(DATA.read_text())
    assert [r["id"] for r in rows] == [b.__name__ for b in F.BOARDS]
    for r in rows:
        svg = (MEDIA / r["figure"]).read_text()
        assert svg.startswith("<svg") and "<script" not in svg and not re.search(r"/home/|/Users/", svg)
        for line in r["block"]:
            if line["role"] and line["key"] != "code_kind":          # code_kind is a switch: nothing to draw
                assert f'>{line["key"]}' in svg or f' {line["key"]}<' in svg, (r["id"], line["key"])
        assert r["block"][0] == {"key": "board_type", "value": r["board_type"], "role": None, "note": None}


def test_the_guide_shows_each_figure_once_under_its_own_heading():
    guide = GUIDE.read_text()
    rows = json.loads(DATA.read_text())
    assert guide.count('<BoardFields part="legend" />') == 1
    for r in rows:
        assert guide.count(f'<BoardFields board="{r["id"]}" />') == 1, r["id"]
        assert f'#### {r["title"]}\n' in guide, r["title"]
        slug = r["title"].lower().replace(" ", "-")
        assert f"(#{slug})" in guide, slug                           # the jump link
    # links into this page from other pages keep their targets
    for heading in ("## 2. The board in the running example", "## 4. A board is never flat",
                    "## 5. No printer? Use a screen board", "### Example: a ChArUco board"):
        assert heading in guide, heading


def test_committed_figures_are_what_the_toolbox_draws():
    pytest.importorskip("mvis.boards.vector")
    from mvis.boards.spec import CodedDotboardSpec
    if "code_kind" not in CodedDotboardSpec.__dataclass_fields__:
        pytest.skip("this toolbox has no hollow board")
    for r in F.build():
        assert (MEDIA / f'board-fields-{r["id"]}.svg').read_text() == r["svg"] + "\n", r["id"]
    blocks = [{k: v for k, v in r.items() if k != "svg"} | {"figure": f'board-fields-{r["id"]}.svg'} for r in F.build()]
    assert blocks == json.loads(DATA.read_text())
