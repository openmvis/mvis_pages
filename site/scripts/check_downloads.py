"""Check, with no token, that the download lists still hold: both Hub repositories open, one link per folder answering.

  PYTHONNOUSERSITE=1 python3 site/scripts/check_downloads.py [--site <checkout>]

Exits 1 and prints each problem. CI runs it weekly (.github/workflows/downloads.yml).
"""
import argparse
import sys
from pathlib import Path

import _lib
from mvis_site import downloads

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--site", type=Path, default=_lib.REPO, help="site checkout to read the lists from (default: this one)")
bad = downloads.check(ap.parse_args().site.expanduser())
print("\n".join(bad) or "download lists OK")
sys.exit(1 if bad else 0)
