import { describe, it, expect } from 'vitest';
import {
  dayIndex, puzzleNumber, answerForDay, answerForDate, shuffle, mulberry32,
  msUntilNextPuzzle, formatCountdown,
} from '../src/lib/daily.js';
import { ANSWERS, VALID_GUESSES, isValidWord } from '../src/lib/words.js';
import {
  emptyStats, recordResult, displayStreak, winPercent,
  loadStats, saveStats, loadGame, saveGame,
} from '../src/lib/stats.js';
import { shareText } from '../src/lib/share.js';
import { createGame, play } from '../src/lib/game.js';

describe('word lists', () => {
  it('contains only five-letter lowercase words', () => {
    for (const w of VALID_GUESSES) expect(w).toMatch(/^[a-z]{5}$/);
  });
  it('includes every answer in the guess dictionary', () => {
    for (const w of ANSWERS) expect(isValidWord(w)).toBe(true);
    expect(isValidWord('CRANE')).toBe(true);
  });
  it('has no duplicate answers', () => {
    expect(new Set(ANSWERS).size).toBe(ANSWERS.length);
  });
});

describe('daily schedule', () => {
  it('counts days from the epoch using the local calendar date', () => {
    expect(dayIndex(new Date(2025, 0, 1, 0, 0))).toBe(0);
    expect(dayIndex(new Date(2025, 0, 1, 23, 59))).toBe(0);
    expect(dayIndex(new Date(2025, 0, 2, 0, 1))).toBe(1);
    expect(dayIndex(new Date(2026, 0, 1))).toBe(365);
    expect(puzzleNumber(new Date(2025, 0, 1))).toBe(1);
  });

  it('is not thrown off by daylight-saving transitions', () => {
    // US DST starts 2025-03-09 and ends 2025-11-02; consecutive days must differ by 1.
    for (const [m, d] of [[2, 8], [2, 9], [10, 1], [10, 2]]) {
      expect(dayIndex(new Date(2025, m, d + 1, 12)) - dayIndex(new Date(2025, m, d, 12))).toBe(1);
    }
  });

  it('gives everyone the same answer on the same day', () => {
    expect(answerForDate(new Date(2026, 5, 1, 8))).toBe(answerForDate(new Date(2026, 5, 1, 22)));
  });

  it('uses every answer exactly once per cycle', () => {
    const cycle = ANSWERS.map((_, i) => answerForDay(i));
    expect(new Set(cycle).size).toBe(ANSWERS.length);
    expect(answerForDay(ANSWERS.length)).toBe(answerForDay(0));
    expect(answerForDay(-1)).toBe(answerForDay(ANSWERS.length - 1));
  });

  it('does not simply follow the source order', () => {
    const first = ANSWERS.slice(0, 10);
    const sched = first.map((_, i) => answerForDay(i));
    expect(sched).not.toEqual(first);
  });

  it('shuffle is a deterministic permutation', () => {
    const items = [1, 2, 3, 4, 5, 6, 7, 8];
    const a = shuffle(items, mulberry32(42));
    const b = shuffle(items, mulberry32(42));
    expect(a).toEqual(b);
    expect([...a].sort()).toEqual(items);
    expect(items).toEqual([1, 2, 3, 4, 5, 6, 7, 8]); // input untouched
  });

  it('computes the countdown to midnight', () => {
    expect(msUntilNextPuzzle(new Date(2025, 5, 1, 23, 0, 0))).toBe(3_600_000);
    expect(formatCountdown(3_723_000)).toBe('01:02:03');
    expect(formatCountdown(-5)).toBe('00:00:00');
  });
});

describe('stats', () => {
  it('records wins, distribution and streaks', () => {
    let s = emptyStats();
    s = recordResult(s, { day: 10, won: true, guesses: 3 });
    s = recordResult(s, { day: 11, won: true, guesses: 4 });
    expect(s).toMatchObject({ played: 2, wins: 2, currentStreak: 2, maxStreak: 2 });
    expect(s.distribution).toEqual([0, 0, 1, 1, 0, 0]);
  });

  it('resets the streak on a loss or a skipped day', () => {
    let s = emptyStats();
    s = recordResult(s, { day: 1, won: true, guesses: 2 });
    s = recordResult(s, { day: 2, won: true, guesses: 2 });
    s = recordResult(s, { day: 3, won: false, guesses: 6 });
    expect(s.currentStreak).toBe(0);
    expect(s.maxStreak).toBe(2);
    s = recordResult(s, { day: 4, won: true, guesses: 5 });
    s = recordResult(s, { day: 6, won: true, guesses: 5 }); // skipped day 5
    expect(s.currentStreak).toBe(1);
    expect(winPercent(s)).toBe(80);
  });

  it('ignores a second result for the same day', () => {
    const s = recordResult(emptyStats(), { day: 1, won: true, guesses: 1 });
    expect(recordResult(s, { day: 1, won: true, guesses: 1 })).toBe(s);
  });

  it('shows a stale streak as zero', () => {
    const s = recordResult(emptyStats(), { day: 1, won: true, guesses: 1 });
    expect(displayStreak(s, 2)).toBe(1);
    expect(displayStreak(s, 3)).toBe(0);
  });

  it('round-trips through storage and survives bad data', () => {
    const mem = new Map();
    const storage = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
    const s = recordResult(emptyStats(), { day: 1, won: true, guesses: 4 });
    saveStats(storage, s);
    expect(loadStats(storage)).toEqual(s);

    mem.set('wordle-clone:stats', '{not json');
    expect(loadStats(storage)).toEqual(emptyStats());

    const broken = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); } };
    expect(loadStats(broken)).toEqual(emptyStats());
    expect(() => saveStats(broken, s)).not.toThrow();
  });

  it('restores an in-progress game only for the same day', () => {
    const mem = new Map();
    const storage = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
    const g = play(createGame('crane'), ['react']);
    saveGame(storage, 7, g);
    expect(loadGame(storage, 7)).toEqual(g);
    expect(loadGame(storage, 8)).toBeNull();
  });
});

describe('shareText', () => {
  it('renders the emoji grid without revealing letters', () => {
    const g = play(createGame('crane'), ['moist', 'react', 'crane']);
    const text = shareText(g, 42);
    expect(text).toBe('Wordle Clone 42 3/6\n\n⬛⬛⬛⬛⬛\n🟨🟨🟩🟨⬛\n🟩🟩🟩🟩🟩');
    expect(text).not.toMatch(/crane/i);
  });

  it('marks losses with X, hard mode with *, and supports palettes', () => {
    const g = play(createGame('crane', { hardMode: true }),
      ['moist', 'howdy', 'fuzzy', 'jolly', 'buddy', 'hobby']);
    const text = shareText(g, 7, { highContrast: true, darkMode: false });
    expect(text.split('\n')[0]).toBe('Wordle Clone 7 X/6*');
    expect(text).toContain('⬜');
    expect(shareText(play(createGame('crane'), ['crane']), 1, { highContrast: true })).toContain('🟧');
  });
});
