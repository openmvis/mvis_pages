"""Board downloads: the copy step, and the committed list against the files, the guide and the comparison data."""
import json
import re
from pathlib import Path

import pytest

from mvis_site import board_compare, board_downloads as D

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "site/src/data/boards/downloads.json"
FILES = ROOT / "site/public/downloads/boards"
GUIDE = ROOT / "site/src/content/docs/guides/board-setup.mdx"


def tree(tmp, skip=()):
    for _, _, stem, page, _, _ in D.BOARDS + D.MORE:
        for role, name in D.files(stem, page).items():
            if "kalibr" in role and "chess" not in stem:
                continue
            if name not in skip:
                (tmp / name).write_bytes(name.encode())
    return tmp


def test_export_copies_the_listed_files_and_writes_the_list(tmp_path):
    (tmp_path / "src").mkdir()
    src = tree(tmp_path / "src")
    rows = D.export(src, tmp_path / "out", tmp_path / "data/downloads.json")
    assert [r["board"] for r in rows] == [b[0] for b in D.BOARDS + D.MORE] and json.loads((tmp_path / "data/downloads.json").read_text()) == rows
    chess = next(r for r in rows if r["board"] == "chessboard")
    assert set(chess["files"]) == {"image", "config", "kalibr", "print", "print_config", "print_kalibr"}
    assert "kalibr" not in next(r for r in rows if r["board"] == "aprilgrid")["files"]   # no such file in the source: no link
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(n for r in rows for n in r["files"].values())
    first = rows[0]                                                 # our pick leads the page
    assert first["board"] == "hollow12x7" and first["since"] is None
    assert first["make"].startswith("mvis board make coded_dotboard --code own:12x7 --code-kind hollow")
    assert [r["board"] for r in rows if not r["tested"]] == [b[0] for b in D.MORE]     # the untested boards come last, marked


def test_a_missing_file_stops_the_export(tmp_path):
    with pytest.raises(SystemExit, match="Circle grid 5×7: no print"):
        D.build(tree(tmp_path, skip=("dotboard_5x7_A4.pdf",)))


def test_committed_list_matches_the_files_the_guide_and_the_comparison():
    listed = json.loads(DATA.read_text())
    assert [(r["board"], r["label"], r["tested"]) for r in listed] == [(b[0], b[1], b in D.BOARDS) for b in D.BOARDS + D.MORE]
    assert not {b[0] for b in D.MORE} & {b[0] for b in board_compare.BOARDS}         # an untested board has no comparison row
    rows = [r for r in listed if r["tested"]]
    assert [(r["board"], r["label"]) for r in rows] == [(b[0], b[1]) for b in sorted(board_compare.BOARDS, key=lambda b: [x[0] for x in D.BOARDS].index(b[0]))]
    for r in listed:
        for name in r["files"].values():
            assert (FILES / name).is_file(), name
        text = (FILES / r["files"]["config"]).read_text()
        assert "board_type:" in text and not re.search(r"/home/|/Users/|internal", text), r["files"]["config"]
    guide = GUIDE.read_text()
    # every shipped board is recorded now: no "more boards" block, and the old section's address still lands on the page
    assert guide.count('<BoardDownloads part=') == 3 and '<BoardDownloads part="more"' not in guide and D.MORE == ()
    assert '<a id="more-boards-not-tested-with-a-camera"></a>' in guide and all(r["tested"] for r in listed)
    assert "10x6" not in DATA.read_text() and "10×6" not in guide and not list(FILES.glob("*10x6*"))   # both 10×6 boards are gone
    assert "These are the eleven boards we tested." in guide and len(rows) == 11
    # the guide's pick table says what the comparison data says
    sets = json.loads((ROOT / "site/src/data/boards/boards.json").read_text())["sets"]
    i9 = {r["board"]: r["status"] for r in sets["i9"]["rows"]}
    x6 = {r["board"]: r["status"] for r in sets["x6"]["rows"]}
    for r in rows:
        line = next(l for l in guide.splitlines() if l.startswith(f"| {r['label']} |"))
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells[4] == i9[r["board"]] == "solved" and x6[r["board"]] == "solved"
        coded = next(b[5] for b in board_compare.BOARDS if b[0] == r["board"])
        # on the 360° camera a board that must be whole in view reads off; the page says so for exactly those
        assert cells[5] == ("solved" if coded else "solved, reads off") and cells[1] == ("yes" if coded else "no"), line
        points = next(b[3] for b in board_compare.BOARDS if b[0] == r["board"])
        assert cells[2].startswith(f"{points} "), line


def _board_block(text):
    """key -> value of a `board:` block, the code rows as a tuple; comments dropped."""
    out, code = {}, []
    for line in text.split("board:", 1)[1].splitlines():
        line = line.split("#")[0].rstrip()
        if re.fullmatch(r"\s+[01]+", line):
            code.append(line.strip())
        elif ":" in line:
            k, v = line.strip().split(":", 1)
            out[k] = v.strip()
    return out | {"code": tuple(code)}


def test_the_guides_hollow_example_is_the_shipped_board():
    sec = GUIDE.read_text().split("### Example: a hollow-coded board")[1].split("### Example: a ChArUco board")[0]
    fence = re.search(r'```yaml title="config\.yaml"\n(.*?)```', sec, re.S).group(1)
    shipped = _board_block((FILES / "coded_dotboard_hollow_12x7_2560x1440_mvis.yaml").read_text())
    assert _board_block(fence) == shipped and len(shipped["code"]) == 7 and shipped["code_kind"] == "hollow"
    assert "537.9 mm" in sec and "293.4 mm" in sec       # the ruler check the shipped file names
    assert "537.9 mm across, 293.4 mm down" in (FILES / "coded_dotboard_hollow_12x7_2560x1440_mvis.yaml").read_text()


def test_the_pick_order_is_the_same_everywhere_on_the_guide():
    guide = GUIDE.read_text()
    pick = guide.split("### Which to pick")[1].split("Each board type needs these fields")[0]
    assert "our pick, not a measured ranking" in pick and "With MVIS 0.5.2, use an AprilGrid" in pick
    assert not re.search(r"\b(best|most accurate|better than|winner)\b", pick, re.I)
    order = ["Hollow-coded dots", "Size-coded dots", "AprilGrid", "ChArUco", "Chessboard", "Circle grid"]
    table = [l.split("|")[1].strip() for l in guide.splitlines() if re.match(r"\| .* \| (yes|no) \| \d+ ", l)]
    assert [next(o for o in order if t.startswith(o)) for t in table] == sorted(
        [next(o for o in order if t.startswith(o)) for t in table], key=order.index) and table[0].startswith(order[0])
    heads = re.findall(r"(?m)^#### (.+)$", guide)
    assert heads == ["Hollow-coded dots", "Size-coded dots", "AprilGrid", "ChArUco", "ArUco grid", "Chessboard", "Circle grid"]
    assert [r["board"] for r in json.loads(DATA.read_text())] == [
        "hollow12x7", "hollow15x8", "hollow20x11", "coded12x7", "coded15x8", "coded20x11", "aprilgrid", "charuco", "chessboard", "dot", "dot_big"]
    # the recommendation, worded once: hollow 12×7 first, the two other hollow sizes, size-coded supported, its limits
    for line in ("Hollow-coded dots 12×7, on a screen: our first pick.", "hollow-coded 15×8 and 20×11 work too",
                 "Size-coded dots 12×7, 15×8 and 20×11: supported.", "one take per size and camera", "Not shown to be more accurate"):
        assert line in re.sub(r"\s+", " ", pick), line
