"""The non-LaTeX math lint (mvis_site.math_lint) and the $ pairing of every HTML string the export writes."""
import json
import re

from mvis_site import DATA, SITE
from mvis_site.math_lint import heading_problems, lowered, raw_tex_problems, page_problems, ratchet_problems


def kinds(html, route="/guides/x/"):
    return dict(page_problems(html, route))


def test_prose_math_outside_katex_is_a_problem():
    assert kinds("<main><p>1σ spread, ‖p‖ in m/s², χ² ≤ 3, √Hz</p></main>") == {
        "greek": 2, "norm": 2, "power": 2, "compare": 1, "root": 1}
    assert kinds("<p>fit t_ga first</p>") == {"symbol as text": 1}


def test_katex_code_keys_title_and_hero_are_fine():
    assert kinds('<p><span class="katex"><span>σ</span></span> and <code>estimate_t_ga</code> and t_ga_ms</p>') == {}
    assert kinds("<h1>The σ page</h1><nav>Δ</nav><pre>t_ga ‖</pre>") == {}
    assert kinds('<section class="mh"><dd>σ 0.3</dd></section>') == {}


def test_symbol_in_code_is_a_problem_outside_reference():
    assert kinds("<p><code>t_ga</code></p>") == {"symbol as code": 1}
    assert kinds("<p><code>t_ga</code></p>", "/reference/configuration/") == {}


def test_keys_in_a_key_table_stay_code():
    table = ("<table><thead><tr><th>Key</th><th>Meaning</th></tr></thead><tbody>"
             "<tr><td><code>t_ga</code></td><td>offset, <code>td</code> too</td></tr></tbody></table>")
    assert kinds(table) == {"symbol as code": 1}  # the key column is fine, prose in the next column is not
    assert kinds(table.replace("Key", "Value")) == {"symbol as code": 2}
    assert kinds(table.replace("Key", "Name")) == {"symbol as code": 1}
    assert kinds("<p>moves td by 1 ms; see --no-td</p>") == {"symbol as text": 1}


def test_katex_in_an_anchor_or_the_contents_list_is_a_problem():
    assert heading_problems('<h2 id="5-without-t_ga-a-round-trip"></h2><starlight-toc><a>t_ga</a></starlight-toc>') == []
    assert heading_problems('<h2 id="without-tgat_{ga}tga"></h2>') == ["anchor 'without-tgat_{ga}tga'"]
    assert heading_problems('<starlight-toc><a>t\u200bga</a></starlight-toc>') == ["KaTeX in the contents list"]


def test_unrendered_tex_is_a_problem():
    assert raw_tex_problems('<small>cam0 $t_d$</small>') == ["raw TeX '$t_d$'"]  # as ExampleGrid printed it
    assert raw_tex_problems('<small>cam0 $t_{ga}$</small><dd>$\\mathrm{m/s^2}$</dd>') == ["raw TeX '$t_{ga}$'", "raw TeX '$\\\\mathrm{m/s^2}$'"]
    assert raw_tex_problems('<annotation encoding="application/x-tex">t_{ga}\\mathrm{s}</annotation><code>$a_{b}$</code>'
                            '<p>costs $5 and $6</p>') == []


def test_ratchet_fails_on_a_rise_and_only_lowers():
    assert ratchet_problems({"/a/": 3, "/b/": 1}, {"/a/": 3}) == ["/b/: 1 non-LaTeX math, allowed 0"]
    assert ratchet_problems({"/a/": 4}, {"/a/": 3}) and not ratchet_problems({"/a/": 2}, {"/a/": 3})
    assert lowered({"/a/": 2, "/c/": 5}, {"/a/": 3, "/b/": 4}) == {"/a/": 2}


def test_ratchet_file_is_sorted_counts():
    r = json.loads((DATA / "math_ratchet.json").read_text(encoding="utf-8"))
    assert r and all(k.startswith("/") and k.endswith("/") and isinstance(v, int) and v > 0 for k, v in r.items())
    assert list(r) == sorted(r)


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def test_every_dollar_in_exported_html_is_paired():
    """renderMath (site/src/scripts/math.js) fails the build on an unpaired $; this names the file first."""
    bad = []
    for f in sorted((SITE / "src/data").rglob("*.json")):
        for s in _strings(json.loads(f.read_text(encoding="utf-8"))):
            prose = re.sub(r"<(code|pre)\b.*?</\1>", "", s, flags=re.S).replace("\\$", "")
            if prose.count("$") % 2:
                bad.append(f"{f.name}: {s[:80]}")
    assert bad == []
