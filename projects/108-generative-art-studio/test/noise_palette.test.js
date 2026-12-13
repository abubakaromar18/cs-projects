import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Noise2D } from '../src/noise.js';
import { hexToRgb, rgbToHex, mixHex, gradientAt, getPalette, PALETTE_NAMES } from '../src/palettes.js';
import { Random } from '../src/rng.js';

test('noise is deterministic per seed and differs across seeds', () => {
  const a = new Noise2D('x');
  const b = new Noise2D('x');
  const c = new Noise2D('y');
  let differs = false;
  for (let i = 0; i < 50; i++) {
    const x = i * 0.37;
    const y = i * 0.61;
    assert.equal(a.noise(x, y), b.noise(x, y));
    if (a.noise(x, y) !== c.noise(x, y)) differs = true;
  }
  assert.ok(differs);
});

test('noise is zero at integer lattice points (gradient noise property)', () => {
  const n = new Noise2D('lattice');
  for (let x = -3; x <= 3; x++) for (let y = -3; y <= 3; y++) assert.ok(Math.abs(n.noise(x, y)) < 1e-12);
});

test('noise and fbm stay within [-1, 1]', () => {
  const n = new Noise2D('bounds');
  const r = new Random('pts');
  for (let i = 0; i < 5000; i++) {
    const x = r.range(-100, 100);
    const y = r.range(-100, 100);
    const v = n.noise(x, y);
    const f = n.fbm(x, y, 5);
    assert.ok(v >= -1 && v <= 1, `noise ${v}`);
    assert.ok(f >= -1 && f <= 1, `fbm ${f}`);
  }
});

test('noise is continuous: tiny steps give tiny changes', () => {
  const n = new Noise2D('smooth');
  for (let i = 0; i < 200; i++) {
    const x = i * 0.113;
    const y = i * 0.071;
    assert.ok(Math.abs(n.noise(x, y) - n.noise(x + 1e-4, y)) < 1e-2);
  }
});

test('hex <-> rgb round trips, including shorthand', () => {
  assert.deepEqual(hexToRgb('#ff8000'), { r: 255, g: 128, b: 0 });
  assert.deepEqual(hexToRgb('#fff'), { r: 255, g: 255, b: 255 });
  assert.equal(rgbToHex({ r: 255, g: 128, b: 0 }), '#ff8000');
  assert.equal(rgbToHex({ r: 300, g: -4, b: 12.6 }), '#ff000d');
  assert.throws(() => hexToRgb('#zzzzzz'));
});

test('mixHex interpolates endpoints and midpoint', () => {
  assert.equal(mixHex('#000000', '#ffffff', 0), '#000000');
  assert.equal(mixHex('#000000', '#ffffff', 1), '#ffffff');
  assert.equal(mixHex('#000000', '#ffffff', 0.5), '#808080');
});

test('gradientAt hits each stop and clamps out-of-range t', () => {
  const stops = ['#000000', '#ff0000', '#ffffff'];
  assert.equal(gradientAt(stops, 0), '#000000');
  assert.equal(gradientAt(stops, 0.5), '#ff0000');
  assert.equal(gradientAt(stops, 1), '#ffffff');
  assert.equal(gradientAt(stops, 7), '#ffffff');
  assert.equal(gradientAt(stops, -1), '#000000');
});

test('every palette has valid colours', () => {
  for (const name of PALETTE_NAMES) {
    const p = getPalette(name);
    assert.equal(p.name, name);
    hexToRgb(p.background);
    assert.ok(p.colors.length >= 3);
    p.colors.forEach((c) => hexToRgb(c));
  }
});

test('getPalette falls back to a seeded random choice', () => {
  const a = getPalette(null, new Random('pal'));
  const b = getPalette('nonexistent', new Random('pal'));
  assert.equal(a.name, b.name);
  assert.ok(PALETTE_NAMES.includes(a.name));
});
