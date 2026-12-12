"""Check, with no token, that the download lists still hold: both Hub repositories open, one link per folder answering,
and the Hub layout as python/mvis_site/layout.py describes it (a README per folder, no file at two paths, every
device in the community root card).

  PYTHONNOUSERSITE=1 python3 site/scripts/check_downloads.py [--site <checkout>]

Exits 1 and prints each problem. CI runs it weekly (.github/workflows/downloads.yml).
"""
import argparse
import sys
from pathlib import Path

import _lib
import json
import urllib.request

from mvis_site import downloads, layout

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--site", type=Path, default=_lib.REPO, help="site checkout to read the lists from (default: this one)")
site = ap.parse_args().site.expanduser()
bad = downloads.check(site)
lists = {n: json.loads((site / "site/public/downloads" / f"{n}.json").read_text())["files"] for n in downloads.REPOS}
card = urllib.request.urlopen(urllib.request.Request(f"{downloads.HUB}/datasets/calibench-vi/community/resolve/main/README.md",
                                                     headers={"User-Agent": "mvis-site"}), timeout=60).read().decode()
bad += layout.problems(lists, card)
print("\n".join(bad) or "download lists OK")
sys.exit(1 if bad else 0)
