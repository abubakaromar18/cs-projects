// Daily puzzle selection.
//
// Everyone playing on the same calendar day must get the same word, with no
// server involved. We derive a "day number" from the player's local date
// and map it onto the answer list.
//
// Indexing the list directly (day % n) would walk the words in file order,
// which players could predict. Instead we apply a fixed pseudo-random
// permutation — a Fisher–Yates shuffle driven by a seeded PRNG — computed
// once. The schedule is deterministic and reproducible, yet unguessable
// from the source order, and every answer appears exactly once per cycle.

import { ANSWERS } from './words.js';

/** Day 1 of the puzzle calendar (local date). */
export const EPOCH = { year: 2025, month: 1, day: 1 };

const MS_PER_DAY = 86_400_000;
const SHUFFLE_SEED = 0x5eed_1e;

/**
 * mulberry32: a tiny, fast 32-bit PRNG. Good enough for shuffling a word
 * list; not for anything security-related.
 * @param {number} seed
 * @returns {() => number} function returning floats in [0, 1)
 */
export function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Return a shuffled copy of `items` (Fisher–Yates, O(n), unbiased given a
 * uniform RNG).
 * @template T
 * @param {readonly T[]} items
 * @param {() => number} rng
 * @returns {T[]}
 */
export function shuffle(items, rng) {
  const out = items.slice();
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

const SCHEDULE = Object.freeze(shuffle(ANSWERS, mulberry32(SHUFFLE_SEED)));

/**
 * Whole days between the epoch and `date`, using the *local* calendar date.
 * Both dates are converted to UTC midnight of their local Y-M-D so daylight
 * saving shifts (23- or 25-hour days) can't produce off-by-one errors.
 * @param {Date} date
 * @returns {number} 0 on the epoch day, negative before it
 */
export function dayIndex(date) {
  const today = Date.UTC(date.getFullYear(), date.getMonth(), date.getDate());
  const epoch = Date.UTC(EPOCH.year, EPOCH.month - 1, EPOCH.day);
  return Math.round((today - epoch) / MS_PER_DAY);
}

/** Puzzle number shown to players (1-based, like "Wordle 123"). */
export function puzzleNumber(date) {
  return dayIndex(date) + 1;
}

/**
 * The answer for a given day index. Wraps around once the list is
 * exhausted; negative indices are handled too.
 * @param {number} index
 */
export function answerForDay(index, schedule = SCHEDULE) {
  const n = schedule.length;
  return schedule[((index % n) + n) % n];
}

/** Convenience: today's answer for a Date. */
export function answerForDate(date) {
  return answerForDay(dayIndex(date));
}

/** Milliseconds until the next local midnight (for the countdown timer). */
export function msUntilNextPuzzle(now) {
  const next = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  return next.getTime() - now.getTime();
}

/** Format a duration as HH:MM:SS. */
export function formatCountdown(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return [h, m, s].map((v) => String(v).padStart(2, '0')).join(':');
}
