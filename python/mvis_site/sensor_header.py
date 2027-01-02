"""The datasheet header of a sensor page, its specifications table and the folded detail sections."""
from __future__ import annotations

import json

import base64
from datetime import date, timedelta
import re

import numpy as np

from .components import KINDS, label_html
from .geometry import baseline_mm
from .markup import MAP_STAGE, e, each, fov_pair, num, proc_html, td_label
from .sensor_parts import map_panel
from .sensor_rig import rig_drawing, rig_table


_TAG_LABELS = {"measured": "Measured", "not_published": "Not published", "supplier": "Supplier's sheet", "dataset": "Dataset", "catalog": "Catalog"}


def _tag(row: dict) -> str:
    tag = row["tag"]
    if tag in ("maker", "listing"):
        return f'<a class=sd-tag href="{e(row["src"])}">{tag.capitalize()}</a>'
    label = _TAG_LABELS.get(tag, tag)
    return f'<span class=sd-tag>{e(label)}</span>'


def _auto(row: dict, v: dict) -> dict:
    """Baseline and field of view read from the solve, labelled Measured."""
    if row.get("auto") == "baseline":
        b = baseline_mm(v["run"]["cams"])
        return {"v": f"{num(b, 1)} mm" if b else "One camera in this run", "tag": "measured"}
    if row.get("auto") == "fov":
        fov = v["fov"]
        if row.get("cams"):  # cameras that differ, labelled in the order given
            text = ", ".join(f"{lab} {fov_pair(fov[i])}" for lab, i in row["cams"].items())
        else:
            text = fov_pair(fov[0])
        out = {"v": f"Calibrated {text}", "tag": "measured"}
        if row.get("also"):
            out["also"] = row["also"]
        return out
    return row


FOV_FOOT = "~ marks a value read past where the board corners reached. Past the fit: the edge lies beyond where the lens fit holds, so we give no value."

def _fov_row(k: str, row: dict) -> str:
    html = f'{e(row["v"])}{_tag(row)}'
    if row.get("also"):   # a second value from another source, e.g. the maker's chip name under a measured rate
        html += f'<br>{e(row["also"]["v"])}{_tag(row["also"])}'
    return html


def fov_spec(v: dict) -> dict:
    """Specifications row: every camera of the first run, from the calibration."""
    return {"item": "Calibrated field of view", "v": " · ".join(f"cam{i} {fov_pair(f)}" for i, f in enumerate(v["fov"]))}


MAX_WEEKS = 10    # at most this many weekly bars; the mira publish script keeps the same number
VISITS_HOW = "/about/license/#analytics"
VISITS_FOOT = "Visits counted to {} from our site statistics, without our own views and known crawlers; we update the count daily."
VISITS_PILL, VISITS_FOOT_MARK = "<!--visits:pill-->", "<!--visits:foot-->"   # filled by PageTitle.astro
RECENT_DAYS = 7 * MAX_WEEKS   # the pill adds the last-10-weeks number once the counts span this many days


def recent_shown(counted_from: str, counted_to: str) -> bool:
    """True once the counts span the full bar window, so the bars' sum is the visits in the last MAX_WEEKS weeks."""
    return (date.fromisoformat(counted_to) - date.fromisoformat(counted_from)).days >= RECENT_DAYS


def visits_bars(weekly: list[int], top: int | None = None) -> str:
    """A tiny bar mark, one bar per week, oldest first, at most 10 px tall. Alone, a page's busiest week is full height;
    with `top` (the busiest week on any card) every card shares one square-root scale. A zero week is a 1 px stub."""
    peak = max(weekly)
    bars = []
    for i, w in enumerate(weekly):
        h = 1 if not w else round(1 + 9 * (w / top) ** 0.5, 1) if top else max(1, round(10 * w / peak, 1))
        z = " class=z" if w == 0 else ""
        bars.append(f'<rect{z} x="{4.5 * i:g}" y="{round(10 - h, 1):g}" width="3" height="{h:g}" rx=".75"/>')
    width = f"{4.5 * len(weekly) - 1.5:g}"
    label = "Visits per week, oldest first: " + ", ".join(map(str, weekly))
    return f'<svg viewBox="0 0 {width} 10" width="{width}" height="10" role=img aria-label="{e(label)}">{"".join(bars)}</svg>'


