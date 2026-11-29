"""Non-LaTeX math check on the built site: no page may have more Greek letters, norms, roots, sub/superscript
characters, comparisons or quantity names in code outside KaTeX than python/data/math_ratchet.json allows.

  python site/scripts/math_check.py [docs_dir]            check (exit 1 if a page went up)
  python site/scripts/math_check.py [docs_dir] --lower    after a step: write the lower counts (never raises one)

Run after npm run build. Rules: docs/plans latex-math in mira; the Notation page lists the symbols.
"""
import argparse
import json

import _lib
from mvis_site import DATA, math_lint

RATCHET = DATA / "math_ratchet.json"
ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("docs", nargs="?", default=str(_lib.REPO / "docs"), help="built site (default: this checkout's docs/)")
ap.add_argument("--lower", action="store_true", help="write the ratchet at the new, lower counts")
a = ap.parse_args()
now, allowed = math_lint.site_counts(a.docs), math_lint.load(RATCHET)
problems = math_lint.ratchet_problems(now, allowed) + math_lint.site_heading_problems(a.docs)
if a.lower and not problems:
    new = math_lint.lowered(now, allowed)
    RATCHET.write_text(json.dumps(new, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ratchet: {sum(allowed.values())} -> {sum(new.values())} on {len(new)} pages")
print(f"{sum(now.values())} non-LaTeX math on {len(now)} pages (allowed {sum(allowed.values())}); {len(problems)} problems",
      *problems, sep="\n")
raise SystemExit(1 if problems else 0)
