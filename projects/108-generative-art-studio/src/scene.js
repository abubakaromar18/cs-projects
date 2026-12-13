// Scene construction: ties a generator, a seed and parameters together into
// a renderer-independent list of drawing commands.
//
// Command shapes (all coordinates in canvas pixels):
//   { type: 'polyline', points: [[x,y],...], stroke, weight, alpha? }
//   { type: 'circle', x, y, r, fill?, stroke?, weight? }
//   { type: 'rect', x, y, w, h, fill?, stroke?, weight? }
//   { type: 'arc', x, y, r, start, stop, stroke, weight }   (angles in radians)

import { Random } from './rng.js';
import { Noise2D } from './noise.js';
import { getPalette } from './palettes.js';
import flowField from './generators/flowField.js';
import circlePacking from './generators/circlePacking.js';
import subdivision from './generators/subdivision.js';
import truchet from './generators/truchet.js';

export const GENERATORS = [flowField, circlePacking, subdivision, truchet];

export function getGenerator(id) {
  const g = GENERATORS.find((gen) => gen.id === id);
  if (!g) throw new Error(`Unknown generator "${id}". Try: ${GENERATORS.map((x) => x.id).join(', ')}`);
  return g;
}

/** Default parameter values for a generator. */
export function defaultParams(generator) {
  return Object.fromEntries(generator.params.map((p) => [p.key, p.default]));
}

/** Merge user params over defaults, clamping to each parameter's range. */
export function resolveParams(generator, overrides = {}) {
  const out = defaultParams(generator);
  for (const p of generator.params) {
    if (overrides[p.key] === undefined || overrides[p.key] === '') continue;
    const v = Number(overrides[p.key]);
    if (Number.isFinite(v)) out[p.key] = Math.max(p.min, Math.min(p.max, v));
  }
  return out;
}

/**
 * Build a complete, deterministic scene.
 * Separate RNG streams are forked for the palette and the drawing so that
 * changing the palette never changes the composition, and vice versa.
 */
export function buildScene({ generator: id, seed, width = 800, height = 800, palette, params }) {
  const generator = getGenerator(id);
  const root = new Random(seed);
  const pal = getPalette(palette, root.fork('palette'));
  const resolved = resolveParams(generator, params);
  const commands = generator.generate({
    width,
    height,
    rng: root.fork(`draw:${generator.id}`),
    noise: new Noise2D(seed),
    palette: pal,
    params: resolved,
  });
  return { generator: generator.id, seed: String(seed), width, height, palette: pal, params: resolved, commands };
}

/** Serialise studio state to a URL hash so a piece can be shared by link. */
export function encodeState({ generator, seed, palette, params }) {
  const q = new URLSearchParams({ g: generator, s: String(seed) });
  if (palette) q.set('p', palette);
  for (const [k, v] of Object.entries(params || {})) q.set(k, String(v));
  return q.toString();
}

/** Inverse of encodeState. Unknown/invalid values fall back to defaults. */
export function decodeState(hash) {
  const q = new URLSearchParams(hash.replace(/^#/, ''));
  const gid = q.get('g');
  const generator = GENERATORS.find((x) => x.id === gid) || GENERATORS[0];
  const raw = {};
  for (const p of generator.params) if (q.has(p.key)) raw[p.key] = q.get(p.key);
  return {
    generator: generator.id,
    seed: q.get('s') || null,
    palette: q.get('p') || null,
    params: resolveParams(generator, raw),
  };
}
