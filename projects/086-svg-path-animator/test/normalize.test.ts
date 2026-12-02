import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { arcToCubics, toCubics } from "../src/normalize.js";
import { type Point, cubicLength, evalCubic, splitCubic } from "../src/geometry.js";

const near = (a: number, b: number, eps = 1e-6) =>
  assert.ok(Math.abs(a - b) <= eps, `expected ${a} ≈ ${b} (±${eps})`);
const nearPt = (p: Point, q: Point, eps = 1e-6) => {
  near(p.x, q.x, eps);
  near(p.y, q.y, eps);
};

describe("normalize", () => {
  test("relative commands resolve against the current point", () => {
    const [sub] = toCubics("m10 10 l10 0 v10 h-10 z");
    assert.ok(sub);
    assert.equal(sub.closed, true);
    const ends = sub.segments.map((s) => s[3]);
    assert.deepEqual(ends, [
      { x: 20, y: 10 },
      { x: 20, y: 20 },
      { x: 10, y: 20 },
      { x: 10, y: 10 }, // Z added an explicit closing line
    ]);
  });

  test("Z does not add a zero-length segment when already at the start", () => {
    const [sub] = toCubics("M0 0 L10 0 L0 0 Z");
    assert.equal(sub!.segments.length, 2);
  });

  test("segments chain continuously", () => {
    const [sub] = toCubics("M0 0 C10 0 20 10 20 20 S30 40 40 40 Q50 20 60 40 T80 40");
    for (let i = 1; i < sub!.segments.length; i++) assert.deepEqual(sub!.segments[i]![0], sub!.segments[i - 1]![3]);
  });

  test("S reflects the previous cubic's second control point", () => {
    const [sub] = toCubics("M0 0 C0 10 10 10 10 0 S20 -10 20 0");
    nearPt(sub!.segments[1]![1], { x: 10, y: -10 });
  });

  test("S without a preceding C uses the current point as first control", () => {
    const [sub] = toCubics("M5 5 S20 20 30 5");
    nearPt(sub!.segments[0]![1], { x: 5, y: 5 });
  });

  test("Q is degree-elevated exactly (midpoint matches the quadratic)", () => {
    const [sub] = toCubics("M0 0 Q50 100 100 0");
    // Quadratic midpoint: 0.25·p0 + 0.5·q + 0.25·p1 = (50, 50).
    nearPt(evalCubic(sub!.segments[0]!, 0.5), { x: 50, y: 50 });
  });

  test("T reflects the previous quadratic control point", () => {
    const [a] = toCubics("M0 0 Q10 10 20 0 T40 0");
    const [b] = toCubics("M0 0 Q10 10 20 0 Q30 -10 40 0");
    assert.deepEqual(a, b);
  });

  test("multiple subpaths are kept separate; lone movetos are dropped", () => {
    const subs = toCubics("M0 0 L1 1 M5 5 M10 10 L11 11 Z");
    assert.equal(subs.length, 2);
    assert.equal(subs[0]!.closed, false);
    assert.equal(subs[1]!.closed, true);
  });
});

describe("arcToCubics", () => {
  test("a semicircle lies on the circle and ends exactly at the endpoint", () => {
    const cubics = arcToCubics({ x: 0, y: 0 }, { x: 100, y: 0 }, 50, 50, 0, false, true);
    assert.equal(cubics.length, 2); // 180° → two 90° pieces
    nearPt(cubics.at(-1)![3], { x: 100, y: 0 }, 0);
    for (const c of cubics) {
      for (const t of [0.25, 0.5, 0.75]) {
        const p = evalCubic(c, t);
        near(Math.hypot(p.x - 50, p.y), 50, 0.05); // within 0.1% of the radius
      }
    }
    // Sweep flag 1 goes clockwise on screen (y down), so the arc dips through y = -50.
    nearPt(cubics[0]![3], { x: 50, y: -50 }, 1e-9);
  });

  test("sweep flag 0 takes the other side", () => {
    const cubics = arcToCubics({ x: 0, y: 0 }, { x: 100, y: 0 }, 50, 50, 0, false, false);
    nearPt(cubics[0]![3], { x: 50, y: 50 }, 1e-9);
  });

  test("radii too small are scaled up so the arc still reaches the endpoint", () => {
    const cubics = arcToCubics({ x: 0, y: 0 }, { x: 100, y: 0 }, 1, 1, 0, false, true);
    nearPt(cubics[0]![3], { x: 50, y: -50 }, 1e-9);
  });

  test("large-arc flag picks the long way round", () => {
    const small = arcToCubics({ x: 0, y: 0 }, { x: 50, y: 50 }, 50, 50, 0, false, true);
    const large = arcToCubics({ x: 0, y: 0 }, { x: 50, y: 50 }, 50, 50, 0, true, true);
    const len = (cs: typeof small) => cs.reduce((s, c) => s + cubicLength(c), 0);
    near(len(small), (Math.PI / 2) * 50, 0.05);
    near(len(large), ((3 * Math.PI) / 2) * 50, 0.1);
  });

  test("zero radius degrades to a line; identical endpoints to nothing", () => {
    assert.equal(arcToCubics({ x: 0, y: 0 }, { x: 10, y: 0 }, 0, 5, 0, false, true).length, 1);
    assert.equal(arcToCubics({ x: 3, y: 3 }, { x: 3, y: 3 }, 5, 5, 0, false, true).length, 0);
  });

  test("rotated ellipse: pinned endpoints and a continuous chain", () => {
    const rx = 60, ry = 30, rot = 30;
    const cubics = arcToCubics({ x: 0, y: 0 }, { x: 80, y: 40 }, rx, ry, rot, true, false);
    // Radii get scaled up here (the chord is too long), and the large arc spans > 90°.
    assert.ok(cubics.length >= 2);
    nearPt(cubics[0]![0], { x: 0, y: 0 }, 0);
    nearPt(cubics.at(-1)![3], { x: 80, y: 40 }, 0);
    for (let i = 1; i < cubics.length; i++) assert.deepEqual(cubics[i]![0], cubics[i - 1]![3]);
  });
});

describe("geometry", () => {
  test("de Casteljau split preserves the curve", () => {
    const c: [Point, Point, Point, Point] = [{ x: 0, y: 0 }, { x: 10, y: 40 }, { x: 60, y: -20 }, { x: 80, y: 30 }];
    const [l, r] = splitCubic(c, 0.3);
    nearPt(evalCubic(l, 1), evalCubic(c, 0.3));
    nearPt(evalCubic(l, 0.5), evalCubic(c, 0.15));
    nearPt(evalCubic(r, 0.5), evalCubic(c, 0.65));
  });
});
