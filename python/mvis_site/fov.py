"""site/src/data/fov.json: every device by the calibrated field of view of its widest lens, for the Cameras and IMUs page.

Read from the committed device pages (site/src/data/sensors/*.json, first run), so it needs no solve results and always
says what the device pages say. A lens whose edge lies past the fit has no calibrated value: it is placed by twice the
angle its board corners reached, and the page draws it dashed and says so.
"""
from __future__ import annotations

import json
from pathlib import Path

from .markup import fov_pair, num
from .site_files import SENSOR_BASE

FOV_JSON = "site/src/data/fov.json"
SAME_LENS = 1.5   # degrees; cameras this close to the widest are the same lens design, and the first one stands for them, as on its page
BANDS = (("Under 100°", 0, 100), ("100° to 130°", 100, 130), ("130° to 180°", 130, 180), ("180° and over", 180, 360))


def _axes(f: dict) -> list[tuple[float, bool]]:
    return [(f[k], f[f"{k}_ext"]) for k in "hv" if f[k] is not None]


def lens(fovs: list[dict], names: dict | None = None) -> dict:
    """The lens one device is listed by. value places it (its wider side, unrounded); text and detail are what the page
    prints; camera names it when it isn't simply the first camera. names is the header's {label: camera index}."""
    known = [(i, max(_axes(f))) for i, f in enumerate(fovs) if _axes(f)]
    if not known:
        reach = max((f["reach"] for f in fovs if f["reach"] is not None), default=None)
        if reach is None:
            raise ValueError("no calibrated field of view and no corner data")
        return {"value": 2 * reach, "text": "past the fit", "detail": f"corners reached {num(reach, 0)}° from the axis", "camera": "", "past_fit": True}
    widest = max(v for _, (v, _) in known)
    i, (value, ext) = next(x for x in known if x[1][0] >= widest - SAME_LENS)
    camera = next((lab for lab, j in (names or {}).items() if j == i), f"cam{i}" if i else "")
    if len(_axes(fovs[i])) == 2:   # a lens we can't rank may be the wider one; say so
        camera = "; ".join([x for x in [camera] if x] + [f"cam{j} past the fit" for j, f in enumerate(fovs) if len(_axes(f)) < 2])
    return {"value": value, "text": f"{'~' if ext else ''}{num(value, 0)}°", "detail": fov_pair(fovs[i]), "camera": camera, "past_fit": False}


def fov_json(pub: dict, site: Path) -> str:
    """Every device of public_sensors.yaml, narrowest first, in BANDS; a device without field-of-view data is an error."""
    rows = []
    for slug, p in pub["sensors"].items():
        page = json.loads((Path(site) / f"site/src/data/sensors/{slug}.json").read_text(encoding="utf-8"))
        try:
            x = lens([c["fov"] for c in page["rigs"][0]["cams"]], p["header"]["key_specs"]["fov"].get("cams"))
        except ValueError as err:
            raise ValueError(f"{slug}: {err}") from err
        rows.append({"slug": slug, "title": p["title"], "href": f"{SENSOR_BASE}{slug}/", "image": page["card"]["image"], **x, "value": round(x["value"], 1)})
    rows.sort(key=lambda r: r["value"])
    known = [r["text"] for r in rows if not r["past_fit"]]
    bands = [{"title": t, "devices": [r for r in rows if lo <= r["value"] < hi]} for t, lo, hi in BANDS]
    return json.dumps({"range": f"{known[0]} to {known[-1]}", "bands": [b for b in bands if b["devices"]]}, ensure_ascii=False, indent=1) + "\n"