def _visits_word(n: int) -> str:
    return f"<b>{n}</b> visit" + ("" if n == 1 else "s")


def visits_html(v: dict | None) -> str:
    """The visit count under the part chips, small counts and 0 included; nothing without an entry."""
    if not v:
        return ""
    tip = (f"Outside visits to this page from {v['since']} to {v['counted_to']}. A visit is the first view of the page from one browser "
           "in 8 hours; we leave out our own views and known crawlers. Bars: visits per week, newest on the right.")
    if not v["visits"]:
        tip = tip.replace(" Bars: visits per week, newest on the right.", "")
        return f'<p class=sd-seen data-pagefind-ignore title="{e(tip)}"><span>No visits counted yet since {e(v["since"])}</span></p>'
    if not recent_shown(v["counted_from"], v["counted_to"]):   # under 10 weeks of counts: recent = total, one number
        return f'<p class=sd-seen data-pagefind-ignore title="{e(tip)}">{visits_bars(v["weekly"])}<span>{_visits_word(v["visits"])} since {e(v["since"])}</span></p>'
    start = (date.fromisoformat(v["counted_to"]) - timedelta(days=RECENT_DAYS)).isoformat()
    tip += f" The last {MAX_WEEKS} weeks run from {start} to {v['counted_to']}."
    recent = sum(v["weekly"])
    if not recent:   # a quiet page keeps its total, with no bars
        tip = tip.replace(" Bars: visits per week, newest on the right.", "")
    bars = visits_bars(v["weekly"]) if recent else ""
    return (f'<p class=sd-seen data-pagefind-ignore title="{e(tip)}">{bars}<span><b>{recent}</b> / <b>{v["visits"]}</b> visits '
            f'(last {MAX_WEEKS} weeks / since {e(v["since"])})</span></p>')


def visits_foot_html(v: dict | None) -> str:
    """The note after the specifications foot on a page with a count; nothing without one."""
    if not v:
        return ""
    return f'<span data-pagefind-ignore> · {e(VISITS_FOOT.format(v["counted_to"]))} <a href="{VISITS_HOW}">How we count</a></span>'


def visits_card_html(v: dict | None) -> str:
    """The quiet visits line at the foot of a /devices/ card. None = the page went live after the count: "New page"."""
    if v is None:
        return ('<span class=sg-seen data-pagefind-ignore title="This page went live after the last count. Its visits show after the next update.">'
                '<span class=sg-n>New page</span><span class=sg-sep aria-hidden=true>·</span><span class="sg-since sg-wide">counted from the next update</span></span>')
    n, weekly = v["visits"], v["weekly"]
    days = (date.fromisoformat(v["counted_to"]) - date.fromisoformat(v["since"])).days + 1
    if n:
        tip = f"{n} outside visit{'' if n == 1 else 's'} to this page since {v['since']}, counted to {v['counted_to']}."
        if days >= 28:
            tip += f" Last 4 weeks: {sum(weekly[-4:])}."
        tip += " Bars: visits per week, oldest first, same scale on every card."
        num = f"<span class=sg-n>{_visits_word(n)}</span>"
    else:
        tip = (f"No outside visits counted since this page went live on {v['since']} (counted to {v['counted_to']}). "
               "Most visits from mainland China are not counted.")
        num = "<span class=sg-n><span class=sg-wide>No visits counted yet</span><span class=sg-narrow>No visits yet</span></span>"
    return (f'<span class=sg-seen data-pagefind-ignore title="{e(tip)}">{visits_bars(weekly, v["top"])}{num}'
            f'<span class=sg-sep aria-hidden=true>·</span><span class=sg-since>since {e(v["since"])}</span></span>')


KEY_ROWS = [("cameras", "Cameras"), ("shutter", "Shutter"), ("fov", "Field of view"), ("baseline", "Baseline"), ("imu", "IMU"), ("output", "Output")]

