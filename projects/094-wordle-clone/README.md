# Wordle Clone

A daily five-letter word game built with **Svelte 5** (runes) and Vite. Everyone gets the same word each day, with no server: the puzzle is picked deterministically from the local date. Includes hard mode, a colour-blind palette, persistent stats with streaks, and a spoiler-free emoji share grid.

```
Wordle Clone 705 3/6*

⬛⬛⬛⬛⬛
🟨🟨🟩🟨⬛
🟩🟩🟩🟩🟩
```

## Features

- 6 guesses, 5 letters, green/yellow/grey feedback with flip, shake and bounce animations
- Physical keyboard and on-screen keyboard (keys coloured by best-known status)
- Dictionary check ("Not in word list") with ~1,400 accepted guesses and ~520 curated answers
- **Daily word**: same puzzle for everyone on the same local date, with a countdown to the next one
- **Hard mode**: revealed hints must be used in later guesses (can only be toggled before the first guess)
- **Stats**: games played, win %, current/max streak, guess-distribution histogram
- **Share**: copies the emoji grid to the clipboard (uses the native share sheet on touch devices)
- Progress survives a refresh; light/dark follow the OS; high-contrast palette; reduced-motion respected

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Multiset counting for duplicate letters**: the two-pass scoring algorithm (greens first, then yellows consume from a letter-count map) handles cases like `LLAMA` vs `WORLD` correctly in O(n) | `src/lib/evaluate.js` |
| **Immutable state machine**: game actions are pure `(state) → state` functions with `playing → won/lost` transitions, testable without a DOM and trivially serializable | `src/lib/game.js` |
| **Seeded PRNG + Fisher–Yates shuffle**: a fixed permutation of the answers gives an unpredictable but reproducible schedule where every word appears once per cycle | `src/lib/daily.js` |
| **Calendar arithmetic**: day numbers are computed from UTC midnight of the *local* Y-M-D, so 23/25-hour DST days can't cause off-by-one errors | `src/lib/daily.js` |
| **Hash-set lookups**: the dictionary is a `Set` for O(1) membership tests | `src/lib/words.js` |
| **Lattice merge**: keyboard colours take the max over the order absent < present < correct, so a key never downgrades | `keyboardStatus` in `evaluate.js` |
| **Idempotent updates and defensive persistence**: recording the same day twice is a no-op, and corrupt or blocked `localStorage` falls back to defaults | `src/lib/stats.js` |
| **Reactive UI**: Svelte 5 `$state`, `$derived`, `$effect` and `$props` | `src/App.svelte`, `src/components/` |

## Project layout

```
094-wordle-clone/
├── index.html
├── src/
│   ├── main.js              # mounts the app
│   ├── App.svelte           # wires input → game reducer, persistence, toasts
│   ├── app.css              # theme tokens (light / dark / high contrast)
│   ├── components/
│   │   ├── Board.svelte     # 6×5 tile grid with animations
│   │   ├── Keyboard.svelte  # on-screen QWERTY
│   │   └── StatsModal.svelte
│   └── lib/                 # framework-free logic (all unit-tested)
│       ├── evaluate.js      # guess scoring + keyboard status
│       ├── game.js          # state machine, hard-mode rules
│       ├── daily.js         # day index, PRNG, shuffle, countdown
│       ├── stats.js         # stats + localStorage helpers
│       ├── share.js         # emoji grid
│       └── words.js         # answer and guess dictionaries
└── test/                    # Vitest suites
```

## Build, run, test

Requires Node 18+.

```bash
npm install
npm run dev       # http://localhost:5173
npm test          # 45 Vitest tests
npm run build     # production bundle in dist/
npm run preview   # serve the built bundle
```

Test output:

```
 Test Files  3 passed (3)
      Tests  45 passed (45)
```

The tests cover the duplicate-letter edge cases (plus a property check that no letter is ever marked more times than the answer contains), win/loss transitions, hard-mode constraints with duplicates, DST-safe day counting, the full answer cycle, streak logic, storage round-trips with corrupted or throwing storage, and the exact share text.

## How scoring works

```
answer: E A G L E        guess: A L L E E
pass 1 (greens):         . . . . G      unmatched answer letters: {E:1, A:1, G:1, L:1}
pass 2 (yellows, L→R):   Y Y . Y G      A takes A, first L takes L, second L finds none, E takes E
```

## Possible extensions

- Archive mode (`?day=123`) or an unlimited practice mode with a random word
- Swap in a larger dictionary, loaded lazily so it doesn't bloat the first paint
- A solver/hint panel that ranks guesses by expected information (entropy) over the remaining candidates
- Variable word length (4–7 letters) or multi-board variants
- A PWA manifest and service worker for offline play
- Component tests with `@testing-library/svelte`
