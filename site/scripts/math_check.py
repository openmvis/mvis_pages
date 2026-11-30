"""Non-LaTeX math check on the built site: no page may have Greek letters, norms, roots, sub/superscript characters,
comparisons or quantity names in code outside KaTeX, TeX that reached the page unrendered, or KaTeX in a heading
anchor or the contents list.

  python site/scripts/math_check.py [docs_dir]     exit 1 on any problem

Run after npm run build. Rules: docs/plans latex-math in mira; the Notation page lists the symbols.
"""
import argparse

import _lib
from mvis_site import math_lint

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("docs", nargs="?", default=str(_lib.REPO / "docs"), help="built site (default: this checkout's docs/)")
a = ap.parse_args()
now = math_lint.site_counts(a.docs)
problems = [f"{r}: {n} non-LaTeX math" for r, n in sorted(now.items())] + math_lint.site_heading_problems(a.docs)
print(f"{len(problems)} problems", *problems, sep="\n")
raise SystemExit(1 if problems else 0)