def partner_id(name: str) -> str:
    """Anchor of a maker's card on About → Acknowledgements; the same rule as partnerId in site/src/data/partners.ts."""
    return "partner-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def supplied_html(s: dict | None) -> str:
    """Strip under a page's header crediting the collaborating maker that recorded the device and shared the recordings
    (credit pass, 2026-12-19); nothing for our own recordings. name and site as in partners.ts."""
    if not s:
        return ""
    return (f'<aside class="sd-thanks sd-supplied" aria-label="Recordings supplied by"><p class=sd-thanks-label>Recordings supplied by</p>'
            f'<p class=sd-thanks-note><a href="{e(s["site"])}">{e(s["name"])}</a> recorded {e(s["what"])} and shared them with us. '
            f'Please acknowledge {e(s["name"])} when you use them. <a href="/about/acknowledgements/#{partner_id(s["name"])}">Thanks card</a></p></aside>')


def recorded_html(r: dict | None) -> str:
    """Strip under a page's header naming the OpenMVIS contributor who recorded the takes (credit decision, 2026-12-25);
    nothing for maker-supplied recordings (supplied_by) or our own."""
    if not r:
        return ""
    return (f'<aside class="sd-thanks sd-recorded" aria-label="Recorded by"><p class=sd-thanks-label>Recorded by</p>'
            f'<p class=sd-thanks-note><a href="{e(r["url"])}">{e(r["name"])}</a>, OpenMVIS contributor, made {e(r["what"])}. '
            f'Please credit OpenMVIS Contributors when you use them. <a href="/about/contributors/#contributors">Contributors</a></p></aside>')


def thanks_html(t: dict | None) -> str:
    """Strip under a page's header thanking the people named in its data; nothing without an entry."""
    if not t:
        return ""
    name = lambda x: f'<a href="{e(x["url"])}">{e(x["name"])}</a>' if x.get("url") else e(x["name"])
    people = "".join(f'<div><b>{name(x)}</b><span>{e(x["role"])}</span></div>' for x in t["people"])
    return f'<aside class=sd-thanks aria-label="With thanks"><p class=sd-thanks-label>With thanks</p><div class=sd-thanks-people>{people}</div><p class=sd-thanks-note>{e(t["note"])}</p></aside>'


