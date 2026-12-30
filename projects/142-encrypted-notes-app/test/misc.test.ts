import { test } from "node:test";
import assert from "node:assert/strict";
import { estimateStrength } from "../src/core/strength.js";
import { IdleTimer, type Scheduler } from "../src/core/autolock.js";

test("common and short passwords score very weak", () => {
  for (const pw of ["password", "Password1!", "123456", "qwerty"]) {
    assert.equal(estimateStrength(pw).score, 0, pw);
  }
  assert.equal(estimateStrength("").bits, 0);
});

test("sequences and repeats are penalised", () => {
  const seq = estimateStrength("abcdefghijkl");
  const rnd = estimateStrength("qmzrtxbplwvk");
  assert.ok(seq.bits < rnd.bits);
  assert.ok(seq.warnings.some((w) => /sequences/.test(w)));
  assert.ok(estimateStrength("aaaaaaaaaaaa").bits < rnd.bits);
});

test("long mixed passphrases score strong", () => {
  const r = estimateStrength("Tangerine-Orbit-42-Quietly!");
  assert.ok(r.score >= 3, `${r.bits} bits`);
  assert.ok(estimateStrength("x7#Kq9!vLm2@Rp").score >= 3);
});

class FakeScheduler implements Scheduler {
  now = 0;
  private tasks = new Map<number, { at: number; fn: () => void }>();
  private next = 1;
  setTimeout(fn: () => void, ms: number): unknown {
    const id = this.next++;
    this.tasks.set(id, { at: this.now + ms, fn });
    return id;
  }
  clearTimeout(handle: unknown): void {
    this.tasks.delete(handle as number);
  }
  advance(ms: number): void {
    this.now += ms;
    for (const [id, t] of [...this.tasks]) {
      if (t.at <= this.now) {
        this.tasks.delete(id);
        t.fn();
      }
    }
  }
  get pending(): number {
    return this.tasks.size;
  }
}

test("IdleTimer fires after inactivity and touch() postpones it", () => {
  const s = new FakeScheduler();
  let fired = 0;
  const t = new IdleTimer(1000, () => fired++, s);
  t.touch(); // not running: no-op
  assert.equal(s.pending, 0);
  t.start();
  s.advance(900);
  t.touch();
  s.advance(900);
  assert.equal(fired, 0);
  s.advance(100);
  assert.equal(fired, 1);
  assert.equal(t.running, false);
  assert.equal(s.pending, 0);
});

test("IdleTimer.stop cancels the countdown", () => {
  const s = new FakeScheduler();
  let fired = 0;
  const t = new IdleTimer(500, () => fired++, s);
  t.start();
  t.stop();
  s.advance(10_000);
  assert.equal(fired, 0);
  assert.throws(() => new IdleTimer(0, () => {}, s), RangeError);
});
