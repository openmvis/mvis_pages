"""Write site/src/data/recording_results.json, the Results column of the download tables, from the Hub.

  PYTHONNOUSERSITE=1 python3 site/scripts/export_recording_results.py [--site <checkout>]

Run it after export_downloads.py, and after any change to the results in calibench-vi/results or a community folder.
"""
import argparse
from pathlib import Path

import _lib
from mvis_site import recording_results

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--site", type=Path, default=_lib.REPO, help="site checkout to write into (default: this one)")
for k, n in recording_results.main(ap.parse_args().site.expanduser()).items():
    print(f"{n:4d}  {k}")
