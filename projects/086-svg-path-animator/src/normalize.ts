/**
 * Normalisation: turn any parsed path into absolute cubic Bézier subpaths.
 *
 * After this step every command family collapses into one representation:
 *   - relative coordinates are resolved against the current point,
 *   - H/V/L become straight cubics,
 *   - S/T "smooth" commands get their reflected control point,
 *   - Q/T are degree-elevated to cubics (exact),
 *   - A (elliptical arcs) are converted from endpoint to centre
 *     parameterisation and approximated with ≤ 90° cubic pieces.
 */

import { parsePath, type PathCommand } from "./parser.js";
import { type Cubic, type Point, lineToCubic, pt, quadToCubic } from "./geometry.js";

export interface Subpath {
  /** Cubic segments in drawing order; segments[i][3] === segments[i+1][0]. */
  segments: Cubic[];
  /** True when the subpath ended with Z (its last point meets its first). */
  closed: boolean;
}

/** Convenience: parse + normalise in one call. */
export function toCubics(d: string): Subpath[] {
  return normalize(parsePath(d));
}

export function normalize(commands: PathCommand[]): Subpath[] {
  const result: Subpath[] = [];
  let sub: Subpath | null = null;

  let cur = pt(0, 0); // current point
  let start = pt(0, 0); // start of the current subpath (where Z returns to)
  // The previous command's "second control point", used for S/T reflection.
  let lastCubicCtrl: Point | null = null;
  let lastQuadCtrl: Point | null = null;

  const flush = () => {
    if (sub && sub.segments.length > 0) result.push(sub);
    sub = null;
  };
  const markClosed = () => {
    if (sub) sub.closed = true;
  };
  const push = (c: Cubic) => {
    if (!sub) sub = { segments: [], closed: false };
    sub.segments.push(c);
    cur = c[3];
  };

  for (const { type, args } of commands) {
    const rel = type === type.toLowerCase();
    const ox = rel ? cur.x : 0;
    const oy = rel ? cur.y : 0;
    const abs = (i: number): Point => pt(args[i]! + ox, args[i + 1]! + oy);
    let nextCubicCtrl: Point | null = null;
    let nextQuadCtrl: Point | null = null;

    switch (type.toUpperCase()) {
      case "M": {
        flush();
        cur = abs(0);
        start = cur;
        break;
      }
      case "L":
        push(lineToCubic(cur, abs(0)));
        break;
      case "H":
        push(lineToCubic(cur, pt(args[0]! + ox, cur.y)));
        break;
      case "V":
        push(lineToCubic(cur, pt(cur.x, args[0]! + oy)));
        break;
      case "C": {
        const c1 = abs(0), c2 = abs(2), end = abs(4);
        push([cur, c1, c2, end]);
        nextCubicCtrl = c2;
        break;
      }
      case "S": {
        // First control = reflection of the previous C/S second control, else the current point.
        const c1: Point = lastCubicCtrl ? reflect(lastCubicCtrl, cur) : cur;
        const c2 = abs(0), end = abs(2);
        push([cur, c1, c2, end]);
        nextCubicCtrl = c2;
        break;
      }
      case "Q": {
        const q = abs(0), end = abs(2);
        push(quadToCubic(cur, q, end));
        nextQuadCtrl = q;
        break;
      }
      case "T": {
        const q: Point = lastQuadCtrl ? reflect(lastQuadCtrl, cur) : cur;
        const end = abs(0);
        push(quadToCubic(cur, q, end));
        nextQuadCtrl = q;
        break;
      }
      case "A": {
        const [rx, ry, rot, large, sweep] = args as [number, number, number, number, number];
        const end = abs(5);
        for (const c of arcToCubics(cur, end, rx, ry, rot, large === 1, sweep === 1)) push(c);
        break;
      }
      case "Z": {
        // Close with an explicit line if needed, so the segment list fully describes the shape.
        if (cur.x !== start.x || cur.y !== start.y) push(lineToCubic(cur, start));
        markClosed();
        flush();
        cur = start;
        break;
      }
    }
    lastCubicCtrl = nextCubicCtrl;
    lastQuadCtrl = nextQuadCtrl;
  }
  flush();
  return result;
}