def header_html(slug: str, p: dict, h: dict, v: dict) -> str:
    h = dict(h)
    h["key_specs"] = {k: _auto(r, v) for k, r in h["key_specs"].items()}
    missing = [k for k, _ in KEY_ROWS if k not in h["key_specs"]]
    if missing:
        raise SystemExit(f"{p['title']}: header needs {missing}")
    alsos = [(k, r["also"]) for k, r in h["key_specs"].items() if r.get("also")]
    for k, row in [*h["key_specs"].items(), *alsos]:
        if "tag" not in row:   # no silent default: every value says where it came from
            raise SystemExit(f"{p['title']}: {k} needs a tag (maker, listing or one of {', '.join(_TAG_LABELS)})")
        if row.get("tag") in ("maker", "listing") and not str(row.get("src", "")).startswith("https://"):
            raise SystemExit(f"{p['title']}: {k} has no {row['tag']} source")
    if len(h["type"]) > 90:
        raise SystemExit(f"{p['title']}: type line is {len(h['type'])} characters")
    m = h.get("maker")
    maker = f'<a class=sd-maker href="{e(m["url"])}">{e(m["name"])}</a>' if m and m.get("url") else f'<span class="sd-maker none">{e(m["name"] if m else "Maker not confirmed")}</span>'
    fov_v = h["key_specs"]["fov"]["v"]
    foot = h["foot"] + (" · " + FOV_FOOT if "~" in fov_v or "past the fit" in fov_v else "")
    rows = "".join(f'<div class=sd-row><dt>{lab}</dt><dd>{_fov_row(k, h["key_specs"][k])}</dd></div>' for k, lab in KEY_ROWS)
    n = sum(len(g["rows"]) for g in spec_groups(p))
    links = h.get("links", {})
    label = links.get("product_label", f"{m['name']} product page" if m else "Product page")
    try_btn = f'<a class="sd-btn primary" href="#{TRY_PART[1]}" data-goatcounter-click="try-button-{e(slug)}">{TRY_PART[0]}</a>' if live_try(p) else ""
    product = "sd-btn" if try_btn else '"sd-btn primary"'
    btn = try_btn + (f'<a class={product} href="{e(links["product"])}">{e(label)}</a>' if links.get("product") else "") + f'<a class=sd-btn href="#specifications">All specs ({n})</a>'
    more = ", ".join(f'<a href="{e(x["url"])}">{e(x["label"])}</a>' for x in links.get("more", []))
    more = f'<p class=sd-more>{more}</p>' if more else ""
    img = h["image"]
    if img.get("kind") != "photo":  # the Sensors overview card shows the same photo
        raise SystemExit(f"{p['title']}: header image must be a photo")
    art = f'<img src="/media/sensors/{slug}/{e(img["file"])}" alt="{e(img["alt"])}" width="800" height="533">'
    cap = f'<a href="{e(img["url"])}">{e(img["credit"])}</a>' if img.get("url") else e(img["credit"])
    comps = p["components"]  # one label per part, each ending in its source; the Cameras and IMUs page lists them all
    chips = '<p class=sd-chips>' + "".join(label_html(k, x, link=True) for k in KINDS for x in comps[k]) + '</p>'
    # The visit count is not baked in: PageTitle.astro fills these markers from site/src/data/visits.json, so a daily
    # refresh rewrites one file instead of every page's data (site/scripts/export_visits.py).
    return (f'<div class=sd><div class=sd-grid><div class=sd-head>{maker}<h1 id="_top">{e(p["title"])}</h1><p class=sd-type>{e(h["type"])}</p>{chips}{VISITS_PILL}</div>'
            f'<figure class=sd-plate><div class=sd-frame>{art}</div><figcaption>{cap}</figcaption></figure>'
            f'<div class=sd-cta><div class=sd-buttons>{btn}</div>{more}</div>'
            f'<div class=sd-specs><dl class=sd-rows>{rows}</dl><p class=sd-foot>{e(foot)}{VISITS_FOOT_MARK}</p></div></div>{supplied_html(p.get("supplied_by"))}{recorded_html(p.get("recorded_by"))}{thanks_html(p.get("thanks"))}</div>')


def _decode(a):
    if isinstance(a, dict):
        return np.frombuffer(base64.b64decode(a["bdata"]), dtype=a["dtype"])
    return np.array(a, float)


def proc_preview(v: dict) -> str:
    """A light static picture of the board and rig path, shown on phones before the 3D figure loads."""
    p = v.get("views") or v["process"]
    eye = np.array([1.4, -1.4, 0.8])
    fw = -eye / np.linalg.norm(eye)
    rt = np.cross(fw, [0, 0, 1.0])
    rt = rt / np.linalg.norm(rt)
    up = np.cross(rt, fw)
    pr = lambda q: np.c_[q @ rt, q @ up]
    if v.get("views"):   # the canvas player's spec
        path = pr(np.array(p["xyz"], float)[::3])
        ring = p.get("board", {}).get("outline")
        board = pr(np.array(ring + ring[:1], float)) if ring else path[:0]
    else:
        path = pr(np.array(p["spec"]["xyz"], float)[::3])
        out = next((t for t in p["data"] if t.get("name") == "Board Outline"), None)
        board = pr(np.c_[_decode(out["x"]), _decode(out["y"]), _decode(out["z"])]) if out else path[:0]
    board = board[~np.isnan(board).any(axis=1)]
    allp = np.vstack([path, board])
    lo, hi = allp.min(0), allp.max(0)
    W, H = 400, 220
    s = min((W - 40) / np.ptp(allp[:, 0]), (H - 40) / np.ptp(allp[:, 1]))
    S = lambda q: " ".join(f"{W / 2 + s * (x - (lo[0] + hi[0]) / 2):.1f},{H / 2 - s * (y - (lo[1] + hi[1]) / 2):.1f}" for x, y in q)
    return (f'<svg viewBox="0 0 {W} {H}" aria-hidden="true"><polygon points="{S(board)}" fill="var(--strong)" fill-opacity=".1" stroke="var(--muted)"/>'
            f'<polyline points="{S(path)}" fill="none" stroke="var(--accent)" stroke-width="2"/></svg>')


