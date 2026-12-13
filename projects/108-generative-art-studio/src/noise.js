// Seeded 2D gradient (Perlin) noise with fractal Brownian motion.
//
// p5 has noise() built in, but it shares global state with the sketch and is
// unavailable in our headless Node tests and SVG exporter. Implementing it
// here keeps every generator a pure function of (seed, params).

import { Random } from './rng.js';

const fade = (t) => t * t * t * (t * (t * 6 - 15) + 10); // 6t^5 - 15t^4 + 10t^3
const lerp = (a, b, t) => a + (b - a) * t;

// Eight unit-ish gradient directions; classic "improved noise" choice for 2D.
const GRADS = [
  [1, 0], [-1, 0], [0, 1], [0, -1],
  [Math.SQRT1_2, Math.SQRT1_2], [-Math.SQRT1_2, Math.SQRT1_2],
  [Math.SQRT1_2, -Math.SQRT1_2], [-Math.SQRT1_2, -Math.SQRT1_2],
];

export class Noise2D {
  /** @param {string|number} seed */
  constructor(seed) {
    const rng = new Random(`noise:${seed}`);
    // Permutation table of 0..255, shuffled by the seed and doubled so we can
    // index perm[i + perm[j]] without wrapping.
    const p = rng.shuffle([...Array(256).keys()]);
    this.perm = new Uint8Array(512);
    for (let i = 0; i < 512; i++) this.perm[i] = p[i & 255];
  }

  _grad(ix, iy, dx, dy) {
    const g = GRADS[this.perm[ix + this.perm[iy]] & 7];
    return g[0] * dx + g[1] * dy;
  }

  /** Single octave of noise, roughly in [-1, 1]. */
  noise(x, y) {
    const x0 = Math.floor(x);
    const y0 = Math.floor(y);
    const fx = x - x0;
    const fy = y - y0;
    const ix = x0 & 255;
    const iy = y0 & 255;

    const n00 = this._grad(ix, iy, fx, fy);
    const n10 = this._grad(ix + 1, iy, fx - 1, fy);
    const n01 = this._grad(ix, iy + 1, fx, fy - 1);
    const n11 = this._grad(ix + 1, iy + 1, fx - 1, fy - 1);

    const u = fade(fx);
    const v = fade(fy);
    // Scale so the practical output range is close to [-1, 1].
    return lerp(lerp(n00, n10, u), lerp(n01, n11, u), v) * Math.SQRT2;
  }

  /**
   * Fractal Brownian motion: sum several octaves, each at double frequency
   * and reduced amplitude, normalised back to roughly [-1, 1].
   */
  fbm(x, y, octaves = 4, lacunarity = 2, gain = 0.5) {
    let amp = 1;
    let freq = 1;
    let sum = 0;
    let norm = 0;
    for (let o = 0; o < octaves; o++) {
      sum += amp * this.noise(x * freq, y * freq);
      norm += amp;
      amp *= gain;
      freq *= lacunarity;
    }
    return sum / norm;
  }
}
