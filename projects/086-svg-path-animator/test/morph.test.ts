import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  bestAlignment,
  createMorph,
  makeCompatible,
  rotateSubpath,
  subdivideTo,
} from "../src/morph.js";
import { toCubics, type Subpath } from "../src/normalize.js";
import { PRESETS } from "../src/presets.js";
import { PathSampler } from "../src/measure.js";
import { formatNumber, toPathString } from "../src/serialize.js";
import { parsePath } from "../src/parser.js";

const shapeLength = (subs: Subpath[]) => new PathSampler(subs).totalLength;

describe("subdivideTo", () => {
  test("reaches the requested count without changing the shape", () => {
    const [sq] = toCubics(PRESETS.square!);
    const more = subdivideTo(sq!, 11);
    assert.equal(more.segments.length, 11);
    assert.ok(Math.abs(shapeLength([more]) - shapeLength([sq!])) < 1e-6);
    for (let i = 1; i < more.segments.length; i++) assert.deepEqual(more.segments[i]![0], more.segments[i - 1]![3]);
  });
});

describe("bestAlignment", () => {
  test("undoes a rotation of the same shape", () => {
    const [star] = toCubics(PRESETS.star!);
    const rotated = rotateSubpath(star!, 3);
    const aligned = bestAlignment(star!, rotated);
    assert.deepEqual(aligned.segments[0]![0], star!.segments[0]![0]);
  });

  test("undoes a reversal of the same shape", () => {
    const [sq] = toCubics("M0 0 H10 V10 H0 Z");
    const [rev] = toCubics("M0 0 V10 H10 V0 Z");
    const aligned = bestAlignment(sq!, rev!);
    for (let i = 0; i < 4; i++) assert.deepEqual(aligned.segments[i]![0], sq!.segments[i]![0]);
  });

  test("open paths are never rotated", () => {
    const [w] = toCubics(PRESETS.wave!);
    const aligned = bestAlignment(w!, w!, false);
    assert.equal(aligned, w);
  });
});

describe("makeCompatible / createMorph", () => {
  test("every preset pair becomes structurally identical", () => {
    const names = Object.keys(PRESETS);
    for (const a of names) {
      for (const b of names) {
        const [A, B] = makeCompatible(toCubics(PRESETS[a]!), toCubics(PRESETS[b]!));
        assert.equal(A.length, B.length, `${a}→${b} subpaths`);
        A.forEach((s, i) => assert.equal(s.segments.length, B[i]!.segments.length, `${a}→${b} segs`));
      }
    }
  });

  test("t=0 and t=1 reproduce the source and target shapes", () => {
    const m = createMorph(PRESETS.circle!, PRESETS.heart!, { precision: 6 });
    // Same perimeter as the originals (subdivision and rotation don't change geometry).
    assert.ok(Math.abs(shapeLength(m.shapeAt(0)) - shapeLength(toCubics(PRESETS.circle!))) < 1e-6);
    assert.ok(Math.abs(shapeLength(m.shapeAt(1)) - shapeLength(toCubics(PRESETS.heart!))) < 1e-6);
  });

  test("midpoint is a valid, re-parsable path", () => {
    const m = createMorph(PRESETS.square!, PRESETS.star!);
    const d = m.at(0.5);
    assert.match(d, /^M[-\d. ]+( C[-\d. ]+)+ Z$/);
    assert.doesNotThrow(() => parsePath(d));
  });

  test("interpolation is linear in control points", () => {
    const m = createMorph("M0 0 L10 0", "M0 10 L10 10");
    const mid = m.shapeAt(0.5)[0]!.segments[0]!;
    assert.deepEqual(mid[0], { x: 0, y: 5 });
    assert.deepEqual(mid[3], { x: 10, y: 5 });
  });

  test("extra subpaths grow out of a point at their counterpart's centre", () => {
    const m = createMorph(PRESETS.square!, PRESETS.rings!);
    assert.equal(m.from.length, 2);
    const ghost = m.from[1]!;
    const first = ghost.segments[0]![0];
    for (const s of ghost.segments) for (const p of s) assert.deepEqual(p, first);
    assert.ok(Math.abs(first.x - 100) < 1 && Math.abs(first.y - 100) < 1, "centre of inner ring");
  });

  test("rejects empty paths", () => {
    assert.throws(() => createMorph("", PRESETS.square!), /empty/);
  });
});

describe("serialize", () => {
  test("formatNumber trims and normalises -0", () => {
    assert.equal(formatNumber(12.5), "12.5");
    assert.equal(formatNumber(3.14159, 3), "3.142");
    assert.equal(formatNumber(-0.0001), "0");
    assert.equal(formatNumber(7), "7");
  });

  test("round-trips through the parser", () => {
    const subs = toCubics(PRESETS.blob!);
    const again = toCubics(toPathString(subs, 6));
    assert.equal(again.length, subs.length);
    assert.ok(Math.abs(shapeLength(again) - shapeLength(subs)) < 1e-3);
  });
});