PROCESS_VIEWS_LEAD = ("<p>The path of the rig around the board, as MVIS solved it. To explore it:</p><ul class=list>"
                      "<li>Press <b>Play</b> or drag the bar to follow the path.</li><li>Use the <b>view buttons</b> to change the view.</li>"
                      "<li>Pick a <b>camera card</b> to put that camera on the frustum, the pyramid that shows its view.</li></ul>"
                      "<p>Each card draws the board from the solved pose, with the corners MVIS detected. This player shows no camera images.</p>")


def views_mb(v: dict) -> str:
    """The process spec's download size, for the phone opener."""
    n = len(json.dumps(v["views"], separators=(",", ":"))) / 1e6
    return f"about {n:.0f} MB" if n >= 1.5 else "about 1 MB" if n >= 0.5 else "under 1 MB"


def process_block(slug: str, v: dict, i: int, media: str | None = None) -> str:
    """One variant's calibration process: the MVIS canvas player (fetched when scrolled into view) when the run has
    view data, else the older Plotly figure. media is the folder the views file is served from (default: the sensor's)."""
    if v.get("views"):
        media = media or f"/media/sensors/{slug}"
        return (f'<div class=proc-wrap><button type=button class=proc-open hidden>{proc_preview(v)}<span>Explore in 3D ({views_mb(v)})</span></button>'
                f'<div class="mvv" data-mvv="scene" data-mode="site" data-src="{media}/views{i}.json"></div></div>')
    return (f'<div class=proc-wrap><button type=button class=proc-open hidden>{proc_preview(v)}<span>Explore in 3D (about 5 MB)</span></button>'
            f'{_plotly_play(v, i)}</div>')


def _plotly_play(v: dict, i: int) -> str:
    """The Plotly process figure with a text-presentation play glyph (U+FE0E keeps emoji rendering off)."""
    return proc_html(v, i).replace("▶ Play", "▶\ufe0e Play")


PCHIPS = ('<div class=pchips><span><i style="background:#9333ea"></i>Board corners</span><span><i class=ln style="background:#2563eb"></i>Rig path, darker is later</span>'
          '<span><i style="background:#16a34a"></i>Start</span><span><i style="background:#f59e0b"></i>Current position</span></div>')

# Hardware tag -> group title, in the order the groups appear. The maker's name is in the header, so no Maker group.
SPEC_GROUPS = {"Maker": "Published by the maker", "File": "Stored in the video file by the camera", "Scanner": "Stored in the scanner's calibration files", "Supplier": "From the supplier's sheet", "Listing": "From the seller's listing",
               "Dataset": "From the dataset", "Catalog": "From our catalog", "Measured": "Measured in these recordings",
               "Unknown": "Not published"}
NOT_GIVEN = ("Not published", "Not given", "Not recorded", "Not stated", "Not confirmed")


def spec_groups(p: dict) -> list:
    """The specifications in SPEC_GROUPS order: hand-written groups, or the page's hardware rows grouped by their tag.
    The calibrated field of view joins the Measured group. A title or tag outside SPEC_GROUPS is an error."""
    h = p["header"]
    order = list(SPEC_GROUPS.values())
    measured = SPEC_GROUPS["Measured"]
    groups: dict[str, list] = {}
    if h.get("groups"):
        for g in h["groups"]:
            if g["title"] not in order:
                raise ValueError(f"{p.get('title')}: unknown spec group {g['title']!r}")
            groups.setdefault(g["title"], []).extend(g["rows"])
    else:
        unknown = []
        for item, val, tag in p["hardware"]:
            if tag not in SPEC_GROUPS:
                raise ValueError(f"{p.get('title')}: {item} has unknown tag {tag!r}")
            if tag == "Unknown":
                unknown.append(item if val in NOT_GIVEN else f"{item}: {val}")
            else:
                groups.setdefault(SPEC_GROUPS[tag], []).append({"item": item, "v": val})
        if unknown:
            groups[SPEC_GROUPS["Unknown"]] = [{"item": "Open", "v": ", ".join(unknown)}]
    if p.get("_fov_spec"):
        groups.setdefault(measured, []).append(p["_fov_spec"])
    return [{"title": t, "rows": groups[t]} for t in order if t in groups]


