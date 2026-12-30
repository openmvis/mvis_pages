#!/usr/bin/env python3
"""Copy the tested calibration boards into the site's downloads and write the list the board guide shows.

    python3 site/scripts/copy_boards.py <the toolbox's examples/boards folder>

Writes site/public/downloads/boards/ and site/src/data/boards/downloads.json. Logic: mvis_site/board_downloads.py.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from mvis_site import board_downloads  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    rows = board_downloads.export(Path(sys.argv[1]), ROOT / "site/public/downloads/boards", ROOT / "site/src/data/boards/downloads.json")
    print(f"{len(rows)} boards, {sum(len(r['files']) for r in rows)} files")
