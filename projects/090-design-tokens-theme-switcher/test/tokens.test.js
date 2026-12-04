import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import tokens from '../src/tokens.js';
import { buildTheme, generateCss } from '../src/resolve.js';
import { auditTheme } from '../src/contrast.js';
import { THEMES } from '../src/theme-manager.js';

test('every theme the manager knows has tokens and a WCAG target', () => {
  assert.deepEqual(Object.keys(tokens.themes).sort(), [...THEMES].sort());
  for (const name of THEMES) assert.ok(tokens.themeTargets[name], name);
});

test('all themes define the same token set (no missing variables)', () => {
  const keySets = THEMES.map((n) => [...buildTheme(tokens, n).keys()].sort().join());
  assert.equal(new Set(keySets).size, 1);
});

test('every alias resolves to a concrete value', () => {
  for (const name of THEMES) {
    for (const [path, value] of buildTheme(tokens, name)) {
      assert.doesNotMatch(value, /\{[^}]*\}/, `${name}: ${path} = ${value}`);
    }
  }
});

for (const name of THEMES) {
  test(`${name} theme meets WCAG ${tokens.themeTargets[name]} for every required pair`, () => {
    const rows = auditTheme(buildTheme(tokens, name), tokens.contrastPairs, tokens.themeTargets[name]);
    const failures = rows.filter((r) => !r.pass).map((r) => `${r.fg} on ${r.bg}: ${r.ratio}`);
    assert.deepEqual(failures, []);
  });
}

test('high-contrast goes beyond colour: thicker borders, no shadow, no motion', () => {
  const hc = buildTheme(tokens, 'high-contrast');
  assert.equal(hc.get('border.width'), '2px');
  assert.equal(hc.get('shadow.card'), 'none');
  assert.equal(hc.get('motion.duration'), '0ms');
});

test('committed styles/tokens.css matches the generator output', async () => {
  const committed = await readFile(new URL('../styles/tokens.css', import.meta.url), 'utf8');
  assert.equal(committed, generateCss(tokens), 'run `npm run build`');
});
