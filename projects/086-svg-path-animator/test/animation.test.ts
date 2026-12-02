import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { Animator, type Scheduler, timelineState } from "../src/animator.js";
import { EASINGS, cubicBezier, linear, parseEasing } from "../src/easing.js";
import { PathSampler, drawOnStyle } from "../src/measure.js";
import { toCubics } from "../src/normalize.js";
import { PRESETS } from "../src/presets.js";

const near = (a: number, b: number, eps = 1e-6) =>
  assert.ok(Math.abs(a - b) <= eps, `expected ${a} ≈ ${b} (±${eps})`);

/** Manual clock: frames only run when the test calls advance(). */
class FakeScheduler implements Scheduler {
  time = 0;
  private queue = new Map<number, (t: number) => void>();
  private nextId = 1;
  now() {
    return this.time;
  }
  request(cb: (t: number) => void) {
    const id = this.nextId++;
    this.queue.set(id, cb);
    return id;
  }
  cancel(id: number) {
    this.queue.delete(id);
  }
  advance(ms: number) {
    this.time += ms;
    const cbs = [...this.queue.values()];
    this.queue.clear();
    for (const cb of cbs) cb(this.time);
  }
  get pending() {
    return this.queue.size;
  }
}

describe("easing", () => {
  test("all named easings start at 0 and end at 1", () => {
    for (const [name, f] of Object.entries(EASINGS)) {
      near(f(0), 0, 1e-9);
      near(f(1), 1, 1e-9);
      assert.ok(Number.isFinite(f(0.37)), name);
    }
  });

  test("cubicBezier(0,0,1,1) is linear and CSS 'ease' matches reference values", () => {
    const lin = cubicBezier(0, 0, 1, 1);
    for (const t of [0.1, 0.33, 0.5, 0.9]) near(lin(t), t, 1e-5);
    const ease = cubicBezier(0.25, 0.1, 0.25, 1);
    near(ease(0.5), 0.8024, 1e-3); // well-known value of CSS ease at 50%
  });

  test("cubicBezier rejects x outside [0,1]", () => {
    assert.throws(() => cubicBezier(-0.1, 0, 1, 1), RangeError);
  });

  test("easeOutBack overshoots", () => {
    assert.ok(Math.max(...[0.6, 0.7, 0.8, 0.9].map(EASINGS.easeOutBack!)) > 1);
  });

  test("parseEasing handles names and cubic-bezier()", () => {
    assert.equal(parseEasing("linear"), linear);
    near(parseEasing("cubic-bezier(0, 0, 1, 1)")(0.4), 0.4, 1e-5);
    assert.throws(() => parseEasing("wobbly"), /Unknown easing/);
  });
});

describe("timelineState", () => {
  test("single iteration", () => {
    assert.deepEqual(timelineState(0, { duration: 100 }), { progress: 0, iteration: 0, done: false });
    assert.deepEqual(timelineState(25, { duration: 100 }), { progress: 0.25, iteration: 0, done: false });
    assert.deepEqual(timelineState(100, { duration: 100 }), { progress: 1, iteration: 0, done: true });
    assert.deepEqual(timelineState(500, { duration: 100 }), { progress: 1, iteration: 0, done: true });
  });

  test("alternate direction ping-pongs", () => {
    const o = { duration: 100, iterations: Infinity, direction: "alternate" as const };
    near(timelineState(30, o).progress, 0.3);
    near(timelineState(130, o).progress, 0.7);
    near(timelineState(230, o).progress, 0.3);
    assert.equal(timelineState(1e9, o).done, false);
  });

  test("reverse and finite iteration counts", () => {
    near(timelineState(20, { duration: 100, direction: "reverse" }).progress, 0.8);
    const s = timelineState(300, { duration: 100, iterations: 3, direction: "alternate" });
    assert.deepEqual(s, { progress: 1, iteration: 2, done: true }); // iteration 2 is forward
  });
});

