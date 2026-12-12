"""The Hub layout check (python/mvis_site/layout.py)."""
import json

from mvis_site import SITE, layout

F = lambda path, sha="": {"folder": path.split("/")[0] if "/" in path else "", "path": path, "sha256": sha}


def test_each_rule_finds_its_case():
    lists = {"datasets": [F("a/README.md"), F("a/x.bag", "s1"), F("a/full/x.bag", "s1"), F("b/y.bag", "s2")],
             "community": [F("dev1/README.md"), F("dev2/README.md")]}
    bad = layout.problems(lists, "the card names dev1/ only", allow={})
    assert bad == ["datasets: b/ has no README.md", "datasets: the same file at a/full/x.bag and a/x.bag",
                   "community: dev2/ is not named in the root card"]


def test_a_device_named_only_inside_a_longer_name_is_missing():
    lists = {"community": [F("gi-ego1/README.md"), F("gi-ego1gs/README.md")]}
    assert layout.problems(lists, "| `gi-ego1gs/` | ... |", allow={}) == ["community: gi-ego1/ is not named in the root card"]


def test_the_allow_list_lets_its_entries_pass():
    lists = {"datasets": [F("b/y.bag", "s2")], "community": [F("dev2/README.md")]}
    allow = {"no_readme": {"datasets": {"b": "why"}}, "not_in_root_card": {"dev2": "why"}}
    assert layout.problems(lists, "", allow=allow) == []


def test_the_published_lists_pass_with_the_allow_list_and_a_card_naming_every_device():
    lists = {n: json.loads((SITE / f"public/downloads/{n}.json").read_text())["files"] for n in ("datasets", "community")}
    card = " ".join(f["folder"] for f in lists["community"])
    assert layout.problems(lists, card) == []
