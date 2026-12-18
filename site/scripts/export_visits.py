"""Write site/src/data/visits.json from python/data/device_visits.yaml: the visit lines on the device pages and cards.

  python3 site/scripts/export_visits.py [--site <checkout>]

Needs no private config or media, so the daily refresh job can run it; then npm run build.
"""
import argparse
from pathlib import Path

import _lib
from mvis_site import export_sensors as X

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--site", type=Path, default=_lib.REPO, help="site checkout to write into (default: this one)")
a = ap.parse_args()
out = a.site.expanduser() / X.VISITS_JSON
out.write_text(X.visits_json(X.public_sensors()), encoding="utf-8")
print("wrote", out)
