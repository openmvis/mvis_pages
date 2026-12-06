"""The Results column of the download tables: per recording, its MVIS result, the config behind it and the OpenMVIS
version (datasets cleanup stage 3b).

Sources: python/data/recording_results.yaml for calibench-vi/results (the leaderboard batch and the studies), and the
community folders themselves, where every <device>/config/**.yaml that names a recording sits beside its results/
folder and that folder's report.html names the OpenMVIS version. The output, site/src/data/recording_results.json, is
keyed by "<repo>/<set>" like the download tables:

  {"datasets/virig-5imus-4cams": {"page": "/benchmark/results/...",
     "rows": {"5imus_4cams_01": [{"label": "", "result": url, "config": url, "version": "main 02e58594"}]}}}

`result` is empty for the batch sets (no per-recording result; the row links the page instead).
"""
from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

import yaml

from . import downloads

HUB = downloads.HUB
DATA = Path(__file__).resolve().parents[1] / "data" / "recording_results.yaml"
OUT = Path("site/src/data/recording_results.json")
SKIP_CONFIG = re.compile(r"(^|/)(camera_input[^/]*|cam_only[^/]*|board_shape[^/]*)\.yaml$")


def url(repo: str, kind: str, path: str) -> str:
    return f"{HUB}/datasets/calibench-vi/{repo}/{kind}/main/{urllib.parse.quote(path)}"


def fill(template: str, groups: tuple[str, ...]) -> str:
    """'looper_{1:int}' with ('03',) -> 'looper_3'; '{1:02}' pads; '{1}' as matched; {stem} is left for later."""
    def one(m):
        g = groups[int(m.group(1)) - 1]
        return str(int(g)) if m.group(2) == "int" else f"{int(g):02d}" if m.group(2) == "02" else (g or "")
    return re.sub(r"\{(\d+)(?::(int|02))?\}", one, template)


def stem(path: str) -> str:
    """configs/.../cam_imu_bag01.yaml -> bag01; cam_camcalib_r1.yaml -> camcalib_r1."""
    return re.sub(r"^(cam_imu_|cam_)", "", path.rsplit("/", 1)[-1].removesuffix(".yaml"))


def paths_in(text: str) -> list[str]:
    """Every path a config names (path:, source_path:, ...), as written."""
    return [p.strip("'\"") for p in re.findall(r"^\s*(?:-\s*)?\w*path:\s*(\S+)", text, re.M)]


def match_recording(text: str, names: set[str]) -> str | None:
    """The recording a config reads, by its path components: a component equal to a recording name, its name plus a
    form ending (_lite.bag, .bag, ...), or its name followed by "_" (MIC01_camcalib1 -> MIC01). Longest name wins."""
    hits = set()
    for p in paths_in(text):
        for comp in p.split("/"):
            _, base = downloads.recording_of(comp) if comp.endswith((".bag", ".mcap")) else ("", comp)
            hits |= {n for n in names if base == n or comp.startswith(n + "_")}
    return max(hits, key=len) if hits else None


def device_recording(bag: str, dev: str, names: dict, aliases: dict) -> tuple[str, str]:
    """(recording, form) of the bag a community config reads. The name is looked up as written, through the download
    list's aliases, and then with trailing "_<word>" parts dropped, because some hosted configs name the local working
    copy (alg_avs115d_01_sharp.bag, myCalibrate_lite_imudedup.bag) rather than the hosted file."""
    name = bag.rsplit("/", 1)[-1]
    form = "lite" if "_lite" in name else downloads.form(name) or "full"
    base = downloads.recording_of(name)[1].replace("_lite", "")
    mine = set().union(*[v for k, v in names.items() if k.split("/")[1] == dev] or [set()])
    parts = base.split("_")
    for n in range(len(parts), 0, -1):
        cand = "_".join(parts[:n])
        cand = aliases.get(cand, cand)
        if cand in mine:
            return cand, form
    return base, form


def labels(entries: list[dict]) -> None:
    """A label only where a recording has several results. Batch entries keep their family label (T6, T7, ...). Within
    the study runs and within the device runs: the form when the forms differ, else the name parts that differ
    (mono02_cam0_r1 / mono02_cam2_r1 -> cam0 / cam2; imucalib_r1 / imucalib_r1_kalibr -> default / Kalibr IMU model).
    A lone device run beside other results is "device run"; a lone study run gets no label."""
    if len(entries) < 2:
        for e in entries:
            e["label"] = e.get("label", "") if e["group"] == "batch" else ""
        return
    for group in ("run", "device"):
        rest = [e for e in entries if e["group"] == group]
        if len(rest) == 1:
            rest[0]["label"] = "device run" if group == "device" else ""
            continue
        if not rest:
            continue
        forms = [e.get("form", "") for e in rest]
        if len(set(forms)) == len(forms) and all(forms):
            for e in rest:
                e["label"] = e["form"]
            continue
        parts = [e["name"].replace("/", "_").split("_") for e in rest]
        common = set.intersection(*map(set, parts))
        for e, p in zip(rest, parts):
            e["label"] = " ".join(x for x in p if x not in common) or "default"
        if {e["label"] for e in rest} == {"default", "kalibr"}:
            for e in rest:
                e["label"] = {"default": "default IMU model", "kalibr": "Kalibr IMU model"}[e["label"]]


