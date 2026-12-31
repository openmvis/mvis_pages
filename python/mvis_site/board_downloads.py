"""Downloads of the tested calibration boards: copies their files from the toolbox's examples/boards folder into
site/public/downloads/boards and writes the list the board guide shows.

One entry per tested board: the screen image (2560 x 1440), its board file, the print file, and Kalibr's target
file where the toolbox writes one. `make` is the command that draws the same screen image.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

SCREEN = "2560x1440"
MAKE = f"mvis board make {{}} --screen {SCREEN} --mm-per-px 0.2716875"
# id (as on the comparison page), label, file stem, print page, the generator's arguments, the toolbox release that reads it
# Page order: our pick first (hollow-coded), then size-coded, AprilGrid, the other tag boards, the rest.
BOARDS = (
    ("hollow12x7", "Hollow-coded dots 12×7", "coded_dotboard_hollow_12x7", "A3",
     "coded_dotboard --code own:12x7 --code-kind hollow --spacing-px 180 --dot-px 116 --hole-px 58 "
     f"--name coded_dotboard_hollow_12x7_{SCREEN}", None),
    ("coded10x6", "Size-coded dots 10×6", "coded_dotboard_10x6", "A3",
     "coded_dotboard --code own:10x6 --spacing-px 240 --large-px 158 --small-px 98", None),
    ("coded12x7", "Size-coded dots 12×7", "coded_dotboard_12x7", "A3",
     "coded_dotboard --code own:12x7 --spacing-px 205 --large-px 136 --small-px 84", None),
    ("coded20x11", "Size-coded dots 20×11", "coded_dotboard_20x11", "A3",
     "coded_dotboard --code own:20x11 --spacing-px 120 --large-px 76 --small-px 48", None),
    ("aprilgrid", "AprilGrid 6×6", "aprilgrid_6x6", "A3", "apriltag --cols 6 --rows 6", "0.1.0"),
    ("charuco", "ChArUco 14×9", "charuco_14x9", "A3", "charuco --cols 14 --rows 9", "0.3.0"),
    ("chessboard", "Chessboard 10×7", "chessboard_10x7", "A4", "chessboard --cols 10 --rows 7", "0.1.0"),
    ("dot", "Circle grid 5×7", "dotboard_5x7", "A4", "dotboard --cols 5 --rows 7", "0.5.0"),
    ("dot_big", "Circle grid 5×7, big dots", "dotboard_5x7_big", "A4",
     f"dotboard --cols 5 --rows 7 --spacing-px 191 --dot-px 172 --bold-marks --name dotboard_5x7_big_{SCREEN}", "0.5.0"),
)
# Boards the toolbox also ships that we have not recorded with a camera: checked on rendered images only.
MORE = (
    ("hollow20x11", "Hollow-coded dots 20×11", "coded_dotboard_hollow_20x11", "A3",
     "coded_dotboard --code own:20x11 --code-kind hollow --spacing-px 120 --dot-px 76 "
     f"--name coded_dotboard_hollow_20x11_{SCREEN}", None),
    ("hollow15x8", "Hollow-coded dots 15×8", "coded_dotboard_hollow_15x8", "A3",
     "coded_dotboard --code own:15x8 --code-kind hollow --spacing-px 165 --dot-px 108 "
     f"--name coded_dotboard_hollow_15x8_{SCREEN}", None),
    ("hollow10x6", "Hollow-coded dots 10×6", "coded_dotboard_hollow_10x6", "A3",
     "coded_dotboard --code own:10x6 --code-kind hollow --spacing-px 240 --dot-px 158 "
     f"--name coded_dotboard_hollow_10x6_{SCREEN}", None),
    ("coded15x8", "Size-coded dots 15×8", "coded_dotboard_15x8", "A3",
     "coded_dotboard --code own:15x8 --spacing-px 165 --large-px 108 --small-px 68", None),
)


def files(stem: str, page: str) -> dict:
    """Role -> file name for one board; the Kalibr roles exist only for some boards."""
    s, p = f"{stem}_{SCREEN}", f"{stem}_{page}"
    return {"image": f"{s}.png", "config": f"{s}_mvis.yaml", "kalibr": f"{s}_kalibr.yaml",
            "print": f"{p}.pdf", "print_config": f"{p}_mvis.yaml", "print_kalibr": f"{p}_kalibr.yaml"}


def build(src: Path) -> list[dict]:
    """The list for the page, tested boards first; stops when a board's image, board file or print file is missing in `src`."""
    out = []
    for bid, label, stem, page, args, since in BOARDS + MORE:
        have = {role: name for role, name in files(stem, page).items() if (Path(src) / name).is_file()}
        missing = {"image", "config", "print", "print_config"} - set(have)
        if missing:
            raise SystemExit(f"{label}: no {', '.join(sorted(missing))} file in {src}")
        out.append({"board": bid, "label": label, "tested": (bid, label, stem, page, args, since) in BOARDS,
                    "page": page, "since": since, "make": MAKE.format(args), "files": have,
                    "image_kb": round((Path(src) / have["image"]).stat().st_size / 1024)})
    return out


def export(src: Path, downloads: Path, data: Path) -> list[dict]:
    """Copy every listed file into `downloads` and write the list to `data`. Returns the list."""
    rows = build(src)
    Path(downloads).mkdir(parents=True, exist_ok=True)
    for row in rows:
        for name in row["files"].values():
            shutil.copyfile(Path(src) / name, Path(downloads) / name)
    Path(data).parent.mkdir(parents=True, exist_ok=True)
    Path(data).write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
    return rows
