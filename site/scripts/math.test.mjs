// node --test site/scripts/math.test.mjs   (needs katex from site/node_modules)
// renderMath turns $…$ in generated HTML into KaTeX, leaves code and \$ alone, and refuses an unpaired $.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderMath, renderPlain, renderTex } from '../src/scripts/math.js';

test('inline and display math become KaTeX', () => {
  const out = renderMath('<p>Fit $t_{ga}$ here</p>');
  assert.match(out, /^<p>Fit <span class="katex">/);
  assert.match(out, /<math[^>]*><semantics>/);   // MathML for screen readers
  assert.ok(out.endsWith(' here</p>'));
  assert.match(renderMath('$$\\chi^2$$'), /katex-display/);
  assert.equal(renderTex('t_{ga}'), renderMath('$t_{ga}$'));
});

test('text without $ comes back unchanged, \\$ is a plain dollar, code is untouched', () => {
  assert.equal(renderMath('<p>σ 1.2 m/s²</p>'), '<p>σ 1.2 m/s²</p>');
  assert.equal(renderMath(undefined), undefined);
  assert.equal(renderMath('costs \\$5'), 'costs $5');
  assert.equal(renderMath('<code>echo $HOME</code> and <pre>a $b</pre>'), '<code>echo $HOME</code> and <pre>a $b</pre>');
  assert.match(renderMath('<code>$x</code> then $y$'), /^<code>\$x<\/code> then <span class="katex">/);
});

test('an unpaired $ or bad LaTeX fails the build', () => {
  assert.throws(() => renderMath('<p>$t_{ga} with no end</p>'), /unpaired \$/);
  assert.throws(() => renderMath('$\\frac{1$'));
});

test('a heading formula keeps a plain name for the contents and the anchor', async () => {
  const { plainName } = await import('../src/plugins/rehype-math-headings.mjs');
  assert.equal(plainName('t_{ga}'), 't_ga');   // the old #…-t_ga-… anchors keep working
  assert.equal(plainName('t_d'), 'td');
  assert.equal(plainName('\\mathbf{b}_g'), 'b_g');
});

test('renderPlain escapes plain text before rendering its math', () => {
  assert.equal(renderPlain('fx < 0 & fy > 0'), 'fx &lt; 0 &amp; fy &gt; 0');
  assert.match(renderPlain('its $t_d$ < 2 ms'), /^its <span class="katex">.*<\/span> &lt; 2 ms$/s);
  assert.equal(renderPlain(undefined), undefined);
});
