"""Write site/src/data/fov.json, the devices by field of view, from the committed device pages.

  python3 site/scripts/export_fov.py [--site <checkout>]

Needs no private config or media. export_sensors.py writes the same file at the end of every export.
"""
import argparse
from pathlib import Path

import _lib
from mvis_site import export_sensors as X
from mvis_site.fov import FOV_JSON, fov_json

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--site", type=Path, default=_lib.REPO, help="site checkout to read and write (default: this one)")
a = ap.parse_args()
site = a.site.expanduser()
(site / FOV_JSON).write_text(fov_json(X.public_sensors(), site), encoding="utf-8")
print("wrote", site / FOV_JSON)
