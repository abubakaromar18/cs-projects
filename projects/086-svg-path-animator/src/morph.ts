/**
 * Shape morphing between two arbitrary SVG paths.
 *
 * Interpolating two paths point-by-point only works when they have the same
 * *structure*: the same number of subpaths, the same number of segments in
 * each, and segments of the same kind. Normalisation already made every
 * segment a cubic; this module makes the counts match and picks a good
 * correspondence, then interpolates.
 *
 *   1. Pad the path with fewer subpaths with degenerate (zero-size) subpaths
 *      that sit at the centre of their counterpart, so extra shapes "grow".
 *   2. For each subpath pair, subdivide the one with fewer segments (always
 *      splitting its currently longest segment with de Casteljau) until the
 *      counts match. Subdivision never changes the drawn shape.
 *   3. For closed pairs, try every cyclic rotation of the target's start
 *      point (and both winding directions) and keep the one whose segment
 *      starts are closest in total squared distance. This is a brute-force
 *      O(n²) assignment that removes most of the "twisting" in a naive morph.
 *   4. Linearly interpolate every control point.
 */

import {
  type Cubic,
  type Point,
  approxCubicLength,
  dist2,
  evalCubic,
  lerpPoint,
  pt,
  reverseCubic,
  splitCubic,
} from "./geometry.js";
import { type Subpath, toCubics } from "./normalize.js";
import { toPathString } from "./serialize.js";

export interface MorphOptions {
  /** Try rotating closed subpaths' start points for the best match (default true). */
  optimizeRotation?: boolean;
  /** Also try reversing direction when matching (default true). */
  allowReverse?: boolean;
  /** Decimal places in the generated `d` strings (default 2). */
  precision?: number;
}

export interface Morph {
  /** The prepared, structurally compatible source path. */
  readonly from: Subpath[];
  /** The prepared, structurally compatible target path. */
  readonly to: Subpath[];
  /** Interpolated geometry at t ∈ [0, 1] (t outside the range extrapolates, which easings like "back" use). */
  shapeAt(t: number): Subpath[];
  /** Interpolated `d` attribute at t. */
  at(t: number): string;
}

export function createMorph(fromD: string, toD: string, options: MorphOptions = {}): Morph {
  const [from, to] = makeCompatible(toCubics(fromD), toCubics(toD), options);
  const precision = options.precision ?? 2;
  const shapeAt = (t: number) => interpolate(from, to, t);
  return { from, to, shapeAt, at: (t) => toPathString(shapeAt(t), precision) };
}

/** Return copies of `a` and `b` with identical structure, ready for interpolation. */
export function makeCompatible(a: Subpath[], b: Subpath[], options: MorphOptions = {}): [Subpath[], Subpath[]] {
  if (a.length === 0 || b.length === 0) throw new Error("Cannot morph an empty path");
  const optimize = options.optimizeRotation ?? true;
  const allowReverse = options.allowReverse ?? true;

  const A = a.map(cloneSubpath);
  const B = b.map(cloneSubpath);
  // 1. Equalise subpath counts.
  while (A.length < B.length) A.push(collapsed(B[A.length]!));
  while (B.length < A.length) B.push(collapsed(A[B.length]!));

  const outA: Subpath[] = [];
  const outB: Subpath[] = [];
  for (let i = 0; i < A.length; i++) {
    // 2. Equalise segment counts.
    const n = Math.max(A[i]!.segments.length, B[i]!.segments.length);
    const sa = subdivideTo(A[i]!, n);
    let sb = subdivideTo(B[i]!, n);
    // 3. Best correspondence.
    if (optimize) sb = bestAlignment(sa, sb, allowReverse);
    outA.push(sa);
    outB.push(sb);
  }
  return [outA, outB];
}

/** Lerp every control point of two compatible paths. */
export function interpolate(a: Subpath[], b: Subpath[], t: number): Subpath[] {
  return a.map((sa, i) => {
    const sb = b[i]!;
    return {
      closed: t < 0.5 ? sa.closed : sb.closed,
      segments: sa.segments.map((ca, j) => {
        const cb = sb.segments[j]!;
        return [0, 1, 2, 3].map((k) => lerpPoint(ca[k]!, cb[k]!, t)) as Cubic;
      }),
    };
  });
}

/** Split the longest segment repeatedly until the subpath has `count` segments. */
export function subdivideTo(sub: Subpath, count: number): Subpath {
  const segs = sub.segments.slice();
  const lens = segs.map(approxCubicLength);
  while (segs.length < count) {
    let longest = 0;
    for (let i = 1; i < lens.length; i++) if (lens[i]! > lens[longest]!) longest = i;
    const [l, r] = splitCubic(segs[longest]!, 0.5);
    segs.splice(longest, 1, l, r);
    lens.splice(longest, 1, approxCubicLength(l), approxCubicLength(r));
  }
  return { closed: sub.closed, segments: segs };
}

/** Choose the rotation/direction of `b` that best lines up with `a`. */
export function bestAlignment(a: Subpath, b: Subpath, allowReverse = true): Subpath {
  const candidates: Subpath[] = [b];
  if (allowReverse) candidates.push(reverseSubpath(b));

  let best = b;
  let bestCost = Infinity;
  for (const cand of candidates) {
    // Open paths have fixed ends, so only the identity "rotation" is valid.
    const rotations = a.closed && cand.closed ? cand.segments.length : 1;
    for (let r = 0; r < rotations; r++) {
      const cost = alignmentCost(a, cand, r);
      if (cost < bestCost - 1e-9) {
        bestCost = cost;
        best = r === 0 ? cand : rotateSubpath(cand, r);
      }
    }
  }
  return best;
}

/** Sum of squared distances between corresponding segment start points (and the final end point). */
function alignmentCost(a: Subpath, b: Subpath, rotation: number): number {
  const n = a.segments.length;
  let cost = 0;
  for (let i = 0; i < n; i++) cost += dist2(a.segments[i]![0], b.segments[(i + rotation) % n]![0]);
  cost += dist2(a.segments[n - 1]![3], b.segments[(n - 1 + rotation) % n]![3]);
  return cost;
}

export function rotateSubpath(sub: Subpath, r: number): Subpath {
  const n = sub.segments.length;
  return { closed: sub.closed, segments: sub.segments.map((_, i) => sub.segments[(i + r) % n]!) };
}

export function reverseSubpath(sub: Subpath): Subpath {
  return { closed: sub.closed, segments: sub.segments.slice().reverse().map(reverseCubic) };
}

/** A zero-size stand-in placed at the centre of `like`, with the same segment count. */
function collapsed(like: Subpath): Subpath {
  const c = centroid(like);
  return { closed: like.closed, segments: like.segments.map(() => [c, c, c, c] as Cubic) };
}

/**
 * Length-weighted average of points sampled along a subpath: a cheap "centre"
 * that is not skewed by how many segments happen to sit on one side.
 */
export function centroid(sub: Subpath): Point {
  let x = 0, y = 0, w = 0;
  const samples = 8;
  for (const s of sub.segments) {
    const weight = approxCubicLength(s) / samples;
    for (let i = 0; i < samples; i++) {
      const p = evalCubic(s, (i + 0.5) / samples);
      x += p.x * weight;
      y += p.y * weight;
      w += weight;
    }
  }
  if (w === 0) return { ...sub.segments[0]![0] };
  return pt(x / w, y / w);
}

function cloneSubpath(s: Subpath): Subpath {
  return { closed: s.closed, segments: s.segments.map((c) => c.map((p) => ({ ...p })) as Cubic) };
}
