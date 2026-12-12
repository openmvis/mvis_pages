// Build-time math for HTML that does not pass through the .mdx pipeline (remark-math + rehype-katex): strings from
// the Python export (src/data/*.json) and Astro components (M.astro). `$…$` is inline, `$$…$$` display, `\$` a
// plain dollar. Code and pre blocks are left alone. An unpaired `$` throws, so a stray one fails the build instead of
// swallowing the rest of the page. Same KaTeX as the .mdx path, so the same CSS (katex.min.css) styles it.
import katex from 'katex';

const tex = (s, displayMode) => katex.renderToString(s, { displayMode, throwOnError: true, output: 'htmlAndMathml' });

function renderText(text) {
  let out = '';
  let i = 0;
  while (i < text.length) {
    const c = text[i];
    if (c === '\\' && text[i + 1] === '$') { out += '$'; i += 2; continue; }
    if (c !== '$') { out += c; i += 1; continue; }
    const display = text[i + 1] === '$';
    const open = display ? '$$' : '$';
    let j = i + open.length;
    while (j < text.length && !(text.startsWith(open, j) && text[j - 1] !== '\\')) j += 1;
    if (j >= text.length) throw new Error(`unpaired ${open} in: ${text.slice(Math.max(0, i - 40), i + 40)}`);
    out += tex(text.slice(i + open.length, j), display);
    i = j + open.length;
  }
  return out;
}

const CODE = /(<(code|pre)\b[\s\S]*?<\/\2>)/gi;

/** HTML with every `$…$` / `$$…$$` outside <code> and <pre> replaced by KaTeX's output. */
export function renderMath(html) {
  if (html == null || !String(html).includes('$')) return html;
  return String(html).split(CODE).map((part, k) => (k % 3 === 0 ? renderText(part) : k % 3 === 1 ? part : '')).join('');
}

/** One formula, for M.astro. */
export function renderTex(s, display = false) {
  return tex(s, display);
}

/** Plain text (not HTML) with $…$: escaped first, so a "<" or "&" in it stays text, then the math rendered. */
export function renderPlain(text) {
  return text == null ? text : renderMath(String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'));
}
