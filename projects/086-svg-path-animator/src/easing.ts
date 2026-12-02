/**
 * Easing functions map linear time progress (0..1) to animated progress.
 * Most are closed-form polynomials; `cubicBezier` matches CSS's
 * `cubic-bezier(x1, y1, x2, y2)` and needs a numeric inverse.
 */

export type Easing = (t: number) => number;

export const linear: Easing = (t) => t;
export const easeInQuad: Easing = (t) => t * t;
export const easeOutQuad: Easing = (t) => t * (2 - t);
export const easeInOutQuad: Easing = (t) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);
export const easeInOutCubic: Easing = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

/** Overshoots slightly past the end and settles back. */
export const easeOutBack: Easing = (t) => {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2;
};

/** Damped sine wobble around the end value. */
export const easeOutElastic: Easing = (t) => {
  if (t === 0 || t === 1) return t;
  const c4 = (2 * Math.PI) / 3;
  return 2 ** (-10 * t) * Math.sin((t * 10 - 0.75) * c4) + 1;
};

/** Piecewise parabolas, like a ball bouncing to rest. */
export const easeOutBounce: Easing = (t) => {
  const n1 = 7.5625, d1 = 2.75;
  if (t < 1 / d1) return n1 * t * t;
  if (t < 2 / d1) return n1 * (t -= 1.5 / d1) * t + 0.75;
  if (t < 2.5 / d1) return n1 * (t -= 2.25 / d1) * t + 0.9375;
  return n1 * (t -= 2.625 / d1) * t + 0.984375;
};

/**
 * CSS-style cubic Bézier timing function through (0,0), (x1,y1), (x2,y2), (1,1).
 *
 * Time is the curve's x coordinate, so for a given t we must find the curve
 * parameter u with x(u) = t, then return y(u). x(u) is monotonic when
 * x1, x2 ∈ [0, 1], so Newton's method (fast) with a bisection fallback (safe)
 * always converges.
 */
export function cubicBezier(x1: number, y1: number, x2: number, y2: number): Easing {
  if (x1 < 0 || x1 > 1 || x2 < 0 || x2 > 1) throw new RangeError("cubicBezier x values must be in [0, 1]");
  // Polynomial coefficients for B(u) = ((a·u + b)·u + c)·u.
  const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
  const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
  const sampleX = (u: number) => ((ax * u + bx) * u + cx) * u;
  const sampleY = (u: number) => ((ay * u + by) * u + cy) * u;
  const slopeX = (u: number) => (3 * ax * u + 2 * bx) * u + cx;

  const solveU = (x: number): number => {
    let u = x;
    for (let i = 0; i < 8; i++) {
      const err = sampleX(u) - x;
      if (Math.abs(err) < 1e-7) return u;
      const d = slopeX(u);
      if (Math.abs(d) < 1e-6) break;
      u -= err / d;
    }
    let lo = 0, hi = 1;
    u = x;
    while (hi - lo > 1e-7) {
      if (sampleX(u) < x) lo = u;
      else hi = u;
      u = (lo + hi) / 2;
    }
    return u;
  };

  return (t) => (t <= 0 ? 0 : t >= 1 ? 1 : sampleY(solveU(t)));
}

/** The named easings offered in the UI. "ease" is CSS's default curve. */
export const EASINGS: Record<string, Easing> = {
  linear,
  ease: cubicBezier(0.25, 0.1, 0.25, 1),
  easeInQuad,
  easeOutQuad,
  easeInOutQuad,
  easeInOutCubic,
  easeOutBack,
  easeOutElastic,
  easeOutBounce,
};

/** Look up a named easing or parse `cubic-bezier(a, b, c, d)`. */
export function parseEasing(spec: string): Easing {
  const named = EASINGS[spec.trim()];
  if (named) return named;
  const m = /^cubic-bezier\(\s*([^)]+)\)$/i.exec(spec.trim());
  if (m) {
    const nums = m[1]!.split(",").map((s) => Number(s.trim()));
    if (nums.length === 4 && nums.every(Number.isFinite)) {
      const [a, b, c, d] = nums as [number, number, number, number];
      return cubicBezier(a, b, c, d);
    }
  }
  throw new Error(`Unknown easing "${spec}"`);
}
