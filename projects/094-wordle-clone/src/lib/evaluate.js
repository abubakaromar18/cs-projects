// Guess scoring — the heart of Wordle.
//
// Each letter of a guess is marked:
//   'correct' — right letter, right position (green)
//   'present' — letter is in the answer but elsewhere (yellow)
//   'absent'  — letter is not in the answer, or every copy of it has
//               already been accounted for (grey)
//
// The subtle part is duplicate letters. Guessing "LLAMA" against "HELLO"
// must give exactly two L marks, not three-plus. We use the standard
// two-pass algorithm with a letter-count multiset:
//
//   1. Mark exact matches green and count the *unmatched* answer letters.
//   2. Walk the remaining guess letters left-to-right; a letter is yellow
//      only while the multiset still holds an unused copy, which we consume.
//
// Greens are resolved first so they always take priority over a yellow
// earlier in the word. Runs in O(n) for word length n.

export const CORRECT = 'correct';
export const PRESENT = 'present';
export const ABSENT = 'absent';

/**
 * Score `guess` against `answer`. Both must be the same length.
 * @param {string} guess
 * @param {string} answer
 * @returns {Array<'correct'|'present'|'absent'>}
 */
export function evaluateGuess(guess, answer) {
  guess = guess.toLowerCase();
  answer = answer.toLowerCase();
  if (guess.length !== answer.length) {
    throw new Error(`guess length ${guess.length} != answer length ${answer.length}`);
  }

  const result = new Array(guess.length).fill(ABSENT);
  /** @type {Map<string, number>} unmatched answer letters → remaining count */
  const remaining = new Map();

  // Pass 1: greens, and tally answer letters that were not matched exactly.
  for (let i = 0; i < guess.length; i++) {
    if (guess[i] === answer[i]) {
      result[i] = CORRECT;
    } else {
      remaining.set(answer[i], (remaining.get(answer[i]) ?? 0) + 1);
    }
  }

  // Pass 2: yellows, consuming from the multiset so duplicates are capped.
  for (let i = 0; i < guess.length; i++) {
    if (result[i] === CORRECT) continue;
    const left = remaining.get(guess[i]) ?? 0;
    if (left > 0) {
      result[i] = PRESENT;
      remaining.set(guess[i], left - 1);
    }
  }

  return result;
}

/** True if every mark in a scored row is green. */
export function isWin(marks) {
  return marks.length > 0 && marks.every((m) => m === CORRECT);
}

// Ranking used when merging marks for the on-screen keyboard: a key that
// was ever green stays green, even if a later guess shows it yellow.
const RANK = { [ABSENT]: 1, [PRESENT]: 2, [CORRECT]: 3 };

/**
 * Collapse every scored guess into one best-known status per letter.
 * @param {Array<{word: string, marks: string[]}>} rows
 * @returns {Record<string, 'correct'|'present'|'absent'>}
 */
export function keyboardStatus(rows) {
  /** @type {Record<string, string>} */
  const status = {};
  for (const { word, marks } of rows) {
    for (let i = 0; i < word.length; i++) {
      const letter = word[i];
      const prev = status[letter];
      if (!prev || RANK[marks[i]] > RANK[prev]) status[letter] = marks[i];
    }
  }
  return status;
}
