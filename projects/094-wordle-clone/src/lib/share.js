// Spoiler-free result sharing: the familiar emoji grid.
//
//   Wordle Clone 340 4/6*
//
//   ⬛🟨⬛⬛⬛
//   ⬛⬛🟩🟨⬛
//   🟩🟩🟩⬛🟩
//   🟩🟩🟩🟩🟩

import { CORRECT, PRESENT } from './evaluate.js';
import { MAX_GUESSES } from './game.js';

const TILES = {
  normal: { [CORRECT]: '🟩', [PRESENT]: '🟨', absent: '⬛' },
  // High-contrast palette swaps green/yellow for orange/blue, matching the UI.
  contrast: { [CORRECT]: '🟧', [PRESENT]: '🟦', absent: '⬛' },
};

/**
 * Build the shareable text for a finished game.
 * @param {import('./game.js').GameState} state
 * @param {number} puzzleNo
 * @param {{ highContrast?: boolean, darkMode?: boolean }} [opts]
 */
export function shareText(state, puzzleNo, { highContrast = false, darkMode = true } = {}) {
  const palette = { ...TILES[highContrast ? 'contrast' : 'normal'] };
  if (!darkMode) palette.absent = '⬜';

  const score = state.status === 'won' ? String(state.rows.length) : 'X';
  const star = state.hardMode ? '*' : '';
  const header = `Wordle Clone ${puzzleNo} ${score}/${MAX_GUESSES}${star}`;
  const grid = state.rows
    .map((row) => row.marks.map((m) => palette[m] ?? palette.absent).join(''))
    .join('\n');
  return `${header}\n\n${grid}`;
}
