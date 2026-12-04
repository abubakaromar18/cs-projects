import { test } from 'node:test';
import assert from 'node:assert/strict';
import { flatten, deepMerge, resolveAll, buildTheme, cssVarName, toCssBlock, generateCss, TokenError } from '../src/resolve.js';

test('flatten turns nested groups into dotted paths', () => {
  const flat = flatten({ color: { text: '#000', bg: { base: '#fff' } }, space: { 1: '4px' } });
  assert.deepEqual([...flat], [
    ['color.text', '#000'],
    ['color.bg.base', '#fff'],
    ['space.1', '4px'],
  ]);
});

test('deepMerge overrides leaves without dropping siblings or mutating input', () => {
  const a = { color: { text: 'a', bg: 'b' }, radius: { sm: '2px' } };
  const merged = deepMerge(a, { color: { text: 'z' } });
  assert.deepEqual(merged, { color: { text: 'z', bg: 'b' }, radius: { sm: '2px' } });
  assert.equal(a.color.text, 'a');
});

test('aliases resolve through chains, locals first, then fallback', () => {
  const primitives = flatten({ blue: { 500: '#0000ff' }, accent: '#ff0000' });
  const local = flatten({
    color: { accent: '{blue.500}', link: '{color.accent}' },
    accent: '{blue.500}', // local shadows the primitive with the same path
  });
  const out = resolveAll(local, primitives);
  assert.equal(out.get('color.link'), '#0000ff');
  assert.equal(out.get('accent'), '#0000ff');
});

test('aliases embedded in a larger value are substituted', () => {
  const out = resolveAll(flatten({ w: '3px', c: '#123456', ring: '0 0 0 {w} {c}' }));
  assert.equal(out.get('ring'), '0 0 0 3px #123456');
});

test('result keeps source order even when resolved out of order', () => {
  const out = resolveAll(flatten({ a: '{c}', b: '1', c: '{b}' }));
  assert.deepEqual([...out.keys()], ['a', 'b', 'c']);
  assert.deepEqual([...out.values()], ['1', '1', '1']);
});

test('circular aliases throw with the full chain', () => {
  const local = flatten({ a: '{b}', b: '{c}', c: '{a}' });
  assert.throws(() => resolveAll(local), (err) => {
    assert.ok(err instanceof TokenError);
    assert.equal(err.message, 'Circular alias: a -> b -> c -> a');
    return true;
  });
  assert.throws(() => resolveAll(flatten({ self: 'x {self}' })), /Circular alias: self -> self/);
});

test('unknown references name the token that referenced them', () => {
  assert.throws(() => resolveAll(flatten({ color: { text: '{gray.999}' } })),
    /Unknown token "gray.999" \(referenced by color.text\)/);
});

test('buildTheme merges base + theme and rejects unknown themes', () => {
  const tokens = {
    primitives: { black: '#000', white: '#fff' },
    base: { border: { width: '1px' }, color: { text: '{black}' } },
    themes: { light: {}, hc: { border: { width: '2px' }, color: { text: '{white}' } } },
  };
  assert.equal(buildTheme(tokens, 'light').get('border.width'), '1px');
  assert.equal(buildTheme(tokens, 'hc').get('border.width'), '2px');
  assert.equal(buildTheme(tokens, 'hc').get('color.text'), '#fff');
  assert.throws(() => buildTheme(tokens, 'sepia'), /Unknown theme "sepia"/);
});

test('CSS output: variable names, blocks and theme selectors', () => {
  assert.equal(cssVarName('color.text-muted'), '--color-text-muted');
  assert.equal(
    toCssBlock('.x', new Map([['space.1', '4px']]), { extra: { 'color-scheme': 'dark' } }),
    '.x {\n  color-scheme: dark;\n  --space-1: 4px;\n}',
  );

  const css = generateCss({
    primitives: { k: '#000', w: '#fff' },
    base: {},
    themes: {
      light: { color: { text: '{k}' } },
      dark: { color: { text: '{w}' } },
      'high-contrast': { color: { text: '{w}' } },
    },
  });
  assert.match(css, /:root,\n\[data-theme="light"\] \{\n {2}color-scheme: light;\n {2}--color-text: #000;/);
  assert.match(css, /\[data-theme="dark"\] \{\n {2}color-scheme: dark;\n {2}--color-text: #fff;/);
  assert.match(css, /@media \(prefers-color-scheme: dark\) \{\n {2}:root:not\(\[data-theme\]\)/);
  // The contrast media query must come after the dark one so it wins the cascade.
  assert.ok(css.indexOf('prefers-contrast: more') > css.indexOf('prefers-color-scheme: dark'));
  assert.doesNotMatch(css, /\{(k|w)\}/, 'no unresolved aliases');
});
