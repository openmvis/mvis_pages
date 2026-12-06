"""The Hub layout check (datasets cleanup stage 7): what the two download lists and the community root card must keep
true, so the repositories do not drift back into the state the cleanup fixed.

- every top folder has a README.md (the card readers land on), unless python/data/layout_allow.yaml lets it pass;
- no file is stored at two paths (same SHA-256), which is how the old-path copies of the full recordings looked;
- every community device folder is named in the community root card.

The duplicate test sees only what the lists show: downloads.py still hides an old path whose full/ twin exists.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import yaml

ALLOW = Path(__file__).resolve().parents[1] / "data" / "layout_allow.yaml"


def problems(lists: dict[str, list[dict]], community_card: str, allow: dict | None = None) -> list[str]:
    allow = allow if allow is not None else yaml.safe_load(ALLOW.read_text())
    bad = []
    for name, files in lists.items():
        folders = sorted({f["folder"] for f in files if f["folder"]})
        have = {f["path"] for f in files}
        ok = (allow.get("no_readme") or {}).get(name) or {}
        bad += [f"{name}: {d}/ has no README.md" for d in folders if f"{d}/README.md" not in have and d not in ok]
        by_sha = defaultdict(list)
        for f in files:
            if f["sha256"]:
                by_sha[f["sha256"]].append(f["path"])
        bad += [f"{name}: the same file at {' and '.join(sorted(p))}" for p in by_sha.values() if len(p) > 1]
        if name == "community":
            ok = allow.get("not_in_root_card") or {}
            named = lambda d: re.search(rf"(?<![\w-]){re.escape(d)}(?![\w-])", community_card)   # gi-ego1 is not gi-ego1gs
            bad += [f"community: {d}/ is not named in the root card" for d in folders if not named(d) and d not in ok]
    return bad
