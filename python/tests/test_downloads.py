import csv
import io
import json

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
                   "url_fixed": "https://huggingface.co/datasets/o/r/resolve/c0ffee/rig/take%201.bag"}
    assert r[0]["folder"] == "" and r[0]["sha256"] == ""                          # a root file kept in git: same fields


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
