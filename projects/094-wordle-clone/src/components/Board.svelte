<script>
  // The 6×5 tile grid. Rows are derived from the game state: submitted
  // guesses (coloured), the in-progress guess, then empty rows.
  import { WORD_LENGTH, MAX_GUESSES } from '../lib/game.js';

  /** @type {{ rows: {word: string, marks: string[]}[], current: string, shake: boolean, bounce: boolean }} */
  let { rows, current, shake = false, bounce = false } = $props();

  const grid = $derived.by(() => {
    const out = rows.map((r) => ({ letters: [...r.word], marks: r.marks, kind: 'done' }));
    if (out.length < MAX_GUESSES) {
      out.push({ letters: [...current.padEnd(WORD_LENGTH)], marks: [], kind: 'current' });
    }
    while (out.length < MAX_GUESSES) {
      out.push({ letters: Array(WORD_LENGTH).fill(' '), marks: [], kind: 'empty' });
    }
    return out;
  });
</script>

<div class="board" role="grid" aria-label="Guesses">
  {#each grid as row, r (r)}
    <div
      class="row"
      role="row"
      class:shake={shake && row.kind === 'current'}
      class:bounce={bounce && r === rows.length - 1}
    >
      {#each row.letters as letter, i (i)}
        {@const mark = row.marks[i]}
        <div
          class="tile {mark ?? ''}"
          class:filled={letter.trim() !== ''}
          class:revealed={!!mark}
          style="--i: {i}"
          role="gridcell"
          aria-label={letter.trim() ? `${letter.toUpperCase()}${mark ? ', ' + mark : ''}` : 'empty'}
        >
          {letter.trim().toUpperCase()}
        </div>
      {/each}
    </div>
  {/each}
</div>

<style>
  .board {
    display: grid;
    grid-template-rows: repeat(6, 1fr);
    gap: 5px;
    width: min(330px, 100%);
    aspect-ratio: 5 / 6;
    margin: 0 auto;
  }
  .row {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 5px;
  }
  .tile {
    display: grid;
    place-items: center;
    border: 2px solid var(--tile-border);
    font-size: 2rem;
    font-weight: 700;
    text-transform: uppercase;
    user-select: none;
  }
  .tile.filled {
    border-color: var(--tile-border-filled);
    animation: pop 100ms ease-out;
  }
  .tile.revealed {
    border-color: transparent;
    color: #fff;
    animation: flip 500ms ease-in-out backwards;
    animation-delay: calc(var(--i) * 250ms);
  }
  .tile.correct { background: var(--correct); }
  .tile.present { background: var(--present); }
  .tile.absent  { background: var(--absent); }

  .shake { animation: shake 500ms; }
  .bounce .tile { animation: bounce 600ms ease; animation-delay: calc(1250ms + var(--i) * 100ms); }

  @keyframes pop { 50% { transform: scale(1.1); } }
  @keyframes flip {
    0% { transform: rotateX(0); background: transparent; color: inherit; border-color: var(--tile-border-filled); }
    49% { background: transparent; color: inherit; border-color: var(--tile-border-filled); }
    50% { transform: rotateX(-90deg); }
    100% { transform: rotateX(0); }
  }
  @keyframes shake {
    10%, 90% { transform: translateX(-1px); }
    20%, 80% { transform: translateX(2px); }
    30%, 50%, 70% { transform: translateX(-4px); }
    40%, 60% { transform: translateX(4px); }
  }
  @keyframes bounce {
    0%, 20% { transform: translateY(0); }
    40% { transform: translateY(-30px); }
    50% { transform: translateY(5px); }
    60% { transform: translateY(-15px); }
    80% { transform: translateY(2px); }
    100% { transform: translateY(0); }
  }
  @media (prefers-reduced-motion: reduce) {
    .tile, .row { animation: none !important; }
  }
</style>
