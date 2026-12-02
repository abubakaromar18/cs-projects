import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { PathParseError, parsePath } from "../src/parser.js";

describe("parsePath", () => {
  test("empty and whitespace-only strings give no commands", () => {
    assert.deepEqual(parsePath(""), []);
    assert.deepEqual(parsePath("  \n "), []);
  });

  test("basic absolute commands", () => {
    assert.deepEqual(parsePath("M10 20 L30 40 Z"), [
      { type: "M", args: [10, 20] },
      { type: "L", args: [30, 40] },
      { type: "Z", args: [] },
    ]);
  });

  test("compact number syntax: signs and second dots start new numbers", () => {
    assert.deepEqual(parsePath("M1-2.5.5,3")[0], { type: "M", args: [1, -2.5] });
    assert.deepEqual(parsePath("M1-2.5.5,3")[1], { type: "L", args: [0.5, 3] });
  });

  test("exponents", () => {
    assert.deepEqual(parsePath("M1e2 -1.5E-1")[0]!.args, [100, -0.15]);
  });

  test("implicit repetition; extra moveto pairs become lineto", () => {
    const cmds = parsePath("m0 0 10 10 20 20 c1 1 2 2 3 3 4 4 5 5 6 6");
    assert.deepEqual(
      cmds.map((c) => c.type),
      ["m", "l", "l", "c", "c"],
    );
  });

  test("arc flags may be packed without separators", () => {
    assert.deepEqual(parsePath("M0 0 a25 25 0 01 50 0")[1], { type: "a", args: [25, 25, 0, 0, 1, 50, 0] });
    assert.deepEqual(parsePath("M0 0 A5 5 30 1110 10")[1], { type: "A", args: [5, 5, 30, 1, 1, 10, 10] });
  });

  test("H and V take a single argument each", () => {
    assert.deepEqual(parsePath("M0 0H5 10V3"), [
      { type: "M", args: [0, 0] },
      { type: "H", args: [5] },
      { type: "H", args: [10] },
      { type: "V", args: [3] },
    ]);
  });

  test("errors: must start with moveto", () => {
    assert.throws(() => parsePath("L 1 2"), PathParseError);
  });

  test("errors: missing arguments and bad flags report a position", () => {
    assert.throws(() => parsePath("M 1"), /Expected a number.*index/);
    assert.throws(() => parsePath("M0 0 A1 1 0 2 0 5 5"), /arc flag/);
    assert.throws(() => parsePath("M0 0 X 1 2"), /Expected a number/);
  });
});
