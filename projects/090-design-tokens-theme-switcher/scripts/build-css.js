#!/usr/bin/env node
/**
 * Compile src/tokens.js -> styles/tokens.css and fail the build if any
 * theme misses its WCAG contrast target.
 *
 *   node scripts/build-css.js          write styles/tokens.css
 *   node scripts/build-css.js --check  exit 1 if the file is stale (CI)
 */
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import tokens from '../src/tokens.js';
import { buildTheme, generateCss } from '../src/resolve.js';
import { auditTheme } from '../src/contrast.js';

const outFile = fileURLToPath(new URL('../styles/tokens.css', import.meta.url));
const check = process.argv.includes('--check');

let failures = 0;
for (const name of Object.keys(tokens.themes)) {
  const target = tokens.themeTargets[name] ?? 'AA';
  const rows = auditTheme(buildTheme(tokens, name), tokens.contrastPairs, target);
  const bad = rows.filter((r) => !r.pass);
  const worst = Math.min(...rows.map((r) => r.ratio));
  console.log(`${name.padEnd(14)} target ${target.padEnd(3)}  ${rows.length - bad.length}/${rows.length} pairs pass  (lowest ${worst.toFixed(2)}:1)`);
  for (const r of bad) {
    console.error(`  ✗ ${r.fg} on ${r.bg}: ${r.ratio}:1 < ${r.required}:1`);
  }
  failures += bad.length;
}
if (failures) {
  console.error(`\n${failures} contrast failure(s); tokens.css not written.`);
  process.exit(1);
}

const css = generateCss(tokens);
if (check) {
  const current = await readFile(outFile, 'utf8').catch(() => '');
  if (current !== css) {
    console.error('styles/tokens.css is out of date. Run: npm run build');
    process.exit(1);
  }
  console.log('styles/tokens.css is up to date.');
} else {
  await writeFile(outFile, css);
  console.log(`Wrote ${outFile}`);
}