def specs_html(p: dict, v: dict) -> str:
    h = p["header"]
    out = []
    for g in spec_groups(p):
        out.append(f'<tr class=grp><th colspan=2>{e(g["title"])}</th></tr>')
        for r in g["rows"]:
            val = e(r["v"])
            if r.get("url"):
                val = f'<a href="{e(r["url"])}">{val}</a>'
            elif r.get("src"):
                val += f' (<a href="{e(r["src"])}">source</a>)'
            out.append(f'<tr><td>{e(r["item"])}</td><td>{val}</td></tr>')
    note = f'<p class=note>{e(h["spec_note"])}</p>' if h.get("spec_note") else ""
    if h.get("contact"):
        rows = "".join(f'<tr><td>{e(r["item"])}</td><td>' + (f'<a href="{e(r["url"])}">{e(r["v"])}</a>' if r.get("url") else e(r["v"])) + "</td></tr>" for r in h["contact"])
        note += fold("sales-contact", "Sales contact", "Provided by the maker", f"<div class=scroll><table class=spec-table><tbody>{rows}</tbody></table></div>")
    return f'<div class=scroll><table class=spec-table><tbody>{"".join(out)}</tbody></table></div>{note}'


def per_tab(vs: list, fn) -> str:
    """A fold's one-line key for each tab: inline spans the tab buttons show and hide like the `.v` blocks."""
    if len(vs) == 1:
        return fn(vs[0])
    return "".join(f'<span class=v data-v="{i}"{" hidden" if i else ""}>{fn(v)}</span>' for i, v in enumerate(vs))


# Folds open when the page loads (user, 2026-11-15): the IMU scales and the timing scale are read at a glance.
OPEN_FOLDS = ("imu", "timing")


def fold(fid: str, title: str, key: str, body: str) -> str:
    opened = " open" if fid in OPEN_FOLDS else ""
    return f'<details class=fold id="{fid}"{opened}><summary>{e(title)} <span>{key}</span></summary><div>{body}</div></details>'


