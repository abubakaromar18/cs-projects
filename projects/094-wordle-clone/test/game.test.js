import { describe, it, expect } from 'vitest';
import {
  createGame, addLetter, removeLetter, submitGuess, setHardMode,
  hardModeViolation, play, MAX_GUESSES,
} from '../src/lib/game.js';
import { evaluateGuess } from '../src/lib/evaluate.js';

const type = (state, word) => [...word].reduce(addLetter, state);

describe('input handling', () => {
  it('adds and removes letters, capped at five', () => {
    let s = type(createGame('crane'), 'abcdefg');
    expect(s.current).toBe('abcde');
    s = removeLetter(s);
    expect(s.current).toBe('abcd');
  });

  it('ignores non-letters and lower-cases input', () => {
    const s = type(createGame('crane'), 'A1!b');
    expect(s.current).toBe('ab');
  });

  it('does not mutate the previous state', () => {
    const s0 = createGame('crane');
    const s1 = addLetter(s0, 'c');
    expect(s0.current).toBe('');
    expect(s1).not.toBe(s0);
  });
});

describe('submitGuess', () => {
  it('rejects short guesses', () => {
    const s = type(createGame('crane'), 'cra');
    const res = submitGuess(s);
    expect(res.error).toBe('Not enough letters');
    expect(res.state).toBe(s);
  });

  it('rejects words not in the dictionary', () => {
    expect(submitGuess(type(createGame('crane'), 'zzzzz')).error).toBe('Not in word list');
  });

  it('records the row and clears the input', () => {
    const { state, error } = submitGuess(type(createGame('crane'), 'react'));
    expect(error).toBeNull();
    expect(state.rows).toHaveLength(1);
    expect(state.rows[0].marks).toEqual(evaluateGuess('react', 'crane'));
    expect(state.current).toBe('');
    expect(state.status).toBe('playing');
  });

  it('wins on the correct word', () => {
    const s = play(createGame('crane'), ['react', 'crane']);
    expect(s.status).toBe('won');
    expect(s.rows).toHaveLength(2);
  });

  it('loses after six misses and then ignores input', () => {
    const s = play(createGame('crane'), ['moist', 'pluck', 'dying', 'hello', 'world', 'basic']);
    expect(s.rows).toHaveLength(MAX_GUESSES);
    expect(s.status).toBe('lost');
    expect(addLetter(s, 'a')).toBe(s);
  });
});

describe('hard mode', () => {
  it('requires greens to stay in place', () => {
    const rows = [{ word: 'trace', marks: evaluateGuess('trace', 'crane') }]; // . G G Y G
    expect(hardModeViolation('brine', rows)).toBe('3rd letter must be A');
  });

  it('requires yellows to be reused', () => {
    const rows = [{ word: 'trace', marks: evaluateGuess('trace', 'crane') }];
    expect(hardModeViolation('brake', rows)).toMatch(/must contain C/);
    expect(hardModeViolation('crane', rows)).toBeNull();
  });

  it('counts duplicate hints', () => {
    // Answer "eagle" scores "allee" as YY.YG → needs two E's, an A and an L.
    const rows = [{ word: 'allee', marks: evaluateGuess('allee', 'eagle') }];
    expect(hardModeViolation('glade', rows)).toMatch(/must contain E/);
    expect(hardModeViolation('eagle', rows)).toBeNull();
  });

  it('is enforced by submitGuess only when enabled', () => {
    const base = play(createGame('crane'), ['trace']);
    expect(submitGuess(type(base, 'moist')).error).toBeNull();
    const hard = play(createGame('crane', { hardMode: true }), ['trace']);
    expect(submitGuess(type(hard, 'moist')).error).toMatch(/must be|must contain/);
  });

  it('can only be toggled before the first guess', () => {
    const fresh = setHardMode(createGame('crane'), true);
    expect(fresh.hardMode).toBe(true);
    const started = play(createGame('crane'), ['react']);
    expect(setHardMode(started, true).hardMode).toBe(false);
  });
});
