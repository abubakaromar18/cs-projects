import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseColor, relativeLuminance, contrastRatio, wcagLevel, auditTheme } from '../src/contrast.js';

const close = (actual, expected, eps = 0.01) =>
  assert.ok(Math.abs(actual - expected) < eps, `${actual} !≈ ${expected}`);

test('parseColor handles short hex, long hex and rgb()', () => {
  assert.deepEqual(parseColor('#fff'), [255, 255, 255]);
  assert.deepEqual(parseColor('#1D4ED8'), [29, 78, 216]);
  assert.deepEqual(parseColor('rgb(10, 20, 30)'), [10, 20, 30]);
  assert.deepEqual(parseColor('rgb(10 20 30 / 0.5)'), [10, 20, 30]);
  assert.throws(() => parseColor('tomato'), TypeError);
  assert.throws(() => parseColor('rgb(300, 0, 0)'), TypeError);
});

test('relative luminance hits the WCAG anchor points', () => {
  assert.equal(relativeLuminance('#000'), 0);
  close(relativeLuminance('#fff'), 1, 1e-9);
  // Mid grey is much darker than 0.5 because sRGB is gamma-encoded.
  close(relativeLuminance('#808080'), 0.2159, 0.001);
  // Green contributes far more luminance than blue.
  assert.ok(relativeLuminance('#00ff00') > relativeLuminance('#0000ff') * 9);
});

test('contrast ratio is symmetric and spans 1..21', () => {
  close(contrastRatio('#000', '#fff'), 21);
  close(contrastRatio('#fff', '#000'), 21);
  assert.equal(contrastRatio('#abcdef', '#abcdef'), 1);
  // Known reference value: #767676 on white is the classic 4.54:1 grey.
  close(contrastRatio('#767676', '#ffffff'), 4.54);
});

test('wcagLevel uses text and non-text thresholds', () => {
  assert.equal(wcagLevel(7.1, 'text'), 'AAA');
  assert.equal(wcagLevel(4.6, 'text'), 'AA');
  assert.equal(wcagLevel(4.4, 'text'), 'Fail');
  assert.equal(wcagLevel(3.2, 'ui'), 'AA');
  assert.equal(wcagLevel(2.9, 'ui'), 'Fail');
});

test('auditTheme reports pass/fail per pair against the target', () => {
  const flat = new Map([
    ['fg.good', '#000000'],
    ['fg.weak', '#999999'],
    ['bg', '#ffffff'],
  ]);
  const pairs = [
    { fg: 'fg.good', bg: 'bg', kind: 'text' },
    { fg: 'fg.weak', bg: 'bg', kind: 'text' },
    { fg: 'fg.weak', bg: 'bg', kind: 'ui' },
  ];
  const [good, weakText, weakUi] = auditTheme(flat, pairs, 'AA');
  assert.equal(good.pass, true);
  assert.equal(good.level, 'AAA');
  assert.equal(weakText.pass, false); // 2.85:1 < 4.5
  assert.equal(weakUi.pass, false); // 2.85:1 < 3
  assert.throws(() => auditTheme(flat, [{ fg: 'nope', bg: 'bg', kind: 'text' }]), /missing token: nope/);
});
