"""Write the download lists (site/public/downloads/datasets.json, community.json and their CSV twins) from the Hub.

  PYTHONNOUSERSITE=1 python3 site/scripts/export_downloads.py [--site <checkout>]

Run it after any change to the files of calibench-vi/datasets or calibench-vi/community.
Then run export_recording_results.py, which reads these lists for the Results column of the download tables.
"""
import argparse
from pathlib import Path

import _lib
from mvis_site import downloads

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--site", type=Path, default=_lib.REPO, help="site checkout to write into (default: this one)")
print("exported", downloads.main(ap.parse_args().site.expanduser()))
