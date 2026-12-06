"""The download lists: every file of the two Hub dataset repositories with its size, SHA-256 and plain links.

The lists are published at /downloads/<name>.json and /downloads/<name>.csv, so a script (curl, Python, MATLAB
webread + websave) can fetch any file with no Hugging Face account. The DownloadTable component reads the same JSON.
Each file has two links: `url` follows `main`, `url_fixed` stays on the commit the list was made from.
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

HUB = "https://huggingface.co"
REPOS = {"datasets": "calibench-vi/datasets", "community": "calibench-vi/community"}
SKIP = {".gitattributes"}
COLUMNS = ("folder", "path", "bytes", "sha256", "url", "url_fixed", "kind", "form", "set", "recording")
# recordings whose files do not pair by name: {list name: {"<set>/<name from the file>": "<recording>"}}
ALIASES = Path(__file__).resolve().parents[1] / "data" / "download_aliases.yaml"


def _get(url: str, opener=urllib.request.urlopen):
    """JSON body and the next page's address (the Hub pages its file tree with a Link header). No token is sent: the
    lists must describe what an anonymous user gets."""
    with opener(urllib.request.Request(url, headers={"User-Agent": "mvis-site"}), timeout=60) as r:
        nxt = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link") or "")
        return json.load(r), nxt.group(1) if nxt else None


def hub_state(repo: str, opener=urllib.request.urlopen) -> tuple[str, list[dict]]:
    """The repository's current commit and its whole file tree at that commit. Stops if the repository is gated: the
    lists would then promise links that need an account."""
    info, _ = _get(f"{HUB}/api/datasets/{repo}", opener)
    if info.get("gated") or info.get("private"):
        raise SystemExit(f"{repo} is gated or private: its files cannot be downloaded without an account")
    commit, tree, url = info["sha"], [], f"{HUB}/api/datasets/{repo}/tree/{info['sha']}?recursive=true&limit=1000"
    while url:
        page, url = _get(url, opener)
        tree += page
    return commit, tree


def _moved_to_full(tree: list[dict]) -> set[str]:
    """Old paths of recordings that now live in their dataset's full/ folder. A set's full recordings are copied to
    <dataset>/full/ first and the old paths are removed about a week later; between the two, the same file (same
    SHA-256) is at both paths. The lists name only the full/ one, so no link in them breaks when the old path goes.
    Once the old paths are gone this matches nothing."""
    sha = {x["path"]: x.get("lfs", {}).get("oid") for x in tree if x["type"] == "file"}
    # <dataset>/full/<rest> (the VI-Rig sets and their sweeps) or <dir>/full/<name> (community data/ folders)
    full = lambda p: ("{}/full/{}".format(*p.split("/", 1)), "{}/full/{}".format(*p.rsplit("/", 1)))
    return {p for p, oid in sha.items() if oid and "/" in p and any(sha.get(q) == oid for q in full(p))}


def kind(path: str) -> str:
    """"lite" for a lite recording (<dataset>/<name>_lite.bag), "full" for a full recording (<dataset>/full/<name>.bag),
    "" for every other file. Only bags directly in those two folders count, so one folder filtered by kind gives exactly
    its recordings: the sweep and sample bags, which also end in _lite.bag, stay ""."""
    parts = path.split("/")
    if len(parts) == 2 and parts[1].endswith("_lite.bag"):
        return "lite"
    if len(parts) == 3 and parts[1] == "full" and parts[2].endswith(".bag"):
        return "full"
    return ""


def form(path: str) -> str:
    """Which form of a recording a file is, by its name at any folder depth: "lite" (<name>_lite.bag), "ros2"
    (<name>_lite.mcap, the lite recording as one ROS 2 file), "raw" (<name>_raw.bag, the as-recorded twin of a full
    recording), "full" (any other .bag), "" for everything else and for the bags under samples/ (one clip in three
    encodings, not forms of one recording)."""
    if "/samples/" in f"/{path}":
        return ""
    name = path.rsplit("/", 1)[-1]
    for end, f in (("_lite.bag", "lite"), ("_lite.mcap", "ros2"), ("_raw.bag", "raw")):
        if name.endswith(end):
            return f
    return "full" if name.endswith(".bag") else ""


def recording_of(path: str) -> tuple[str, str]:
    """(set, recording) of a recording file: the folder without its full/ part, and the file name without the form's
    ending. ("virig-4imus-4cams/full/4imus_4cams_01_raw.bag" -> ("virig-4imus-4cams", "4imus_4cams_01").)"""
    folder, _, name = path.rpartition("/")
    s = "/".join(x for x in folder.split("/") if x != "full")
    return s, re.sub(r"(_lite\.bag|_lite\.mcap|_raw\.bag|\.bag)$", "", name)


def pairs_ok(files: list[dict]) -> list[str]:
    """What stops an export: two files in one table cell (same set, recording and form), or a lite, ROS 2 or raw file
    whose recording has no full file."""
    cells, forms, bad = {}, {}, []
    for f in files:
        if f["form"]:
            key = (f["set"], f["recording"], f["form"])
            if key in cells:
                bad.append(f"{cells[key]} and {f['path']}: both {f['form']} of {f['set']}/{f['recording']}")
            cells[key] = f["path"]
            forms.setdefault((f["set"], f["recording"]), set()).add(f["form"])
    bad += [f"{s}/{r}: {', '.join(sorted(fs))} but no full recording (alias in {ALIASES.name}?)"
            for (s, r), fs in sorted(forms.items()) if "full" not in fs]
    return bad


def _aliases(name: str) -> dict:
    import yaml
    return (yaml.safe_load(ALIASES.read_text()) or {}).get(name) or {}


def rows(repo: str, commit: str, tree: list[dict], aliases: dict | None = None) -> list[dict]:
    """One row per file, sorted by path. sha256 is the Hub's LFS checksum; a small text file kept in git has none ("",
    so every row has the same fields and MATLAB reads the list as one struct array)."""
    out, moved, aliases = [], _moved_to_full(tree), aliases or {}
    for x in tree:
        path = x["path"]
        if x["type"] != "file" or path in SKIP or path in moved:
            continue
        q = urllib.parse.quote(path)
        out.append({"folder": path.split("/")[0] if "/" in path else "", "path": path, "bytes": x["size"],
                    "sha256": x.get("lfs", {}).get("oid", ""),
                    "url": f"{HUB}/datasets/{repo}/resolve/main/{q}", "url_fixed": f"{HUB}/datasets/{repo}/resolve/{commit}/{q}",
                    "kind": kind(path), "form": form(path), "set": "", "recording": ""})
        if out[-1]["form"]:
            s, r = recording_of(path)
            out[-1].update(set=s, recording=aliases.get(f"{s}/{r}", r))
    return sorted(out, key=lambda r: r["path"])


def as_csv(files: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(files)
    return buf.getvalue()


def write(site: Path, name: str, repo: str, commit: str, files: list[dict]) -> None:
    out = site / "site" / "public" / "downloads"
    out.mkdir(parents=True, exist_ok=True)
    doc = {"repository": repo, "commit": commit, "licence": "https://openmvis.com/about/license/#datasets", "files": files}
    (out / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    (out / f"{name}.csv").write_text(as_csv(files))


def _size(url: str, opener=urllib.request.urlopen) -> int:
    """The size a plain HEAD request reports for a link, redirects followed; -1 if the server names none."""
    with opener(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "mvis-site"}), timeout=60) as r:
        return int(r.headers.get("Content-Length") or -1)


def check(site: Path, opener=urllib.request.urlopen) -> list[str]:
    """What is wrong with the published lists, seen with no token: a repository that is gated again, or a link that
    no longer answers with the listed size. One link per folder is tried, its largest file (the recording, not the
    README), so a moved or removed folder shows up without a request per file. A folder also gets the largest file of
    each recording form tried (lite, ROS 2, raw, full): the largest file there is one form only."""
    bad = []
    for name, repo in REPOS.items():
        try:
            info, _ = _get(f"{HUB}/api/datasets/{repo}", opener)
        except OSError as e:  # URLError, HTTPError and a plain timeout
            bad.append(f"{repo}: {e}")
            continue
        if info.get("gated") or info.get("private"):
            bad.append(f"{repo} is gated or private: its links now need an account")
            continue
        largest = {}
        for f in json.loads((site / "site" / "public" / "downloads" / f"{name}.json").read_text())["files"]:
            for key in [f["folder"]] + ([f"{f['folder']} {f['form']}"] if f.get("form") else []):
                if f["bytes"] > largest.get(key, {"bytes": -1})["bytes"]:
                    largest[key] = f
        for f in {f["path"]: f for f in largest.values()}.values():     # a folder's largest file may be its form's too
            try:
                got = _size(f["url"], opener)
            except OSError as e:  # URLError, HTTPError and a plain timeout
                bad.append(f"{f['url']}: {e}")
                continue
            if got != f["bytes"]:
                bad.append(f"{f['url']}: {got} bytes, the list says {f['bytes']} (run export_downloads.py)")
    return bad


def main(site: Path, opener=urllib.request.urlopen) -> dict[str, int]:
    """Write both lists into a site checkout; returns the file count per list."""
    done = {}
    for name, repo in REPOS.items():
        commit, tree = hub_state(repo, opener)
        files = rows(repo, commit, tree, _aliases(name))
        bad = pairs_ok(files)
        if bad:
            raise SystemExit(f"{repo}: the download table cannot be drawn:\n  " + "\n  ".join(bad))
        write(site, name, repo, commit, files)
        done[name] = len(files)
    return done
