"""The lite / full split of the VI-Rig sets is decided in one place, the generated file list (`kind` in
site/public/downloads/datasets.json). These tests read the committed list and the page sources (no network) and fail
when a page disagrees with the list: a typed size, a Hub path, an `hf --include` pattern or an old path."""
import fnmatch
import json
import re
from pathlib import Path

import pytest
import yaml

from mvis_site import SITE

DATA = Path(__file__).resolve().parents[1] / "data"
DOCS = SITE / "src/content/docs"
FILES = json.loads((SITE / "public/downloads/datasets.json").read_text(encoding="utf-8"))["files"]
PATHS = {f["path"] for f in FILES}
HUB = "https://huggingface.co/datasets/calibench-vi/datasets/"
# set folder -> (toolbox key, name of recording 01 in a file name)
SETS = {"virig-4imus-3cams": ("mvis_4imus_3cams", "virig_4imus_3cams_april_01"),
        "virig-4imus-4cams": ("mvis_4imus_4cams", "4imus_4cams_01"),
        "virig-5imus-4cams": ("vi_sensor_rigs_5imus", "5imus_4cams_01")}


def gb(n: int) -> str:
    """The size format of the download tables (site/src/components/downloads.ts) for a file of a gigabyte or more."""
    return f"{n / 1e9:.1f} GB"


def rows(folder: str, kind: str) -> list[dict]:
    return [f for f in FILES if f["folder"] == folder and f["kind"] == kind and not f["path"].endswith("_raw.bag")]


def size(path: str) -> int:
    return next(f["bytes"] for f in FILES if f["path"] == path)


@pytest.mark.parametrize("folder", SETS)
def test_every_lite_recording_has_its_full_recording(folder):
    lite, full = rows(folder, "lite"), rows(folder, "full")
    assert lite and len(lite) == len(full)
    assert {f["path"].replace("_lite.bag", ".bag").replace(f"{folder}/", f"{folder}/full/") for f in lite} == {f["path"] for f in full}


@pytest.mark.parametrize("folder", SETS)
def test_typed_sizes_on_the_dataset_page_and_the_index_follow_the_list(folder):
    key, rec = SETS[folder]
    lite, full = sum(f["bytes"] for f in rows(folder, "lite")), sum(f["bytes"] for f in rows(folder, "full"))
    one_lite, one_full = size(f"{folder}/{rec}_lite.bag"), size(f"{folder}/full/{rec}.bag")
    lines = (DOCS / f"datasets/{folder}.mdx").read_text(encoding="utf-8").splitlines()
    line = lambda start: next(x for x in lines if x.startswith(start))
    assert line(f"mvis datasets download --select {key}/").endswith(f", {gb(one_lite)}")
    assert line(f"mvis datasets download --dataset {key} ").endswith(f", {gb(lite)}")
    assert line(f"mvis datasets download --select {key}_full/").endswith(f", {gb(one_full)}")
    assert line(f"mvis datasets download --dataset {key}_full ").endswith(f", {gb(full)}")
    index = (DOCS / "datasets/index.mdx").read_text(encoding="utf-8")
    cell = next(x for x in index.splitlines() if x.startswith("|") and f"(/datasets/{folder}/)" in x)
    assert f"| {gb(lite)} lite ({gb(full)} full) |" in cell


def test_typed_looper_sizes_follow_the_list():
    bags = [f["bytes"] for f in FILES if re.fullmatch(r"looper-insight9/looper_\d+\.bag", f["path"])]
    lines = (DOCS / "datasets/looper-insight9.mdx").read_text(encoding="utf-8").splitlines()
    line = lambda start: next(x for x in lines if x.startswith(start))
    assert len(bags) == 10
    assert line("mvis datasets download --select looper_insight9/bag_1 ").endswith(f", {gb(size('looper-insight9/looper_1.bag'))}")
    assert line("mvis datasets download --dataset looper_insight9 ").endswith(f", {gb(sum(bags))}")


def test_every_hub_path_typed_on_a_page_or_in_a_try_it_box_exists():
    typed = []
    for p in sorted(DOCS.rglob("*.mdx")):
        for how, path in re.findall(re.escape(HUB) + r"(resolve|blob|tree)/main/([^\s)\"'`>]+)", p.read_text(encoding="utf-8")):
            typed.append((p.name, how, path.rstrip("/.,;")))
    for slug, s in yaml.safe_load((DATA / "public_sensors.yaml").read_text(encoding="utf-8"))["sensors"].items():
        fetch = (s.get("try_it") or {}).get("fetch") or {}
        if fetch.get("repo") == "calibench-vi/datasets":
            typed += [(slug, "resolve", x) for x in fetch.get("files", [])]
    assert len(typed) > 20                                                        # the pattern still finds the links
    bad = [(where, path) for where, how, path in typed if "<" not in path and not (
        any(q.startswith(path + "/") for q in PATHS) if how == "tree" else path in PATHS)]
    assert not bad


def test_hf_include_patterns_fetch_something_and_never_lite_and_full_together():
    seen = 0
    for folder in SETS:
        text = (DOCS / f"datasets/{folder}.mdx").read_text(encoding="utf-8")
        for pattern in re.findall(r'"(virig-[^"\s/]*/[^"\s]*)"', text):
            if not re.search(r"[*?]|\.\w+$", pattern):                              # a folder= attribute of a table, not a pattern
                continue
            hit = {f["kind"] for f in FILES if fnmatch.fnmatchcase(f["path"], pattern)}
            assert hit, f"{pattern} matches no file"
            assert not {"lite", "full"} <= hit, f"{pattern} fetches lite and full recordings together"
            seen += 1
    assert seen >= 9


def test_no_page_and_no_list_names_a_recording_at_its_old_path():
    """The originals moved to <set>/full/; the copies at the old paths are removed about a week after the switch."""
    old = re.compile(r"virig-(?:4imus-3cams|4imus-4cams|5imus-4cams)/(?!full/)[^/\s\"'`)*?\]]+\.bag(?![.\w])")
    is_old = lambda text: [m for m in old.findall(text) if "_lite" not in m]
    assert is_old("x virig-4imus-3cams/virig_4imus_3cams_april_01.bag y") and not is_old(
        "virig-4imus-3cams/full/a.bag virig-4imus-3cams/a_lite.bag virig-4imus-3cams/a_lite.bag.shrink.json virig-4imus-3cams/tga-sweep/b.bag")
    texts = {p: p.read_text(encoding="utf-8") for p in [*DOCS.rglob("*.mdx"), *DATA.glob("public_*.yaml"), SITE / "public/llms.txt"]}
    assert not {p.name: is_old(t) for p, t in texts.items() if is_old(t)}
    assert not is_old("\n".join(PATHS))


def test_every_include_takes_one_pattern():
    """hf reads a second pattern after one --include as a file name and then ignores every --include: no recording comes."""
    two = re.compile(r'--(?:include|exclude)[ =]"[^"]*"\s+"')
    assert two.search('--include "a/*.bag" "a/b.yaml"') and not two.search('--include "a/*.bag" \\\n  --include "a/b.yaml"')
    assert [p.name for p in DOCS.rglob("*.mdx") if two.search(p.read_text(encoding="utf-8"))] == []
