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
    assert "kalibr" not in rows[0]["files"]                         # no such file in the source: no link
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(n for r in rows for n in r["files"].values())
    last = [r for r in rows if r["tested"]][-1]
    assert last["make"].startswith("mvis board make coded_dotboard --code own:12x7 --code-kind hollow") and last["since"] is None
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
    assert guide.count('<BoardDownloads part=') == 4 and guide.count('<BoardDownloads part="more" />') == 1
    # the guide's pick table says what the comparison data says
    sets = json.loads((ROOT / "site/src/data/boards/boards.json").read_text())["sets"]
    i9 = {r["board"]: r["status"] for r in sets["i9"]["rows"]}
    x6 = {r["board"]: r["status"] for r in sets["x6"]["rows"]}
    for r in rows:
        line = next(l for l in guide.splitlines() if l.startswith(f"| {r['label']} |"))
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells[4] == i9[r["board"]] == "solved"
        want = {"solved": "solved", "no valid solve": "no valid result", "not recorded": "not recorded"}[x6.get(r["board"], "not recorded")]
        assert cells[5].startswith(want), line
        points = next(b[3] for b in board_compare.BOARDS if b[0] == r["board"])
        assert cells[2].startswith(f"{points} "), line
