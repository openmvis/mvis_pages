// Math in a heading (LaTeX plan rule 5): the page shows KaTeX, the table of contents and the anchor use the plain
// name, so `## Without $t_{ga}$, …` keeps its old #without-t_ga-… link and a readable contents entry.
// Astro builds both from every text node of the heading (rehypeHeadingIds, after this plugin). So, in .mdx headings
// only, each KaTeX span becomes <Fragment set:html="…"> (an attribute, which the collector does not read) plus a
// hidden span with the plain name (text it does read). Runs after rehype-katex.
import { renderTex } from '../scripts/math.js';

const PLAIN = { 't_{ga}': 't_ga', 't_d': 'td', 't_r': 'tr', '\\sigma': 'σ', '\\tau': 'τ', '\\chi^2': 'χ²' };

/** The name a heading's contents entry shows for a formula: a known symbol, else the TeX without markup. */
export function plainName(tex) {
  const t = tex.trim();
  return PLAIN[t] ?? t.replace(/\\(mathbf|mathrm|boldsymbol|text)\b/g, '').replace(/\\/g, '').replace(/[{}]/g, '');
}

const isKatex = (n) => n.type === 'element' && n.tagName === 'span' && (n.properties?.className ?? []).includes('katex');

function texOf(node) {
  if (node.type === 'element' && node.tagName === 'annotation') return node.children.map((c) => c.value ?? '').join('');
  for (const c of node.children ?? []) {
    const t = texOf(c);
    if (t != null) return t;
  }
  return null;
}

function swap(node) {
  node.children = (node.children ?? []).flatMap((c) => {
    if (!isKatex(c)) {
      swap(c);
      return [c];
    }
    const tex = texOf(c);
    if (tex == null) return [c];
    return [
      { type: 'mdxJsxTextElement', name: 'Fragment', attributes: [{ type: 'mdxJsxAttribute', name: 'set:html', value: renderTex(tex) }], children: [] },
      { type: 'element', tagName: 'span', properties: { hidden: true, className: ['math-plain'] }, children: [{ type: 'text', value: plainName(tex) }] },
    ];
  });
}

export default function rehypeMathHeadings() {
  return (tree, file) => {
    if (!file.history[0]?.endsWith('.mdx')) return;
    const walk = (n) => {
      if (n.type === 'element' && /^h[1-6]$/.test(n.tagName)) swap(n);
      else (n.children ?? []).forEach(walk);
    };
    walk(tree);
  };
}
