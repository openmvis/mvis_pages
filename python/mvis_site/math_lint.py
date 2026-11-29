"""Math that is not LaTeX on a built page (docs/plans latex-math rules 1-6): Greek letters, norms, roots,
sub/superscript characters and comparisons outside KaTeX, and quantity names written as code outside the Reference
pages. A per-page ratchet (python/data/math_ratchet.json) holds today's counts; a page may only go down."""
from __future__ import annotations

import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

# Not checked (rule 6, no renderer, or not prose): KaTeX output, page chrome, code blocks, plots, the page title (h1),
# screen-reader-only text, and the homepage hero, whose readout is rewritten by a script in the browser.
SKIP_TAGS = {"head", "title", "script", "style", "svg", "nav", "header", "footer", "canvas", "pre", "h1", "template"}
SKIP_PREFIX = ("katex", "sidebar", "sl-hidden", "expressive-code", "sr-only")
SKIP_CLASS = {"mh"}

# Quantity names from the Notation page that mean a symbol when written as code ("Names in files, config and code").
SYMBOL_CODE = {"t_ga", "t_d", "t_r", "b_g", "b_a", "T_CtoI", "T_cam_imu", "p_CinI", "w_m", "a_m", "R_wtoI", "U_w",
               "Dw_diag", "Da_diag", "T_BinW", "T_IstoI", "T_ItoW", "t_imu"}
REFERENCE = ("/reference/",)  # keys are explained there, so code names may stay

TEXT = [
    ("greek", re.compile(r"[α-ωΑ-Ω]")),
    ("norm", re.compile(r"‖")),
    ("root", re.compile(r"√")),
    ("power", re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻ᵀ₀-₉]")),
    ("compare", re.compile(r"[≤≥≠]")),
    ("symbol as text", re.compile(r"(?<![\w/.\-])(?:" + "|".join(sorted(SYMBOL_CODE)) + r")(?![\w/.])")),
]


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []
        self.skip = 0
        self.chunks: list[tuple[str, bool]] = []  # (text, inside <code>)

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "img", "hr", "input", "meta", "link", "wbr", "source", "col", "area", "base", "embed", "track"):
            return
        cls = (dict(attrs).get("class") or "").split()
        sk = tag in SKIP_TAGS or any(c.startswith(SKIP_PREFIX) or c in SKIP_CLASS for c in cls)
        self.stack.append((tag, sk))
        self.skip += sk

    def handle_endtag(self, tag):
        if not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            t, sk = self.stack.pop()
            self.skip -= sk
            if t == tag:
                break

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.chunks.append((data, any(t == "code" for t, _ in self.stack)))


def page_problems(html: str, route: str) -> Counter:
    """Counts by kind of non-LaTeX math on one built page."""
    p = _Text()
    p.feed(html)
    out: Counter = Counter()
    for text, code in p.chunks:
        if code:
            if text.strip() in SYMBOL_CODE and not route.startswith(REFERENCE):
                out["symbol as code"] += 1
            continue
        for kind, pat in TEXT:
            out[kind] += len(pat.findall(text))
    return +out


def route_of(docs: Path, index: Path) -> str:
    rel = index.parent.relative_to(docs).as_posix()
    return "/" if rel == "." else f"/{rel}/"


def site_counts(docs: str | Path) -> dict[str, int]:
    """Problems per page of a built site (docs/), pages with none left out. Redirect stubs and 404 are skipped."""
    docs = Path(docs)
    out = {}
    for f in sorted(docs.rglob("index.html")):
        html = f.read_text(encoding="utf-8", errors="ignore")
        if 'http-equiv="refresh"' in html[:2000]:
            continue
        r = route_of(docs, f)
        n = sum(page_problems(html, r).values())
        if n:
            out[r] = n
    return out


def ratchet_problems(now: dict[str, int], allowed: dict[str, int]) -> list[str]:
    """Pages above their allowed count (a page missing from the ratchet is allowed 0)."""
    return [f"{r}: {n} non-LaTeX math, allowed {allowed.get(r, 0)}" for r, n in sorted(now.items()) if n > allowed.get(r, 0)]


def lowered(now: dict[str, int], allowed: dict[str, int]) -> dict[str, int]:
    """The ratchet after a step: each page at min(allowed, now). Never raises a count."""
    return {r: min(n, allowed[r]) for r, n in sorted(now.items()) if r in allowed and min(n, allowed[r])}


def load(path: Path) -> dict[str, int]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
