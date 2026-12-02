/**
 * Arc-length measurement and point-at-length lookup.
 *
 * Bézier curves are parameterised by t, but t is not proportional to distance
 * along the curve. To move an object at constant speed (or to animate a
 * "draw-on" stroke) we build a lookup table of cumulative lengths at sampled
 * t values, then binary-search it and interpolate linearly inside the bracket.
 */

import { type Cubic, type Point, derivCubic, dist, evalCubic } from "./geometry.js";
import type { Subpath } from "./normalize.js";

interface Sample {
  seg: number; // index into the flattened segment list
  t: number; // parameter within that segment
  len: number; // cumulative arc length up to this sample
}

export interface PathPoint extends Point {
  /** Tangent direction in degrees (0 = +x, clockwise in SVG's y-down space). */
  angle: number;
}

export class PathSampler {
  private readonly segments: Cubic[] = [];
  private readonly table: Sample[] = [];
  readonly totalLength: number;

  /** @param samplesPerSegment higher = more accurate lengths, more memory. */
  constructor(subpaths: Subpath[], samplesPerSegment = 48) {
    for (const s of subpaths) this.segments.push(...s.segments);
    if (this.segments.length === 0) throw new Error("Cannot measure an empty path");

    let len = 0;
    this.table.push({ seg: 0, t: 0, len: 0 });
    this.segments.forEach((c, seg) => {
      let prev = c[0];
      for (let i = 1; i <= samplesPerSegment; i++) {
        const t = i / samplesPerSegment;
        const p = evalCubic(c, t);
        len += dist(prev, p);
        prev = p;
        this.table.push({ seg, t, len });
      }
    });
    this.totalLength = len;
  }

  /** Point and tangent at a distance along the whole path (clamped to [0, totalLength]). */
  pointAtLength(length: number): PathPoint {
    const target = Math.min(Math.max(length, 0), this.totalLength);
    // Binary search for the first sample with len >= target.
    let lo = 0, hi = this.table.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (this.table[mid]!.len < target) lo = mid + 1;
      else hi = mid;
    }
    const b = this.table[lo]!;
    const a = this.table[Math.max(0, lo - 1)]!;

    let seg = b.seg;
    let t = b.t;
    // Interpolate t within the bracket when both samples are on the same segment.
    if (a.seg === b.seg && b.len > a.len) {
      t = a.t + ((target - a.len) / (b.len - a.len)) * (b.t - a.t);
    } else if (a.seg !== b.seg && b.len > a.len) {
      // Bracket crosses a segment boundary: a is the end (t=1) of the previous segment.
      const frac = (target - a.len) / (b.len - a.len);
      t = frac * b.t;
      seg = b.seg;
    }

    const c = this.segments[seg]!;
    const p = evalCubic(c, t);
    let d = derivCubic(c, t);
    // A zero derivative (coincident control points) has no direction; nudge t.
    if (d.x === 0 && d.y === 0) d = derivCubic(c, t < 0.5 ? t + 1e-3 : t - 1e-3);
    return { x: p.x, y: p.y, angle: (Math.atan2(d.y, d.x) * 180) / Math.PI };
  }

  /** Point at a fraction (0..1) of the total length. */
  pointAt(fraction: number): PathPoint {
    return this.pointAtLength(fraction * this.totalLength);
  }
}

/**
 * Stroke dash settings that reveal the first `progress` fraction of a path:
 * a dash as long as the path, shifted so only part of it is visible.
 */
export function drawOnStyle(totalLength: number, progress: number): { dasharray: string; dashoffset: number } {
  const p = Math.min(Math.max(progress, 0), 1);
  return { dasharray: `${totalLength} ${totalLength}`, dashoffset: totalLength * (1 - p) };
}
