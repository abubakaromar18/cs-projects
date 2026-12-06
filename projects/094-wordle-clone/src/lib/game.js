// Game state as a pure, immutable state machine.
//
// Every action takes a state and returns a *new* state (never mutating the
// old one). That keeps the UI trivially reactive, makes the logic testable
// without a DOM, and lets us serialize a game to localStorage and restore
// it mid-play.
//
//            addLetter / removeLetter
//               ┌──────────┐
//               ▼          │
//   ┌──────────────────────┴┐  submit (6th miss)  ┌──────┐
//   │        playing        ├────────────────────►│ lost │
//   └──────────┬────────────┘                     └──────┘
//              │ submit (all green)
//              ▼
//           ┌─────┐
//           │ won │   (terminal states ignore further input)
//           └─────┘

import { evaluateGuess, isWin, CORRECT, PRESENT } from './evaluate.js';
import { isValidWord } from './words.js';

export const WORD_LENGTH = 5;
export const MAX_GUESSES = 6;

/**
 * @typedef {{ word: string, marks: string[] }} Row
 * @typedef {{
 *   answer: string,
 *   rows: Row[],
 *   current: string,
 *   status: 'playing' | 'won' | 'lost',
 *   hardMode: boolean,
 * }} GameState
 */

/** @returns {GameState} */
export function createGame(answer, { hardMode = false } = {}) {
  return { answer: answer.toLowerCase(), rows: [], current: '', status: 'playing', hardMode };
}

/** Append a letter to the in-progress guess, if there's room. */
export function addLetter(state, letter) {
  if (state.status !== 'playing') return state;
  if (!/^[a-z]$/i.test(letter)) return state;
  if (state.current.length >= WORD_LENGTH) return state;
  return { ...state, current: state.current + letter.toLowerCase() };
}

/** Delete the last letter of the in-progress guess. */
export function removeLetter(state) {
  if (state.status !== 'playing' || state.current.length === 0) return state;
  return { ...state, current: state.current.slice(0, -1) };
}

/** Hard mode can only be toggled before the first guess (like the original). */
export function setHardMode(state, hardMode) {
  if (state.rows.length > 0) return state;
  return { ...state, hardMode };
}

const ORDINALS = ['1st', '2nd', '3rd', '4th', '5th'];

/**
 * Hard-mode rule: every revealed hint must be used in later guesses.
 * Greens must stay in their position; yellows must appear somewhere (with
 * multiplicity — two yellow E's means the guess needs two E's).
 * Only the most recent row matters: it already encodes all earlier hints,
 * because the previous guess itself had to satisfy them.
 * @returns {string | null} error message, or null if the guess is allowed
 */
export function hardModeViolation(guess, rows) {
  if (rows.length === 0) return null;
  const { word, marks } = rows[rows.length - 1];

  for (let i = 0; i < word.length; i++) {
    if (marks[i] === CORRECT && guess[i] !== word[i]) {
      return `${ORDINALS[i]} letter must be ${word[i].toUpperCase()}`;
    }
  }

  // Count how many of each letter the hints demand (green + yellow).
  const required = new Map();
  for (let i = 0; i < word.length; i++) {
    if (marks[i] === CORRECT || marks[i] === PRESENT) {
      required.set(word[i], (required.get(word[i]) ?? 0) + 1);
    }
  }
  for (const [letter, need] of required) {
    const have = [...guess].filter((c) => c === letter).length;
    if (have < need) return `Guess must contain ${letter.toUpperCase()}`;
  }
  return null;
}

/**
 * Submit the in-progress guess.
 * @param {GameState} state
 * @returns {{ state: GameState, error: string | null }}
 *   On a rejected guess, `state` is unchanged and `error` explains why.
 */
export function submitGuess(state) {
  if (state.status !== 'playing') return { state, error: null };
  const guess = state.current;

  if (guess.length < WORD_LENGTH) return { state, error: 'Not enough letters' };
  if (!isValidWord(guess)) return { state, error: 'Not in word list' };
  if (state.hardMode) {
    const err = hardModeViolation(guess, state.rows);
    if (err) return { state, error: err };
  }

  const marks = evaluateGuess(guess, state.answer);
  const rows = [...state.rows, { word: guess, marks }];
  let status = 'playing';
  if (isWin(marks)) status = 'won';
  else if (rows.length >= MAX_GUESSES) status = 'lost';

  return { state: { ...state, rows, current: '', status }, error: null };
}

/** Convenience used by tests and the dev console: play a list of words. */
export function play(state, words) {
  for (const w of words) {
    for (const c of w) state = addLetter(state, c);
    const res = submitGuess(state);
    if (res.error) throw new Error(`${w}: ${res.error}`);
    state = res.state;
  }
  return state;
}