def version_of_report(html: str) -> str:
    m = re.search(r"OpenMVIS v(\d+\.\d+\.\d+\S*?)[\s<\"]", html)
    return m.group(1) if m else ""


def build(lists: dict[str, list[dict]], results_tree: list[str], community_tree: list[str], fetch, spec: dict | None = None) -> dict:
    """lists: the download lists by repo name; *_tree: file paths; fetch(repo, path) -> the file's text."""
    spec = spec or yaml.safe_load(DATA.read_text())
    names = {}                                            # "<repo>/<set>" -> recording names
    where = {}                                            # recording -> "<repo>/<set>" (community wins a clash)
    for repo in ("datasets", "community"):
        for f in lists[repo]:
            if f.get("recording"):
                names.setdefault(f"{repo}/{f['set']}", set()).add(f["recording"])
                where[f["recording"]] = f"{repo}/{f['set']}"
    out: dict[str, dict] = {}

    def add(key, rec, entry):
        out.setdefault(key, {"page": "", "rows": {}})["rows"].setdefault(rec, []).append(entry)

    for key, s in spec["batch"]["sets"].items():
        out.setdefault(key, {"page": "", "rows": {}})["page"] = s["page"]
        for rule in s["configs"]:
            for p in results_tree:
                m = re.fullmatch(rule["match"], p)
                if m:
                    rec = fill(rule["recording"], m.groups())
                    if rec in names.get(key, ()):
                        add(key, rec, {"group": "batch", "label": fill(rule["label"], m.groups()), "result": "",
                                       "config": url("results", "blob", p), "version": spec["batch"]["version"]})
    for key, s in spec["runs"].items():
        out.setdefault(key, {"page": "", "rows": {}})["page"] = s["page"]
        for rule in s["configs"]:
            for p in results_tree:
                m = re.fullmatch(rule["match"], p)
                if not m:
                    continue
                rec = (match_recording(fetch("results", p) or "", names.get(key, set())) if rule["recording"] == "from_config"
                       else fill(rule["recording"], m.groups()))
                res = rule["result"].replace("{stem}", stem(p))
                if rec in names.get(key, ()) and any(q.startswith(res + "/") for q in results_tree):
                    add(key, rec, {"group": "run", "name": stem(p), "result": url("results", "tree", res),
                                   "config": url("results", "blob", p), "version": s["version"]})
    have = set(community_tree)
    aliases = {k.rsplit("/", 1)[-1]: v for k, v in downloads._aliases("community").items()}
    for p in community_tree:
        dev, _, rest = p.partition("/")
        if not rest.startswith("config/") or not p.endswith(".yaml") or SKIP_CONFIG.search(p):
            continue
        sub = rest.removeprefix("config/")
        res = f"{dev}/results/" + (sub.rsplit("/", 1)[0] if "/" in sub else "") if sub.endswith("cam_imu.yaml") else f"{dev}/results/{sub.removesuffix('.yaml')}"
        res = res.rstrip("/")
        if f"{res}/cam_imu.json" not in have:
            continue
        text = fetch("community", p) or ""
        bags = [b for b in paths_in(text) if b.endswith((".bag", ".mcap"))]
        if not bags:
            continue
        rec, form = device_recording(bags[0], dev, names, aliases)
        key = where.get(rec)
        if not key:
            continue
        ver = (version_of_report(fetch("community", f"{res}/report.html") or "") if f"{res}/report.html" in have
               else spec.get("community_versions", {}).get(res, ""))
        add(key, rec, {"group": "device", "name": res.split("/results", 1)[1].strip("/") or "main", "form": form,
                       "result": url("community", "tree", res), "config": url("community", "blob", p), "version": ver})
    for key, s in out.items():
        for entries in s["rows"].values():
            entries.sort(key=lambda e: (["batch", "run", "device"].index(e["group"]), e.get("form") != "full",
                                        e.get("label", ""), e.get("name", ""), e["config"]))
            labels(entries)
            for e in entries:
                for k in ("name", "form", "group"):
                    e.pop(k, None)
    return {k: out[k] for k in sorted(out) if out[k]["rows"]}


def main(site: Path, opener=None) -> dict:
    import urllib.request
    opener = opener or urllib.request.urlopen
    lists = {n: json.loads((site / "site/public/downloads" / f"{n}.json").read_text())["files"] for n in ("datasets", "community")}
    trees = {}
    for n in ("results", "community"):
        _, tree = downloads.hub_state(f"calibench-vi/{n}", opener)
        trees[n] = [x["path"] for x in tree if x["type"] == "file"]

    def fetch(repo, path):           # a failed download stops the export: a skipped file would drop a result silently
        with opener(urllib.request.Request(url(repo, "resolve", path), headers={"User-Agent": "mvis-site"}), timeout=60) as r:
            return r.read().decode("utf-8", "replace")

    doc = build(lists, trees["results"], trees["community"], fetch)
    (site / OUT).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return {k: sum(len(v) for v in s["rows"].values()) for k, s in doc.items()}
