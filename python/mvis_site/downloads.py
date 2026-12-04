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
COLUMNS = ("folder", "path", "bytes", "sha256", "url", "url_fixed", "kind")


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
    return {p for p, oid in sha.items()
            if oid and "/" in p and sha.get("{}/full/{}".format(*p.split("/", 1))) == oid}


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


def rows(repo: str, commit: str, tree: list[dict]) -> list[dict]:
    """One row per file, sorted by path. sha256 is the Hub's LFS checksum; a small text file kept in git has none ("",
    so every row has the same fields and MATLAB reads the list as one struct array)."""
    out, moved = [], _moved_to_full(tree)
    for x in tree:
        path = x["path"]
        if x["type"] != "file" or path in SKIP or path in moved:
            continue
        q = urllib.parse.quote(path)
        out.append({"folder": path.split("/")[0] if "/" in path else "", "path": path, "bytes": x["size"],
                    "sha256": x.get("lfs", {}).get("oid", ""),
                    "url": f"{HUB}/datasets/{repo}/resolve/main/{q}", "url_fixed": f"{HUB}/datasets/{repo}/resolve/{commit}/{q}",
                    "kind": kind(path)})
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
    README), so a moved or removed folder shows up without a request per file. A folder with lite recordings also
    gets its largest lite one tried: the largest file there is a full recording, and lite is the default download."""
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
            for key in [f["folder"]] + ([f["folder"] + " lite"] if f.get("kind") == "lite" else []):
                if f["bytes"] > largest.get(key, {"bytes": -1})["bytes"]:
                    largest[key] = f
        for f in largest.values():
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
        files = rows(repo, commit, tree)
        write(site, name, repo, commit, files)
        done[name] = len(files)
    return done