/** Reflect point p about centre c. */
function reflect(p: Point, c: Point): Point {
  return pt(2 * c.x - p.x, 2 * c.y - p.y);
}

/** Signed angle from vector u to vector v. */
function vecAngle(ux: number, uy: number, vx: number, vy: number): number {
  return Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy);
}

/**
 * Convert an SVG elliptical arc (endpoint parameterisation) into cubic pieces.
 * Follows the SVG implementation notes, "Conversion from endpoint to centre
 * parameterization" (SVG 1.1 Appendix F.6.5), including out-of-range radii
 * correction (F.6.6).
 */
export function arcToCubics(
  p1: Point,
  p2: Point,
  rxIn: number,
  ryIn: number,
  rotationDeg: number,
  largeArc: boolean,
  sweep: boolean,
): Cubic[] {
  if (p1.x === p2.x && p1.y === p2.y) return []; // identical endpoints: arc is omitted
  let rx = Math.abs(rxIn);
  let ry = Math.abs(ryIn);
  if (rx === 0 || ry === 0) return [lineToCubic(p1, p2)]; // zero radius: straight line

  const phi = (rotationDeg * Math.PI) / 180;
  const cos = Math.cos(phi);
  const sin = Math.sin(phi);

  // Step 1: move to a frame centred on the chord midpoint and aligned with the ellipse axes.
  const dx = (p1.x - p2.x) / 2;
  const dy = (p1.y - p2.y) / 2;
  const x1p = cos * dx + sin * dy;
  const y1p = -sin * dx + cos * dy;

  // Radii too small to span the endpoints are scaled up uniformly.
  const lambda = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry);
  if (lambda > 1) {
    const s = Math.sqrt(lambda);
    rx *= s;
    ry *= s;
  }

  // Step 2: centre in the transformed frame.
  const rx2 = rx * rx, ry2 = ry * ry;
  const num = rx2 * ry2 - rx2 * y1p * y1p - ry2 * x1p * x1p;
  const den = rx2 * y1p * y1p + ry2 * x1p * x1p;
  const sign = largeArc === sweep ? -1 : 1;
  const coef = sign * Math.sqrt(Math.max(0, num / den));
  const cxp = (coef * rx * y1p) / ry;
  const cyp = (-coef * ry * x1p) / rx;

  // Step 3: centre in user space.
  const cx = cos * cxp - sin * cyp + (p1.x + p2.x) / 2;
  const cy = sin * cxp + cos * cyp + (p1.y + p2.y) / 2;

  // Step 4: start angle and sweep extent.
  const ux = (x1p - cxp) / rx, uy = (y1p - cyp) / ry;
  const vx = (-x1p - cxp) / rx, vy = (-y1p - cyp) / ry;
  const theta1 = vecAngle(1, 0, ux, uy);
  let delta = vecAngle(ux, uy, vx, vy);
  if (!sweep && delta > 0) delta -= 2 * Math.PI;
  else if (sweep && delta < 0) delta += 2 * Math.PI;

  // Split into pieces of at most 90°; for each, the classic k = 4/3·tan(θ/4)
  // handle length gives a cubic within ~0.03% of a true circular arc.
  const n = Math.max(1, Math.ceil(Math.abs(delta) / (Math.PI / 2) - 1e-9));
  const step = delta / n;
  const k = (4 / 3) * Math.tan(step / 4);

  // Map a point on the unit circle back to the rotated, scaled ellipse.
  const map = (ux: number, uy: number): Point =>
    pt(cx + rx * cos * ux - ry * sin * uy, cy + rx * sin * ux + ry * cos * uy);

  const out: Cubic[] = [];
  for (let i = 0; i < n; i++) {
    const a = theta1 + i * step;
    const b = a + step;
    const ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
    out.push([
      i === 0 ? p1 : map(ca, sa),
      map(ca - k * sa, sa + k * ca),
      map(cb + k * sb, sb - k * cb),
      i === n - 1 ? p2 : map(cb, sb), // pin exact endpoints to avoid drift
    ]);
  }
  // Keep the chain continuous: each piece starts where the previous ended.
  for (let i = 1; i < out.length; i++) out[i]![0] = out[i - 1]![3];
  return out;
}
