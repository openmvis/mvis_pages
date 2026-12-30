#!/usr/bin/env python3
"""Draw the board guide's field figures (one per board type) and write the blocks beside them.

    python3 site/scripts/make_board_figures.py        (the calibration toolbox must be importable)

Writes site/public/media/guides/board-setup/ and site/src/data/boards/fields.json. Logic: mvis_site/board_figures.py.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from mvis_site import board_figures  # noqa: E402

if __name__ == "__main__":
    rows = board_figures.export(ROOT / "site/public/media/guides/board-setup", ROOT / "site/src/data/boards/fields.json")
    print(f"{len(rows)} figures")