describe("Animator", () => {
  test("plays to completion and calls onComplete once", () => {
    const sched = new FakeScheduler();
    const seen: number[] = [];
    let completed = 0;
    const a = new Animator({
      duration: 100,
      scheduler: sched,
      onUpdate: (p) => seen.push(p),
      onComplete: () => completed++,
    });
    a.play();
    sched.advance(50);
    sched.advance(60);
    assert.deepEqual(seen, [0.5, 1]);
    assert.equal(completed, 1);
    assert.equal(a.playing, false);
    assert.equal(sched.pending, 0);
  });

  test("pause freezes time and resume continues from the same spot", () => {
    const sched = new FakeScheduler();
    const seen: number[] = [];
    const a = new Animator({ duration: 100, scheduler: sched, onUpdate: (p) => seen.push(p) });
    a.play();
    sched.advance(40);
    a.pause();
    sched.advance(1000); // no frames while paused
    a.play();
    sched.advance(10);
    assert.deepEqual(seen, [0.4, 0.5]);
  });

  test("easing is applied and seek renders immediately", () => {
    const sched = new FakeScheduler();
    let last = -1;
    const a = new Animator({
      duration: 100,
      easing: (t) => t * t,
      scheduler: sched,
      onUpdate: (p) => (last = p),
    });
    a.seek(0.5);
    near(last, 0.25);
  });

  test("configure keeps the relative position when duration changes", () => {
    const sched = new FakeScheduler();
    let last = -1;
    const a = new Animator({ duration: 100, scheduler: sched, onUpdate: (p) => (last = p) });
    a.seek(0.5);
    a.configure({ duration: 1000 });
    a.play();
    sched.advance(100);
    near(last, 0.6);
  });

  test("play after finishing restarts from the beginning", () => {
    const sched = new FakeScheduler();
    let last = -1;
    const a = new Animator({ duration: 100, scheduler: sched, onUpdate: (p) => (last = p) });
    a.play();
    sched.advance(200);
    a.play();
    sched.advance(10);
    near(last, 0.1);
  });
});

describe("PathSampler", () => {
  test("a straight line has exact length and constant direction", () => {
    const s = new PathSampler(toCubics("M0 0 L30 40"));
    near(s.totalLength, 50, 1e-9);
    const p = s.pointAt(0.5);
    near(p.x, 15, 1e-6);
    near(p.y, 20, 1e-6);
    near(p.angle, (Math.atan2(40, 30) * 180) / Math.PI, 1e-6);
  });

  test("circle circumference ≈ 2πr", () => {
    const s = new PathSampler(toCubics(PRESETS.circle!));
    near(s.totalLength, 2 * Math.PI * 70, 0.2);
  });

  test("points at length are evenly spaced along a curve", () => {
    const s = new PathSampler(toCubics(PRESETS.circle!));
    const step = s.totalLength / 40;
    for (let i = 0; i < 40; i++) {
      const a = s.pointAtLength(i * step);
      const b = s.pointAtLength((i + 1) * step);
      near(Math.hypot(b.x - a.x, b.y - a.y), step, 0.05);
    }
  });

  test("lengths are clamped", () => {
    const s = new PathSampler(toCubics("M0 0 H10"));
    assert.deepEqual([s.pointAtLength(-5).x, s.pointAtLength(99).x], [0, 10]);
  });

  test("square perimeter crosses segment boundaries correctly", () => {
    const s = new PathSampler(toCubics(PRESETS.square!));
    near(s.totalLength, 480, 1e-6);
    const corner = s.pointAtLength(120);
    near(corner.x, 160, 1e-6);
    near(corner.y, 40, 1e-6);
    const down = s.pointAtLength(180);
    near(down.x, 160, 1e-6);
    near(down.y, 100, 1e-6);
    near(down.angle, 90, 1e-6);
  });

  test("drawOnStyle reveals the right fraction", () => {
    assert.deepEqual(drawOnStyle(200, 0.25), { dasharray: "200 200", dashoffset: 150 });
    assert.equal(drawOnStyle(200, 2).dashoffset, 0);
  });
});
