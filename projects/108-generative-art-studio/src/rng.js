// Seeded pseudo-random number generation.
//
// Generative art is only shareable if it is reproducible: the same seed must
// always produce the same picture. Math.random() cannot be seeded, so we
// implement our own small, fast PRNG (mulberry32) and a string hash so that
// human-friendly seeds like "sunset-42" map to a 32-bit integer state.

/**
 * Hash an arbitrary string to an unsigned 32-bit integer (FNV-1a variant
 * followed by a murmur3-style avalanche finalizer so similar strings diverge).
 * @param {string} str
 * @returns {number}
 */
export function hashString(str) {
  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  // Final avalanche so that "a1" and "a2" produce very different states.
  h ^= h >>> 16;
  h = Math.imul(h, 0x85ebca6b);
  h ^= h >>> 13;
  h = Math.imul(h, 0xc2b2ae35);
  h ^= h >>> 16;
  return h >>> 0;
}

/**
 * mulberry32: a tiny 32-bit PRNG with a full 2^32 period and good statistical
 * quality for graphics work. Returns a function producing floats in [0, 1).
 * @param {number} seed unsigned 32-bit integer
 */
export function mulberry32(seed) {
  let a = seed >>> 0;
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A convenience wrapper with the helpers sketches actually need. */
export class Random {
  /** @param {string|number} seed */
  constructor(seed) {
    this.seed = String(seed);
    this._next = mulberry32(hashString(this.seed));
    this._spareGaussian = null;
  }

  /** Float in [0, 1). */
  float() {
    return this._next();
  }

  /** Float in [min, max). */
  range(min, max) {
    return min + (max - min) * this._next();
  }

  /** Integer in [min, max] (inclusive). */
  int(min, max) {
    return Math.floor(this.range(min, max + 1));
  }

  /** True with probability p. */
  chance(p = 0.5) {
    return this._next() < p;
  }

  /** Uniformly pick one element of a non-empty array. */
  pick(arr) {
    if (arr.length === 0) throw new RangeError('pick() from empty array');
    return arr[Math.floor(this._next() * arr.length)];
  }

  /** Pick according to non-negative weights (same length as items). */
  weighted(items, weights) {
    const total = weights.reduce((s, w) => s + w, 0);
    let r = this._next() * total;
    for (let i = 0; i < items.length; i++) {
      r -= weights[i];
      if (r < 0) return items[i];
    }
    return items[items.length - 1];
  }

  /**
   * Normally distributed value via the Box–Muller transform. Box–Muller
   * yields two independent samples per call; we cache the spare one.
   */
  gaussian(mean = 0, sd = 1) {
    if (this._spareGaussian !== null) {
      const s = this._spareGaussian;
      this._spareGaussian = null;
      return mean + sd * s;
    }
    let u = 0;
    while (u === 0) u = this._next(); // avoid log(0)
    const v = this._next();
    const mag = Math.sqrt(-2 * Math.log(u));
    this._spareGaussian = mag * Math.sin(2 * Math.PI * v);
    return mean + sd * mag * Math.cos(2 * Math.PI * v);
  }

  /** Fisher–Yates shuffle; returns a new array. */
  shuffle(arr) {
    const out = arr.slice();
    for (let i = out.length - 1; i > 0; i--) {
      const j = Math.floor(this._next() * (i + 1));
      [out[i], out[j]] = [out[j], out[i]];
    }
    return out;
  }

  /** Derive an independent child stream (e.g. one per layer). */
  fork(label) {
    return new Random(`${this.seed}/${label}`);
  }
}

/** Generate a short, readable random seed such as "k7q2-mzx9". */
export function randomSeed(source = Math.random) {
  const alphabet = 'abcdefghijkmnpqrstuvwxyz23456789';
  let s = '';
  for (let i = 0; i < 8; i++) {
    if (i === 4) s += '-';
    s += alphabet[Math.floor(source() * alphabet.length)];
  }
  return s;
}
