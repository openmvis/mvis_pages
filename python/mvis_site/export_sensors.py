"""Sensor pages for openmvis.com: data, media and thin MDX wrappers, written into a site checkout.

Only sensors in data/public_sensors.yaml are exported. Numbers come from the private sensors.yaml (passed by path),
read through results.solve_config, so reference columns never get here. Camera frames are refused. lint.public_problems
checks every text drawn from the data before anything is written: each sensor's JSON (links stripped, as a maker's URL
may hold /home/), its MDX, its process figures' strings and the sidebar entries. The overview's prose is fixed in
site_files (it says the pages have no scores, which the lint would flag), and sensor.css / sensor-page.js are the lib's
own assets, so those three are not linted.

collect() reads results, render() is pure and returns a Plan, write() is the only step that touches the site.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import date
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import DATA, assets
from .components import catalog, problems as component_problems
from .fov import FOV_JSON, fov_json
from .lint import process_strings, public_problems, strip_urls
from .results import expand_root, load_all_series, load_variant, refuse_frames, solve_config
from .sensor_header import MAX_WEEKS, header_parts, visits_card_html, visits_foot_html, visits_html
from .sensor_parts import demo_keys, parts_for
from .site_files import SENSOR_BASE, mdx, overview_mdx, sensor_json, sensor_nav, site_css, site_js

MEDIA = "site/public/media/sensors"
DATA_DIR = "site/src/data/sensors"
COMPONENTS = "site/src/data/components.json"
RESULTS = "/benchmark/results/"
DOCS = "site/src/content/docs/devices"
MAKE_DIRS = (DATA_DIR, DOCS, "site/src/scripts")
FIGURE_DIGITS = 7   # significant digits kept in the process / views figure JSON


def figure_json(obj) -> str:
    """Compact JSON for a process or views figure, floats cut to FIGURE_DIGITS significant digits. The last digits of a
    float differ between machines (x86_64 vs arm64 BLAS), which made the pinned golden output machine-dependent, and
    nothing on a figure can show them."""
    def cut(x):
        if isinstance(x, float):
            return float(f"{x:.{FIGURE_DIGITS}g}")
        if isinstance(x, dict):
            return {k: cut(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [cut(v) for v in x]
        return x
    return json.dumps(cut(obj), separators=(",", ":"))


@dataclass
class Plan:
    """Everything one export writes. texts and copies are keyed by path relative to the site checkout."""
    texts: dict[str, str] = field(default_factory=dict)
    copies: list[tuple[Path, str]] = field(default_factory=list)
    clear: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    slugs: list[str] = field(default_factory=list)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def public_sensors() -> dict:
    return yaml.safe_load((DATA / "public_sensors.yaml").read_text(encoding="utf-8"))


_DAY = re.compile(r"\d{4}-\d\d-\d\d$")


def check_visits(doc: dict, slugs: set[str]) -> list[str]:
    """Problems in device_visits.yaml: its keys, quoted ISO dates, known slugs, the counts and the weekly bins (one per
    7 days from `since` to counted_to, edges at the day after counted_to, at most the last MAX_WEEKS)."""
    if not isinstance(doc, dict) or set(doc) != {"counted_from", "counted_to", "devices"}:
        return ["device_visits.yaml needs exactly counted_from, counted_to and devices"]
    def day(x):  # a real calendar date, so the pill's date math cannot fail later
        try:
            return isinstance(x, str) and bool(_DAY.match(x)) and bool(date.fromisoformat(x))
        except ValueError:
            return False
    out = [f"{k} must be a quoted YYYY-MM-DD date" for k in ("counted_from", "counted_to") if not day(doc[k])]
    if out:
        return out
    for slug, r in doc["devices"].items():
        if slug not in slugs:
            out.append(f"{slug}: not in public_sensors.yaml")
        if set(r) != {"visits", "since", "weekly"}:
            out.append(f"{slug}: needs exactly visits, since and weekly")
            continue
        n, w = r["visits"], r["weekly"]
        if type(n) is not int or n < 0:
            out.append(f"{slug}: visits must be a whole number, 0 or more")
        if not day(r["since"]):
            out.append(f"{slug}: since must be a quoted YYYY-MM-DD date")
            continue
        if not doc["counted_from"] <= r["since"] <= doc["counted_to"]:
            out.append(f"{slug}: since {r['since']} is outside {doc['counted_from']} to {doc['counted_to']}")
            continue
        bins = -(-((date.fromisoformat(doc["counted_to"]) - date.fromisoformat(r["since"])).days + 1) // 7)   # same formula as the mira publish script
        if not isinstance(w, list) or len(w) != min(bins, MAX_WEEKS) or any(type(x) is not int or x < 0 for x in w):
            out.append(f"{slug}: weekly needs {min(bins, MAX_WEEKS)} whole numbers (one per week since {r['since']}, at most {MAX_WEEKS}), none negative")
        elif type(n) is int and (sum(w) > n or bins <= MAX_WEEKS and sum(w) != n):
            out.append(f"{slug}: weekly must sum to visits while every week since {r['since']} is shown")
    return out


def device_visits(pub: dict) -> dict:
    """Per slug: visits, since, weekly, counted_from, counted_to and top (the busiest week on any card, for the shared
    bar scale on /devices/) from device_visits.yaml; {} without the file."""
    path = DATA / "device_visits.yaml"
    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    found = check_visits(doc, set(pub["sensors"]))
    if found:
        raise SystemExit("device_visits.yaml:\n" + "\n".join(found))
    top = max((x for r in doc["devices"].values() for x in r["weekly"]), default=0)
    return {slug: {**r, "counted_from": doc["counted_from"], "counted_to": doc["counted_to"], "top": top} for slug, r in doc["devices"].items()}


VISITS_JSON = "site/src/data/visits.json"


def visits_json(pub: dict) -> str:
    """site/src/data/visits.json: per slug the card line, the header pill and the foot note, rendered from
    device_visits.yaml alone (no private config), plus the "New page" line for a page the count has not reached.
    PageTitle.astro and SensorGrid.astro read it at build time. Without device_visits.yaml: no lines at all."""
    vis = device_visits(pub)
    doc = {"counted_to": next(iter(vis.values()))["counted_to"] if vis else None, "new": visits_card_html(None) if vis else "",
           "devices": {s: {"card": visits_card_html(v), "pill": visits_html(v), "foot": visits_foot_html(v)} for s, v in sorted(vis.items())}}
    text = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
    found = public_problems(strip_urls(text))
    if found:
        raise SystemExit("visits.json: public lint failed:\n" + "\n".join(found))
    return text


def collect(pub: dict, solve_cfg: dict) -> dict:
    """Per public sensor: its loaded runs (public labels), repeatability sets, board and recording sha256."""
    roots = solve_cfg["roots"]
    out = {}
    for slug, p in pub["sensors"].items():
        s = solve_cfg["sensors"][p.get("key", slug)]
        vs = [load_variant({k: x for k, x in vc.items() if k != "ref"}, roots) for vc in s["variants"]]
        for i, v in enumerate(vs):  # takes are labelled by device id in the private data
            v["label"] = p["run_labels"][i] if p.get("run_labels") else ("Recording 1" if v["label"].startswith("Take ") else v["label"])
        refuse_frames(slug, vs)
        sha = s.get("sha256") or (sha256(expand_root(s["sha256_of"], roots)) if s.get("sha256_of") else None)
        out[slug] = {"variants": vs, "series": load_all_series(s.get("series"), roots), "board": s["board"], "sha": sha,
                     "media": s.get("demo_media", {})}
    return out


def render(pub: dict, collected: dict, media: Path, photos: Path) -> Plan:
    """The whole export as data. Works on a copy of pub; reads only the lib's own asset files."""
    pub = copy.deepcopy(pub)
    tags = assets.apriltag()
    plan = Plan()
    for slug, p in pub["sensors"].items():
        c = collected[slug]
        vs = c["variants"]
        if c["sha"]:
            p["sha"] = c["sha"]
        procs = [(f"views{i}.json", figure_json(v["views"])) if v.get("views")
                 else (f"process{i}.json", figure_json(v["process"])) for i, v in enumerate(vs)]
        plan.problems += [f"{slug} process: {x}" for _, t in procs for x in public_problems(process_strings(t))]
        if not p.get("header", {}).get("image", {}).get("file"):
            raise ValueError(f"{slug}: needs a header with an image file; the Sensors overview card shows it")
        parts = parts_for(slug, p, {"board": c["board"]}, vs, c["series"], pub["data_url"], f"/media/sensors/{slug}", tags)
        header_parts(slug, p, vs, parts)
        txt = json.dumps(sensor_json(slug, p, parts, vs), ensure_ascii=False)
        m = mdx(slug, p)
        plan.problems += [f"{slug}: {x}" for x in public_problems(strip_urls(txt)) + public_problems(m)]
        out = f"{MEDIA}/{slug}"
        plan.clear.append(out)
        for name, t in procs:
            plan.texts[f"{out}/{name}"] = t
        plan.copies.append((photos / p["header"]["image"]["file"], f'{out}/{p["header"]["image"]["file"]}'))
        if p.get("image"):
            plan.copies.append((photos / p["image"]["file"], f'{out}/{p["image"]["file"]}'))
        clip = lambda name, ext: media / f'{c.get("media", {}).get(name, name)}.{ext}'
        if "from" in p.get("demo", {}):
            plan.copies += [(clip(p["demo"]["from"], "mp4"), f"{out}/demo.mp4"), (clip(p["demo"]["from"], "jpg"), f"{out}/demo.jpg")]
        if "by_variant" in p.get("demo", {}):
            for k, x in zip(demo_keys(p["demo"]), p["demo"]["by_variant"]):
                plan.copies += [(clip(x["from"], "mp4"), f"{out}/demo{k}.mp4"), (clip(x["from"], "jpg"), f"{out}/demo{k}.jpg")]
        plan.texts[f"{DATA_DIR}/{slug}.json"] = txt
        plan.texts[f"{DOCS}/{slug}.mdx"] = m
        plan.slugs.append(slug)
    nav = json.dumps(sensor_nav(pub), indent=1) + "\n"
    plan.problems += [f"sidebar: {x}" for x in public_problems(nav)]
    plan.texts["site/src/data/sensor-nav.json"] = nav
    plan.texts[f"{DOCS}/index.mdx"] = overview_mdx(pub)
    plan.texts[f"{DATA_DIR}/sensor.css"] = site_css(assets.page_css(), assets.header_css()) + "\n/* MVIS canvas views (mvis.analysis.views) */\n" + assets.views_css()
    plan.texts["site/src/scripts/sensor-page.js"] = site_js(assets.progress_js(), assets.page_js(), assets.views_js())
    return plan


