// node --test site/scripts/wide-pages.test.mjs   (no packages needed)
// `wide: true` works only when Head.astro's flag reaches the browser as CSS and custom.css reads it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');

test('wide: true sets --wide as plain CSS, and custom.css reads it', () => {
  // is:inline prints its content as written, so {'...'} there reaches the page as text and the rule is lost
  assert.match(read('../src/components/Head.astro'), /\{wide && <style is:inline>:root\{--wide:1\}<\/style>\}/);
  assert.match(read('../src/styles/custom.css'), /var\(--wide, 0\)/);
});
