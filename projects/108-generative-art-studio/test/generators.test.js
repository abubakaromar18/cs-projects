import { test } from 'node:test';
import assert from 'node:assert/strict';
import { GENERATORS, buildScene, getGenerator, resolveParams, encodeState, decodeState } from '../src/scene.js';
import { packCircles, SpatialGrid } from '../src/generators/circlePacking.js';
import { subdivide } from '../src/generators/subdivision.js';
import { sceneToSvg, arcPath } from '../src/svg.js';
import { Random } from '../src/rng.js';

const W = 400;
const H = 400;

for (const gen of GENERATORS) {
  test(`${gen.id}: same seed => identical scene`, () => {
    const a = buildScene({ generator: gen.id, seed: 'repro', width: W, height: H });
    const b = buildScene({ generator: gen.id, seed: 'repro', width: W, height: H });
    assert.deepEqual(a, b);
    assert.ok(a.commands.length > 0);
  });

  test(`${gen.id}: different seeds => different scenes`, () => {
    const a = buildScene({ generator: gen.id, seed: 'one', width: W, height: H });
    const b = buildScene({ generator: gen.id, seed: 'two', width: W, height: H });
    assert.notDeepEqual(a.commands, b.commands);
  });

  test(`${gen.id}: params declare sane ranges and defaults`, () => {
    for (const p of gen.params) {
      assert.ok(p.min <= p.default && p.default <= p.max, `${p.key} default out of range`);
      assert.ok(p.step > 0);
    }
  });

  test(`${gen.id}: renders to well-formed SVG`, () => {
    const svg = sceneToSvg(buildScene({ generator: gen.id, seed: 's<v>g', width: W, height: H }));
    assert.match(svg, /^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg"/);
    assert.match(svg, /<\/svg>$/);
    assert.ok(!svg.includes('NaN'), 'SVG contains NaN');
    assert.ok(svg.includes('s&lt;v&gt;g'), 'seed should be XML-escaped');
  });
}

test('changing the palette does not change the composition', () => {
  const a = buildScene({ generator: 'circles', seed: 'p', width: W, height: H, palette: 'ember' });
  const b = buildScene({ generator: 'circles', seed: 'p', width: W, height: H, palette: 'tide' });
  assert.deepEqual(a.commands.map((c) => [c.x, c.y, c.r]), b.commands.map((c) => [c.x, c.y, c.r]));
});

test('unknown generator throws a helpful error', () => {
  assert.throws(() => getGenerator('nope'), /Unknown generator "nope"/);
});

test('resolveParams clamps and ignores junk', () => {
  const gen = getGenerator('flow');
  const p = resolveParams(gen, { particles: 999999, steps: 'abc', scale: '' });
  assert.equal(p.particles, 1500);
  assert.equal(p.steps, 120);
  assert.equal(p.scale, 2.5);
});

test('URL state round-trips through encode/decode', () => {
  const state = { generator: 'truchet', seed: 'k7q2-mzx9', palette: 'neon', params: resolveParams(getGenerator('truchet'), { cells: 24 }) };
  const decoded = decodeState('#' + encodeState(state));
  assert.deepEqual(decoded, state);
});

test('decodeState falls back to defaults for an empty hash', () => {
  const s = decodeState('');
  assert.equal(s.generator, GENERATORS[0].id);
  assert.equal(s.seed, null);
});

test('circle packing: circles never overlap and stay inside the canvas', () => {
  const circles = packCircles({ width: W, height: H, rng: new Random('pack'), attempts: 3000, minR: 2, maxR: 40, padding: 1 });
  assert.ok(circles.length > 50);
  for (let i = 0; i < circles.length; i++) {
    const a = circles[i];
    assert.ok(a.x - a.r >= 0 && a.x + a.r <= W && a.y - a.r >= 0 && a.y + a.r <= H);
    for (let j = i + 1; j < circles.length; j++) {
      const b = circles[j];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      assert.ok(d >= a.r + b.r + 1 - 1e-9, `circles ${i} and ${j} overlap`);
    }
  }
});

test('spatial grid finds collisions across cell boundaries', () => {
  const g = new SpatialGrid(100, 100, 10);
  g.insert({ x: 19, y: 19, r: 5 });
  assert.equal(g.collides(26, 19, 3), true); // neighbouring cell
  assert.equal(g.collides(60, 60, 3), false);
});

test('subdivision tiles exactly cover the canvas with no overlap', () => {
  const tiles = subdivide({ x: 0, y: 0, w: W, h: H }, 0, { rng: new Random('tiles'), minSize: 20, splitChance: 0.8 });
  assert.ok(tiles.length >= 2);
  const area = tiles.reduce((s, t) => s + t.w * t.h, 0);
  assert.ok(Math.abs(area - W * H) < 1e-6);
  for (const t of tiles) assert.ok(t.w >= 20 - 1e-9 && t.h >= 20 - 1e-9, 'tile below min size');
  // Sample points: each must lie in exactly one tile.
  const r = new Random('probe');
  for (let i = 0; i < 500; i++) {
    const x = r.range(0, W);
    const y = r.range(0, H);
    const hits = tiles.filter((t) => x >= t.x && x < t.x + t.w && y >= t.y && y < t.y + t.h).length;
    assert.equal(hits, 1);
  }
});

test('truchet emits two arcs per tile', () => {
  const s = buildScene({ generator: 'truchet', seed: 't', width: W, height: H, params: { cells: 10 } });
  assert.equal(s.commands.length, 10 * 10 * 2);
  assert.ok(s.commands.every((c) => c.type === 'arc'));
});

test('flow field polylines stay within the canvas', () => {
  const s = buildScene({ generator: 'flow', seed: 'f', width: W, height: H, params: { particles: 200 } });
  for (const c of s.commands) {
    for (const [x, y] of c.points) assert.ok(x >= 0 && x <= W && y >= 0 && y <= H);
  }
});

test('arcPath draws a quarter arc between the right endpoints', () => {
  assert.equal(arcPath(0, 0, 10, 0, Math.PI / 2), 'M10 0 A10 10 0 0 1 0 10');
});