def public_datasets() -> list[dict]:
    return yaml.safe_load((DATA / "public_results.yaml").read_text(encoding="utf-8"))["datasets"]


def components_json(pub: dict, datasets: list[dict]) -> tuple[str, list[str]]:
    """components.json from every device and every dataset evaluation, whichever sensors this run exports, with the
    problems of each components block and the public lint of every word in it (our own hrefs and photo paths are not text)."""
    found = [x for slug, p in pub["sensors"].items() for x in component_problems(p.get("components"), slug)]
    found += [x for d in datasets for x in component_problems(d.get("components"), d["slug"], dataset=True)]
    if found:  # the labels can't be drawn from a bad block
        return "", found
    cat = catalog(pub, datasets, SENSOR_BASE, RESULTS)
    words = json.dumps([{k: v for k, v in r.items() if k not in ("href", "image")} for r in cat["devices"] + cat["datasets"]], ensure_ascii=False)
    return json.dumps(cat, ensure_ascii=False, indent=1) + "\n", found + [f"components: {x}" for x in public_problems(strip_urls(words))]


def _inside(site: Path, rel: str) -> Path:
    target = (site / rel).resolve()
    if not target.is_relative_to(site.resolve()):
        raise ValueError(f"refusing to write outside the site checkout: {rel}")
    return target


