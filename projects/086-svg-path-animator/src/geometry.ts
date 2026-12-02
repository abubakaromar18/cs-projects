/**
 * Small vector and cubic Bézier toolkit.
 *
 * Every path is normalised to a list of *cubic* Bézier segments, because a
 * cubic can represent lines, quadratics and (approximately) arcs exactly or
 * nearly so, and two lists of cubics can be interpolated point-by-point.
 */

export interface Point {
  x: number;
  y: number;
}

/** A cubic Bézier: start, control 1, control 2, end. */
export type Cubic = [Point, Point, Point, Point];

export const pt = (x: number, y: number): Point => ({ x, y });

export const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;

export const lerpPoint = (a: Point, b: Point, t: number): Point => pt(lerp(a.x, b.x, t), lerp(a.y, b.y, t));

export const dist = (a: Point, b: Point): number => Math.hypot(b.x - a.x, b.y - a.y);

export const dist2 = (a: Point, b: Point): number => (b.x - a.x) ** 2 + (b.y - a.y) ** 2;

/** A straight line written as a cubic: controls at 1/3 and 2/3 keep the parametrisation uniform. */
export function lineToCubic(a: Point, b: Point): Cubic {
  return [a, lerpPoint(a, b, 1 / 3), lerpPoint(a, b, 2 / 3), b];
}

/** Degree elevation: a quadratic (p0, q, p1) is exactly the cubic with controls 2/3 of the way to q. */
export function quadToCubic(p0: Point, q: Point, p1: Point): Cubic {
  return [p0, lerpPoint(p0, q, 2 / 3), lerpPoint(p1, q, 2 / 3), p1];
}

/** Evaluate a cubic at t using the Bernstein form. */
export function evalCubic([p0, p1, p2, p3]: Cubic, t: number): Point {
  const mt = 1 - t;
  const a = mt * mt * mt;
  const b = 3 * mt * mt * t;
  const c = 3 * mt * t * t;
  const d = t * t * t;
  return pt(a * p0.x + b * p1.x + c * p2.x + d * p3.x, a * p0.y + b * p1.y + c * p2.y + d * p3.y);
}

/** First derivative, used for tangent direction when following a path. */
export function derivCubic([p0, p1, p2, p3]: Cubic, t: number): Point {
  const mt = 1 - t;
  const a = 3 * mt * mt;
  const b = 6 * mt * t;
  const c = 3 * t * t;
  return pt(
    a * (p1.x - p0.x) + b * (p2.x - p1.x) + c * (p3.x - p2.x),
    a * (p1.y - p0.y) + b * (p2.y - p1.y) + c * (p3.y - p2.y),
  );
}

/**
 * De Casteljau subdivision: split a cubic at t into two cubics that together
 * trace exactly the same curve. This is how we add segments without changing shape.
 */
export function splitCubic(c: Cubic, t: number): [Cubic, Cubic] {
  const [p0, p1, p2, p3] = c;
  const a = lerpPoint(p0, p1, t);
  const b = lerpPoint(p1, p2, t);
  const d = lerpPoint(p2, p3, t);
  const ab = lerpPoint(a, b, t);
  const bd = lerpPoint(b, d, t);
  const mid = lerpPoint(ab, bd, t);
  return [
    [p0, a, ab, mid],
    [mid, bd, d, p3],
  ];
}

/** Cheap length estimate: average of chord length and control-polygon length. Good enough for ranking. */
export function approxCubicLength([p0, p1, p2, p3]: Cubic): number {
  const chord = dist(p0, p3);
  const poly = dist(p0, p1) + dist(p1, p2) + dist(p2, p3);
  return (chord + poly) / 2;
}

/** Accurate arc length by sampling the curve into `steps` straight pieces. */
export function cubicLength(c: Cubic, steps = 32): number {
  let len = 0;
  let prev = c[0];
  for (let i = 1; i <= steps; i++) {
    const p = evalCubic(c, i / steps);
    len += dist(prev, p);
    prev = p;
  }
  return len;
}

export function reverseCubic([p0, p1, p2, p3]: Cubic): Cubic {
  return [p3, p2, p1, p0];
}
