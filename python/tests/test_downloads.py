import csv
import io
import json

import urllib.error

import pytest

from mvis_site import downloads as D


class Reply(io.BytesIO):
    def __init__(self, body, link=None):
        super().__init__(json.dumps(body).encode())
        self.headers = {"Link": link} if link else {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


TREE = [{"type": "directory", "path": "rig"}, {"type": "file", "path": ".gitattributes", "size": 9},
        {"type": "file", "path": "rig/take 1.bag", "size": 5, "lfs": {"oid": "ab12"}},
        {"type": "file", "path": "README.md", "size": 3}]


def hub(gated=False):
    """A two-page Hub: the repo info, then the tree split over a Link header."""
    seen = []

    def opener(req, timeout):
        url = req.full_url
        seen.append((url, req.get_header("Authorization")))
        if "/tree/" not in url:
            return Reply({"sha": "c0ffee", "gated": gated})
        return Reply(TREE[2:]) if "cursor=2" in url else Reply(TREE[:2], '<https://huggingface.co/api/datasets/o/r/tree/c0ffee?cursor=2>; rel="next"')
    return opener, seen


def test_rows_give_plain_and_fixed_links_and_skip_what_is_not_a_download():
    r = D.rows("o/r", "c0ffee", TREE)
    assert [x["path"] for x in r] == ["README.md", "rig/take 1.bag"]             # sorted; no folder row, no .gitattributes
    bag = r[1]
    assert bag == {"folder": "rig", "path": "rig/take 1.bag", "bytes": 5, "sha256": "ab12",
                   "url": "https://huggingface.co/datasets/o/r/resolve/main/rig/take%201.bag",
                   "url_fixed": "https://huggingface.co/datasets/o/r/resolve/c0ffee/rig/take%201.bag", "kind": ""}
    assert r[0]["folder"] == "" and r[0]["sha256"] == ""                          # a root file kept in git: same fields


def test_a_recording_copied_to_full_is_listed_there_only():
    f = lambda path, oid=None: {"type": "file", "path": path, "size": 5, **({"lfs": {"oid": oid}} if oid else {})}
    tree = [f("rig/a.bag", "aa"), f("rig/full/a.bag", "aa"),                       # copied: the old path is left out
            f("rig/sweep/b.bag", "bb"), f("rig/full/sweep/b.bag", "bb"),          # the same one folder down
            f("rig/c.bag", "cc"), f("rig/full/c.bag", "c2"),                       # same name, other bytes: both stay
            f("rig/README.md"), f("rig/full/README.md"),                           # small git files have no checksum: both stay
            f("a_lite.bag", "aa")]                                                 # a root file has no dataset folder
    assert [x["path"] for x in D.rows("o/r", "c0ffee", tree)] == [
        "a_lite.bag", "rig/README.md", "rig/c.bag", "rig/full/README.md", "rig/full/a.bag", "rig/full/c.bag", "rig/full/sweep/b.bag"]


def test_kind_marks_only_the_recordings_directly_in_the_dataset_folder_and_in_full():
    assert D.kind("x/a_lite.bag") == "lite"
    assert D.kind("x/full/a.bag") == D.kind("x/full/a_raw.bag") == "full"
    for other in ("x/tga-sweep/b_lite.bag", "x/full/tga-sweep/b.bag", "x/samples/a_sample_lite.bag",
                  "x/a_lite.bag.shrink.json", "x/a.bag", "x/april.yaml", "x/full/README.md", "README.md", "a_lite.bag"):
        assert D.kind(other) == "", other
    assert D.as_csv([]).strip().endswith(",kind")                                  # last column: readers by position keep working


def test_hub_state_follows_pages_at_one_commit_and_sends_no_token():
    opener, seen = hub()
    commit, tree = D.hub_state("o/r", opener)
    assert commit == "c0ffee" and tree == TREE
    assert "/tree/c0ffee?" in seen[1][0] and len(seen) == 3 and all(auth is None for _, auth in seen)


def test_a_gated_repository_stops_the_export():
    with pytest.raises(SystemExit, match="gated or private"):
        D.hub_state("o/r", hub(gated=True)[0])


def test_main_writes_json_and_csv_twins(tmp_path):
    assert D.main(tmp_path, hub()[0]) == {"datasets": 2, "community": 2}
    out = tmp_path / "site" / "public" / "downloads"
    doc = json.loads((out / "datasets.json").read_text())
    assert doc["repository"] == "calibench-vi/datasets" and doc["commit"] == "c0ffee" and len(doc["files"]) == 2
    table = list(csv.DictReader(io.StringIO((out / "community.csv").read_text())))
    assert [t["path"] for t in table] == ["README.md", "rig/take 1.bag"] and table[1]["bytes"] == "5"
    assert tuple(table[0]) == D.COLUMNS


def checker(tmp_path, gated=False, sizes=None):
    """A site with one list of three files in two folders, and a Hub whose HEAD answers come from `sizes`."""
    files = D.rows("o/r", "c0ffee", TREE) + [{"folder": "rig", "path": "rig/README.md", "bytes": 1, "url": "u/rig/README.md"}]
    for name, repo in D.REPOS.items():
        D.write(tmp_path, name, repo, "c0ffee", files)
    asked = []

    def opener(req, timeout):
        if req.get_method() != "HEAD":
            return Reply({"sha": "c0ffee", "gated": gated})
        asked.append((req.full_url, req.get_header("Authorization")))
        if "take" in req.full_url and sizes == 404:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        r = Reply({})
        r.headers = {"Content-Length": str((sizes or {}).get("bag", 5) if "take" in req.full_url else 3)}
        return r
    return opener, asked


def test_check_tries_the_largest_file_of_each_folder_with_no_token(tmp_path):
    opener, asked = checker(tmp_path)
    assert D.check(tmp_path, opener) == []
    assert len(asked) == 4 and all(a is None for _, a in asked)                   # 2 lists x (root README, the bag)
    assert not any("rig/README" in u for u, _ in asked)


def test_check_also_tries_the_largest_lite_recording_of_a_folder(tmp_path):
    row = lambda path, n, kind: {"folder": "rig", "path": path, "bytes": n, "url": "http://u/" + path, "kind": kind}
    files = [row("rig/full/a.bag", 9, "full"), row("rig/a_lite.bag", 2, "lite"), row("rig/b_lite.bag", 3, "lite"),
             {"folder": "old", "path": "old/a.bag", "bytes": 4, "url": "http://u/old/a.bag", "kind": ""}]
    for name, repo in D.REPOS.items():
        D.write(tmp_path, name, repo, "c0ffee", files)
    asked = []

    def opener(req, timeout):
        if req.get_method() != "HEAD":
            return Reply({"sha": "c0ffee"})
        asked.append(req.full_url)
        r = Reply({})
        r.headers = {"Content-Length": str({"http://u/rig/full/a.bag": 9, "http://u/rig/b_lite.bag": 3, "http://u/old/a.bag": 4}[req.full_url])}
        return r
    assert D.check(tmp_path, opener) == []
    assert sorted(set(asked)) == ["http://u/old/a.bag", "http://u/rig/b_lite.bag", "http://u/rig/full/a.bag"]   # the full one and the largest lite one


def test_check_reports_a_gate_a_missing_file_and_a_changed_size(tmp_path):
    assert all("gated or private" in b for b in D.check(tmp_path, checker(tmp_path, gated=True)[0]))
    gone = D.check(tmp_path, checker(tmp_path, sizes=404)[0])
    assert len(gone) == 2 and "404" in gone[0] and "take%201.bag" in gone[0]
    assert "7 bytes, the list says 5" in D.check(tmp_path, checker(tmp_path, sizes={"bag": 7})[0])[0]