def write(site: Path, plan: Plan) -> list[str]:
    """Write a Plan into a site checkout; nothing at all when the lint found a problem."""
    if plan.problems:
        raise SystemExit("Public lint failed, nothing written:\n" + "\n".join(plan.problems))
    for d in MAKE_DIRS:
        _inside(site, d).mkdir(parents=True, exist_ok=True)
    for d in plan.clear:  # only exported sensors' media: other files there (the plotly bundle) stay
        out = _inside(site, d)
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
    for rel, text in plan.texts.items():
        out = _inside(site, rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    for src, rel in plan.copies:
        shutil.copyfile(src, _inside(site, rel))
    return plan.slugs


def only(pub: dict, slug: str) -> dict:
    """pub cut down to one sensor, for exporting it on a machine without the others' results."""
    if slug not in pub["sensors"]:
        raise SystemExit(f"{slug} is not in public_sensors.yaml")
    return {**pub, "sensors": {slug: pub["sensors"][slug]}}


def skipping(pub: dict, slugs: list[str]) -> dict:
    """pub without these sensors, for a machine that lacks their results; their pages stay as they are."""
    unknown = [x for x in slugs if x not in pub["sensors"]]
    if unknown:
        raise SystemExit(f"not in public_sensors.yaml: {', '.join(unknown)}")
    return {**pub, "sensors": {k: v for k, v in pub["sensors"].items() if k not in slugs}}


def main(site: Path, private_config: Path, media: Path, slug: str | None = None, skip: list[str] | None = None) -> list[str]:
    """Export every public sensor, or with slug only that one: its data, MDX and media, plus the sidebar and overview
    built from the full list. The other sensors' files and the shared assets are left as they are. With skip, export
    all but those sensors, shared assets included; the skipped pages' files stay as they are."""
    pub = public_sensors()
    cfg = solve_config(yaml.safe_load(Path(private_config).read_text(encoding="utf-8")))
    part = only(pub, slug) if slug else skipping(pub, skip) if skip else pub
    comps, found = components_json(pub, public_datasets())
    if found:  # before render: the cards draw these labels, and a bad block would stop there with a bare KeyError
        raise SystemExit("Components or public lint failed, nothing written:\n" + "\n".join(found))
    plan = render(part, collect(part, cfg), Path(media), DATA / "photos")
    plan.texts[COMPONENTS] = comps
    if skip:
        nav = json.dumps(sensor_nav(pub), indent=1) + "\n"
        plan.problems += [f"sidebar: {x}" for x in public_problems(nav)]
        plan.texts["site/src/data/sensor-nav.json"] = nav
        plan.texts[f"{DOCS}/index.mdx"] = overview_mdx(pub)
    if slug:
        nav = json.dumps(sensor_nav(pub), indent=1) + "\n"
        plan.problems += [f"sidebar: {x}" for x in public_problems(nav)]
        plan.texts["site/src/data/sensor-nav.json"] = nav
        plan.texts[f"{DOCS}/index.mdx"] = overview_mdx(pub)
        for shared in (f"{DATA_DIR}/sensor.css", "site/src/scripts/sensor-page.js"):
            del plan.texts[shared]
    done = write(Path(site), plan)
    (Path(site) / FOV_JSON).write_text(fov_json(pub, Path(site)), encoding="utf-8")   # from every device page, exported now or before
    return done
