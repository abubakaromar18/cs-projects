import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Random, hashString, mulberry32, randomSeed } from '../src/rng.js';

test('hashString is deterministic and spreads similar inputs', () => {
  assert.equal(hashString('abc'), hashString('abc'));
  assert.notEqual(hashString('a1'), hashString('a2'));
  const h = hashString('');
  assert.ok(Number.isInteger(h) && h >= 0 && h < 2 ** 32);
});

test('mulberry32 produces the same sequence for the same seed', () => {
  const a = mulberry32(42);
  const b = mulberry32(42);
  for (let i = 0; i < 100; i++) assert.equal(a(), b());
});

test('Random outputs stay within their ranges', () => {
  const r = new Random('ranges');
  for (let i = 0; i < 2000; i++) {
    const f = r.float();
    assert.ok(f >= 0 && f < 1);
    const x = r.range(-5, 5);
    assert.ok(x >= -5 && x < 5);
    const n = r.int(1, 6);
    assert.ok(Number.isInteger(n) && n >= 1 && n <= 6);
  }
});

test('int() reaches both inclusive endpoints', () => {
  const r = new Random('dice');
  const seen = new Set();
  for (let i = 0; i < 500; i++) seen.add(r.int(1, 6));
  assert.deepEqual([...seen].sort(), [1, 2, 3, 4, 5, 6]);
});

test('float() is roughly uniform', () => {
  const r = new Random('uniform');
  const buckets = new Array(10).fill(0);
  const N = 20000;
  for (let i = 0; i < N; i++) buckets[Math.floor(r.float() * 10)]++;
  for (const b of buckets) assert.ok(Math.abs(b - N / 10) < N * 0.015, `bucket ${b} too far from ${N / 10}`);
});

test('gaussian() has approximately the requested mean and sd', () => {
  const r = new Random('normal');
  const N = 20000;
  const xs = Array.from({ length: N }, () => r.gaussian(10, 2));
  const mean = xs.reduce((s, x) => s + x, 0) / N;
  const sd = Math.sqrt(xs.reduce((s, x) => s + (x - mean) ** 2, 0) / N);
  assert.ok(Math.abs(mean - 10) < 0.1, `mean ${mean}`);
  assert.ok(Math.abs(sd - 2) < 0.1, `sd ${sd}`);
});

test('shuffle returns a permutation without mutating the input', () => {
  const r = new Random('shuffle');
  const input = [1, 2, 3, 4, 5, 6, 7, 8];
  const out = r.shuffle(input);
  assert.deepEqual(input, [1, 2, 3, 4, 5, 6, 7, 8]);
  assert.deepEqual([...out].sort((a, b) => a - b), input);
});

test('weighted() never picks a zero-weight item', () => {
  const r = new Random('weights');
  for (let i = 0; i < 500; i++) assert.notEqual(r.weighted(['a', 'b', 'c'], [1, 0, 3]), 'b');
});

test('pick() throws on an empty array', () => {
  assert.throws(() => new Random(1).pick([]), RangeError);
});

test('fork() streams are reproducible and independent of the parent', () => {
  const a = new Random('root').fork('layer');
  const b = new Random('root').fork('layer');
  const c = new Random('root').fork('other');
  const seqA = [a.float(), a.float()];
  assert.deepEqual(seqA, [b.float(), b.float()]);
  assert.notDeepEqual(seqA, [c.float(), c.float()]);
});

test('randomSeed() produces a readable 9-character seed', () => {
  assert.match(randomSeed(), /^[a-z2-9]{4}-[a-z2-9]{4}$/);
  assert.equal(randomSeed(() => 0), 'aaaa-aaaa');
});
