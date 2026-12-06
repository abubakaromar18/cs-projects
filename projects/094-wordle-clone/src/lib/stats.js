// Player statistics and persistence.
//
// Stats are pure data updated by pure functions; the storage helpers are
// thin wrappers that tolerate a missing or throwing localStorage (private
// browsing, blocked cookies) by falling back to defaults.

import { MAX_GUESSES } from './game.js';

/**
 * @typedef {{
 *   played: number, wins: number,
 *   currentStreak: number, maxStreak: number,
 *   distribution: number[],      // distribution[i] = wins in i+1 guesses
 *   lastDay: number | null,      // day index of the last *finished* game
 * }} Stats
 */

/** @returns {Stats} */
export function emptyStats() {
  return {
    played: 0,
    wins: 0,
    currentStreak: 0,
    maxStreak: 0,
    distribution: new Array(MAX_GUESSES).fill(0),
    lastDay: null,
  };
}

/**
 * Record a finished game. Recording the same day twice is a no-op, so a
 * page refresh after finishing can't inflate the numbers.
 * A streak continues only if the previous finished game was yesterday.
 * @param {Stats} stats
 * @param {{ day: number, won: boolean, guesses: number }} result
 * @returns {Stats}
 */
export function recordResult(stats, { day, won, guesses }) {
  if (stats.lastDay === day) return stats;

  const consecutive = stats.lastDay !== null && day - stats.lastDay === 1;
  const currentStreak = won ? (consecutive ? stats.currentStreak + 1 : 1) : 0;
  const distribution = stats.distribution.slice();
  if (won) distribution[guesses - 1] += 1;

  return {
    played: stats.played + 1,
    wins: stats.wins + (won ? 1 : 0),
    currentStreak,
    maxStreak: Math.max(stats.maxStreak, currentStreak),
    distribution,
    lastDay: day,
  };
}

/**
 * The streak to *display*: if the player skipped a day, the stored streak
 * is stale and should show as 0 even before they play again.
 */
export function displayStreak(stats, today) {
  if (stats.lastDay === null) return 0;
  return today - stats.lastDay <= 1 ? stats.currentStreak : 0;
}

/** Win percentage, rounded to a whole number. */
export function winPercent(stats) {
  return stats.played === 0 ? 0 : Math.round((stats.wins / stats.played) * 100);
}

// ---------------------------------------------------------------- storage

const STATS_KEY = 'wordle-clone:stats';
const GAME_KEY = 'wordle-clone:game';
const SETTINGS_KEY = 'wordle-clone:settings';

function read(storage, key) {
  try {
    const raw = storage?.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function write(storage, key, value) {
  try {
    storage?.setItem(key, JSON.stringify(value));
  } catch {
    /* storage full or blocked — the game still works, it just won't persist */
  }
}

/** Load stats, validating shape so corrupted data can't break the UI. */
export function loadStats(storage) {
  const s = read(storage, STATS_KEY);
  if (!s || !Array.isArray(s.distribution) || s.distribution.length !== MAX_GUESSES) {
    return emptyStats();
  }
  return { ...emptyStats(), ...s };
}

export const saveStats = (storage, stats) => write(storage, STATS_KEY, stats);

/** Load an in-progress game, but only if it belongs to `day`. */
export function loadGame(storage, day) {
  const saved = read(storage, GAME_KEY);
  return saved && saved.day === day && saved.state ? saved.state : null;
}

export const saveGame = (storage, day, state) => write(storage, GAME_KEY, { day, state });

export function loadSettings(storage) {
  return { hardMode: false, highContrast: false, ...(read(storage, SETTINGS_KEY) ?? {}) };
}

export const saveSettings = (storage, settings) => write(storage, SETTINGS_KEY, settings);
