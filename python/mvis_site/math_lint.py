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
# screen-reader-only text, the previous/next links (page titles), and the homepage hero, whose readout is rewritten by a script in the browser.
SKIP_TAGS = {"head", "title", "script", "style", "svg", "nav", "header", "footer", "canvas", "pre", "h1", "template"}
SKIP_PREFIX = ("katex", "sidebar", "sl-hidden", "expressive-code", "sr-only", "pagination-links", "math-plain")
SKIP_CLASS = {"mh"}

# Timing symbols written as code mean the quantity outside the Reference pages, and outside the first column of a
# table headed Key, Field or Name, where they are keys (rule 2). Written as plain prose text, result-field names are wrong too.
SYMBOL_CODE = {"t_ga", "td", "t_d", "t_r"}  # not `tr`: also a corner name (top-right)
SYMBOL_TEXT = SYMBOL_CODE | {"b_g", "b_a", "T_CtoI", "T_cam_imu", "p_CinI"}
REFERENCE = ("/reference/",)  # keys are explained there, so code names may stay

TEXT = [
    ("greek", re.compile(r"[α-ωΑ-Ω]")),
    ("norm", re.compile(r"‖")),
    ("root", re.compile(r"√")),
    ("power", re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻ᵀ₀-₉]")),
    ("compare", re.compile(r"[≤≥≠]")),
    ("symbol as text", re.compile(r"(?<![\w/.\-])(?:" + "|".join(sorted(SYMBOL_TEXT)) + r")(?![\w/.])")),
]


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []
        self.skip = 0
        self.chunks: list[tuple[str, bool]] = []  # (text, inside <code>)
        self.tables: list[list] = []  # per open table: [key table?, header seen?, cell index in row]

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "img", "hr", "input", "meta", "link", "wbr", "source", "col", "area", "base", "embed", "track"):
            return
        if tag == "table":
            self.tables.append([False, False, -1])
        elif self.tables and tag == "tr":
            self.tables[-1][2] = -1
        elif self.tables and tag in ("td", "th"):
            self.tables[-1][2] += 1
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
            if t == "table" and self.tables:
                self.tables.pop()
            if t == tag:
                break

    def handle_data(self, data):
        if self.tables and not self.tables[-1][1] and any(t == "th" for t, _ in self.stack) and data.strip():
            self.tables[-1][:2] = [data.strip() in ("Key", "Field", "Name"), True]  # first header cell names the table
        if not self.skip and data.strip():
            code = any(t == "code" for t, _ in self.stack)
            if code and self.tables and self.tables[-1][0] and self.tables[-1][2] == 0:
                return  # a key in the first column of a Key/Field/Name table (rule 2)
            self.chunks.append((data, code))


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


_TOC = re.compile(r"<(?:mobile-)?starlight-toc\b.*?</(?:mobile-)?starlight-toc>", re.S)


def heading_problems(html: str) -> list[str]:
    """KaTeX leaking into heading anchors or the contents list (site/src/plugins/rehype-math-headings.mjs keeps
    them plain): an id with TeX markup, or KaTeX text (zero-width spaces) in a contents entry."""
    out = [f"anchor {i!r}" for i in re.findall(r'\bid="([^"]*(?:_\{|\\)[^"]*)"', html)]
    out += ["KaTeX in the contents list" for t in _TOC.findall(html) if "\u200b" in t or "katex" in t]
    return out


_NOT_TEXT = re.compile(r"<(script|style|code|pre|annotation)\b.*?</\1>", re.S)
_RAW_TEX = re.compile(r"\$[^$<>]{0,60}?(?:\\[a-zA-Z]+|_)[^$<>]{0,60}?\$|\\(?:mathrm|mathbf|chi|sigma|lVert|text)\b")


def raw_tex_problems(html: str) -> list[str]:
    """TeX that reached the page unrendered: a $…$ with markup, or a TeX command, outside code and KaTeX's own
    annotation. Data text with $…$ must go through renderMath or <M>; a plain {…} in a component prints it as is."""
    return [f"raw TeX {m.group(0)[:40]!r}" for m in _RAW_TEX.finditer(_NOT_TEXT.sub("", html))]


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


def site_heading_problems(docs: str | Path) -> list[str]:
    docs = Path(docs)
    return [f"{route_of(docs, f)}: {p}" for f in sorted(docs.rglob("index.html"))
            for p in (lambda h: heading_problems(h) + raw_tex_problems(h))(f.read_text(encoding="utf-8", errors="ignore"))]


def ratchet_problems(now: dict[str, int], allowed: dict[str, int]) -> list[str]:
    """Pages above their allowed count (a page missing from the ratchet is allowed 0)."""
    return [f"{r}: {n} non-LaTeX math, allowed {allowed.get(r, 0)}" for r, n in sorted(now.items()) if n > allowed.get(r, 0)]


def lowered(now: dict[str, int], allowed: dict[str, int]) -> dict[str, int]:
    """The ratchet after a step: each page at min(allowed, now). Never raises a count."""
    return {r: min(n, allowed[r]) for r, n in sorted(now.items()) if r in allowed and min(n, allowed[r])}


def load(path: Path) -> dict[str, int]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
