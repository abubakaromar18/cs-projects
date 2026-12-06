import { describe, it, expect } from 'vitest';
import { evaluateGuess, isWin, keyboardStatus } from '../src/lib/evaluate.js';

// Compact notation: G = correct, Y = present, . = absent
const code = (marks) =>
  marks.map((m) => ({ correct: 'G', present: 'Y', absent: '.' })[m]).join('');
const score = (guess, answer) => code(evaluateGuess(guess, answer));

describe('evaluateGuess', () => {
  it('scores an exact match as all green', () => {
    expect(score('crane', 'crane')).toBe('GGGGG');
  });

  it('scores no shared letters as all grey', () => {
    expect(score('moist', 'crane')).toBe('.....');
  });

  it('marks letters in the wrong position as present', () => {
    expect(score('react', 'crane')).toBe('YYGY.');
  });

  // Each case below exercises the duplicate-letter logic.
  it.each([
    // Only one L in "world": first L yellow, second grey.
    ['llama', 'world', 'Y....'],
    // The only E in "spent" is matched green at index 2, so E's at 1 and 4 are grey.
    ['geese', 'spent', '..GY.'],
    // Two L's in the answer → both guessed L's can be yellow.
    ['hello', 'llama', '..YY.'],
    // One E in "abide": the first E takes it, the second is grey.
    ['speed', 'abide', '..Y.Y'],
    // Answer has two E's: one green, one available for a yellow.
    ['allee', 'eagle', 'YY.YG'],
  ])('duplicates: %s vs %s → %s', (guess, answer, expected) => {
    expect(score(guess, answer)).toBe(expected);
  });

  it('is case-insensitive', () => {
    expect(score('CRANE', 'crane')).toBe('GGGGG');
  });

  it('rejects mismatched lengths', () => {
    expect(() => evaluateGuess('cat', 'crane')).toThrow();
  });

  it('never marks more of a letter than the answer contains', () => {
    // Property check over many pairs: (#G + #Y) for letter x ≤ count of x in answer.
    const words = ['eerie', 'geese', 'llama', 'hello', 'sassy', 'abbey', 'crane', 'mamma'];
    for (const g of words) {
      for (const a of words) {
        const marks = evaluateGuess(g, a);
        for (const letter of new Set(g)) {
          const hits = [...g].filter((c, i) => c === letter && marks[i] !== 'absent').length;
          const inAnswer = [...a].filter((c) => c === letter).length;
          expect(hits).toBe(Math.min(inAnswer, [...g].filter((c) => c === letter).length));
        }
      }
    }
  });
});

describe('isWin', () => {
  it('detects all-green rows', () => {
    expect(isWin(evaluateGuess('crane', 'crane'))).toBe(true);
    expect(isWin(evaluateGuess('crate', 'crane'))).toBe(false);
    expect(isWin([])).toBe(false);
  });
});

describe('keyboardStatus', () => {
  it('keeps the best status seen for each letter', () => {
    const rows = ['react', 'trace', 'crane'].map((w) => ({ word: w, marks: evaluateGuess(w, 'crane') }));
    const s = keyboardStatus(rows);
    expect(s.r).toBe('correct');
    expect(s.c).toBe('correct');
    expect(s.t).toBe('absent');
  });

  it('never downgrades a green to yellow', () => {
    const rows = [
      { word: 'crane', marks: ['correct', 'absent', 'absent', 'absent', 'absent'] },
      { word: 'scald', marks: ['absent', 'present', 'absent', 'absent', 'absent'] },
    ];
    expect(keyboardStatus(rows).c).toBe('correct');
  });
});
