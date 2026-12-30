"""Write the /benchmark/boards/ data and figure: one camera calibrated once per board pattern.

  PYTHONNOUSERSITE=1 python3 site/scripts/export_boards.py <results folder> [--out FILE] [--figure FILE] [--thumbs <pattern images folder>]

The results folder holds the run folders named in mvis_site/board_compare.py (SETS and LATER), each with
cam_imu/cam_imu.json. It is private: only rounded numbers and board ids leave
it, and the export refuses when the output holds a path or a banned word. --thumbs also writes the 480 px board
pictures from the generated pattern images (needs Pillow).
"""
import argparse
from pathlib import Path

import _lib
from mvis_site import board_compare

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("root", type=Path, help="folder that holds the run folders")
ap.add_argument("--out", type=Path, default=_lib.REPO / "site/src/data/boards/boards.json")
ap.add_argument("--figure", type=Path, default=_lib.REPO / "site/public/media/benchmark/boards-insight9.svg")
ap.add_argument("--thumbs", type=Path, help="folder of the generated pattern images")
ap.add_argument("--thumbs-out", type=Path, default=_lib.REPO / "site/public/media/benchmark/boards")
a = ap.parse_args()
for p in board_compare.export(a.root.expanduser(), a.out.expanduser(), a.figure.expanduser()):
    print("wrote", p)
if a.thumbs:
    for p in board_compare.thumbnails(a.thumbs.expanduser(), a.thumbs_out.expanduser()):
        print("wrote", p)