def ticks(text: str) -> str:
    """Escaped text with `x` spans as <code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", e(text))


def live_try(p: dict) -> dict | None:
    """The page's try_it, unless its replay is still pending (replay: pending): no box goes live before the hosted
    configs reproduce the published values from a fresh download."""
    t = p.get("try_it")
    return t if t and t.get("replay") != "pending" else None


def try_commands(t: dict) -> dict[str, str]:
    """The shell text of the "Calibrate it yourself" box (install, download, run), one source for the page and the replay
    check (mira scripts/mvis/web_pages/device_try_it). try_it: folder, config (required); data: the one recording in the
    folder the config reads (download only that, plus README.md and config/, instead of every take; not results/, which the
    public-page lint reads as an internal path); fetch: a recording kept
    in another Hub dataset ({repo, label, files: [...]} or {repo, label, include: "..."}), downloaded into the folder;
    extras: pip extras (default apriltag,ros1); prep: a command to run before the solve (its tools/ folder comes too);
    site_files: config files served from this site under /try/<folder>/ instead of the Hub (a folder whose Hub copy holds
    only recordings): the Hub download is then the data file alone, and curl fetches these into the folder."""
    folder, f, site = t["folder"], t.get("fetch"), t.get("site_files")
    picks = ([f"{folder}/{t['data']}"] if site else [f"{folder}/*"] if not t.get("data")
             else [f"{folder}/{x}" for x in ("README.md", "config/*", t["data"]) + (("tools/*",) if t.get("prep") else ())])
    get = ("hf download calibench-vi/community --repo-type dataset \\\n  " + " ".join(f'--include "{x}"' for x in picks)
           + f" \\\n  --local-dir calibench-community\ncd calibench-community/{folder}")
    for x in site or ():
        get += f"\ncurl -fsSL --create-dirs -o {x} https://openmvis.com/try/{folder}/{x}"
    if f:
        what = " ".join(f["files"]) if "files" in f else f'--include "{f["include"]}"'
        get += f"\nhf download {f['repo']} {what} \\\n  --repo-type dataset --local-dir ."
    return {"install": f'pip install "pymvis[{t.get("extras", "apriltag,ros1")}]" huggingface_hub', "download": get,
            "run": (f'{t["prep"]}\n' if t.get("prep") else "") + f'mvis cam-imu -c {t["config"]}'}


def try_box(p: dict) -> str:
    """The "Calibrate it yourself" section at the end of the page, for a page whose hosted configs were replayed (p["try_it"]).
    try_it: the fields of try_commands, plus size and time (required); others: a line on the other takes; own: how to
    run it on your own unit.
    GoatCounter counts clicks on its Hugging Face link as try-hub-<folder>."""
    t = live_try(p)
    if not t:
        return ""
    name, folder, f = e(p["card"].get("name", p["title"])), t["folder"], t.get("fetch")
    hub = f'https://huggingface.co/datasets/calibench-vi/community/tree/main/{e(folder)}'
    pre = lambda s: f"<pre><code>{e(s)}</code></pre>"
    c = try_commands(t)
    also = (f' The recording itself comes from the <a href="https://huggingface.co/datasets/{e(f["repo"])}">{e(f["label"])}</a> '
            "on Hugging Face.") if f else ""
    steps = [
        "<b>Install</b> MVIS and the Hugging Face tool:" + pre(c["install"]),
        f'<b>Download</b> ({e(t["size"])}) from the <a href="{hub}" data-goatcounter-click="try-hub-{e(folder)}">{name} folder on Hugging Face</a>. '
        f"You need no account.{also}" + pre(c["download"]),
        "<b>Calibrate:</b>" + pre(c["run"]) + "Your result and HTML report land in <code>replay/</code>. "
        "Compare them with the values on this page." + (f" {ticks(t['others'])}" if t.get("others") else ""),
    ]
    own = f'<p><b>Have your own {name}?</b> {ticks(t["own"])} See <a href="/guides/calibration-motion/">Calibration motion</a> for how to move.</p>' if t.get("own") else ""
    more = (own + '<p><b>Have another camera or IMU module?</b> Send us a recording and we calibrate it with MVIS, Kalibr and Basalt and '
            'publish it in the Device wiki. See <a href="/contribute/submit-dataset/">Submit a dataset</a>.</p>')
    return (f'<section class=try><p>The recording on this page is free to download. '
            f'You can run the same calibration on your own computer in {e(t["time"])}. No ROS needed.</p>'
            '<ol>' + "".join(f"<li>{x}</li>" for x in steps) + '</ol>'
            f'<details class=fold id=try-more><summary>{"Your own device, or another module" if own else "Another camera or IMU module"}</summary><div>{more}</div></details></section>')


TILE_TERMS = ("<p class=sd-note>Reprojection is how far, in pixels, the detected corners lie from where the solve puts them. "
              "$t_d$ is the camera–IMU time offset, and the lever arm is the camera–IMU position offset.</p>")

# Results first, then the caveats and reference, then the data and how to rerun it (order since 2026-11-26).
HEADER_PARTS = [("Demo and values", "glance"), ("Calibration process", "process"), ("Solved rig", "rig"), ("Detailed results", "detail"),
                ("Limits", "limits"), ("Specifications", "specifications"), ("How it was run", "run"), ("Dataset", "dataset")]
TRY_PART = ("Calibrate it yourself", "calibrate-it-yourself")   # last, only on pages with try_it; the key is also its anchor


def header_sections(p: dict) -> list[tuple[str, str]]:
    """(heading, part) of a datasheet page in page order. A page with the public YAML key ``highlight`` ({title, blocks},
    blocks as in ``discussion``) has it as its own section after the demo."""
    own = [(p["highlight"]["title"], "highlight")] if p.get("highlight") else []
    return HEADER_PARTS[:1] + own + HEADER_PARTS[1:] + ([TRY_PART] if live_try(p) else [])


def discussion_html(p: dict) -> str:
    """The page's own discussion blocks (public YAML key ``discussion``): a heading, paragraphs (`x` as code) and an optional table each.
    Shown under the solved rig (a ``highlight`` in its own section), the same on every tab."""
    out = ""
    for d in p.get("discussion", []):
        out += (f'<h3 class=rig-h>{e(d["title"])}</h3>' if d.get("title") else "") + "".join(f"<p>{ticks(x)}</p>" for x in d.get("text", []))
        if d.get("table"):
            t = d["table"]
            out += ("<div class=scroll><table><thead><tr>" + "".join(f"<th>{e(h)}</th>" for h in t["head"]) + "</tr></thead><tbody>"
                    + "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in t["rows"]) + "</tbody></table></div>")
        out += "".join(f"<p>{ticks(x)}</p>" for x in d.get("after", []))
    return out


def header_parts(slug: str, p: dict, vs: list, parts: dict) -> dict:
    """The datasheet layout for a page with a header: adds header and specifications, rewrites glance, process, rig and
    detail. Sets p["_runs"] and p["_fov_spec"], and changes parts in place, so pass copies."""
    h = p["header"]
    p["_runs"] = len(vs)
    p["_fov_spec"] = fov_spec(vs[0])
    parts["header"] = header_html(slug, p, h, vs[0])
    parts["specifications"] = specs_html(p, vs[0])
    if live_try(p):
        parts[TRY_PART[1]] = try_box(p)
    if p.get("highlight"):
        parts["highlight"] = discussion_html({"discussion": p["highlight"]["blocks"]})
    band = re.search(r'<div class=band>.*</div>$', parts["glance"], re.S).group(0)
    tabs = re.search(r'<div class=vtabs.*?</div>', parts["lead"], re.S)
    parts["glance"] = (tabs.group(0) if tabs else "") + f'<p>{e(p["lead"])}</p>' + band + TILE_TERMS + f'<p class=sd-note>{e(p["limits"][0])}</p>'
    parts["process"] = (PROCESS_VIEWS_LEAD if any(x.get("views") for x in vs) else
                        "<p>The path of the rig around the board, as MVIS solved it. Press Play or drag the bar to follow it. Use the buttons to change the view.</p>")
    parts["process"] += each({"variants": vs}, lambda x, i: process_block(slug, x, i))
    if not all(x.get("views") for x in vs):
        parts["process"] += PCHIPS
    parts["rig"] = (f'<p>The solved rig in 3D, to scale. Tap a sensor to see its values. In full screen you can rotate and zoom. Grid squares are 20 mm.</p>{MAP_STAGE}{map_panel()}'
                    '<h3 class=rig-h>To scale, from above and the front</h3>' + each({"variants": vs}, lambda x, i: rig_drawing(x) + rig_table(x))
                    + '<p class=rig-note>Solved by MVIS. Lever arms (camera–IMU position offsets) are in the IMU frame. Rotation is log(R), camera in the IMU frame.</p>'
                    + discussion_html(p))
    tga_key = per_tab(vs, lambda x: f'Gyro–accel time offset $t_{{ga}}$ {num(x["run"].get("t_ga_ms"), 2, True)} ms')
    td_key = per_tab(vs, lambda x: f'{td_label(x["run"]["cams"][0]["td_ms"], x["readout_ms"][0], x["run"]["cams"][0]["name"])[0]} {num(x["run"]["cams"][0]["td_ms"], 2, True)} ms')
    parts["detail"] = (fold("lens", "Lens", "Calibrated field of view", parts["lens"]) + fold("imu", "IMU", tga_key, parts["imu"])
                       + fold("timing", "Timing", td_key, parts["timing"])
                       + (fold("board-shape", "Board shape", per_tab(vs, lambda x: f'peak to peak {x["board_shape"]["p2p_mm"]:.1f} mm' if x.get("board_shape") else ""), parts["board_shape"])
                          if any(x.get("board_shape") for x in vs) and parts.get("board_shape") else "")
                       + fold("full-results", "Full results", "Every solved parameter", parts["results"]))
    return parts
