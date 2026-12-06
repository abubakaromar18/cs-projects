<script>
  // End-of-game / statistics dialog: summary numbers, guess distribution
  // histogram, countdown to the next puzzle and the Share button.
  import { winPercent } from '../lib/stats.js';
  import { formatCountdown, msUntilNextPuzzle } from '../lib/daily.js';

  /**
   * @type {{
   *   stats: import('../lib/stats.js').Stats, streak: number,
   *   finished: boolean, highlight: number | null,
   *   onshare: () => void, onclose: () => void,
   * }}
   */
  let { stats, streak, finished, highlight, onshare, onclose } = $props();

  let countdown = $state(formatCountdown(msUntilNextPuzzle(new Date())));
  $effect(() => {
    const id = setInterval(() => {
      countdown = formatCountdown(msUntilNextPuzzle(new Date()));
    }, 1000);
    return () => clearInterval(id);
  });

  const maxBar = $derived(Math.max(1, ...stats.distribution));
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />

<div class="backdrop" onclick={onclose} role="presentation">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="stats-title"
       onclick={(e) => e.stopPropagation()} onkeydown={() => {}} tabindex="-1">
    <button class="close" type="button" aria-label="Close" onclick={onclose}>✕</button>
    <h2 id="stats-title">Statistics</h2>

    <div class="numbers">
      <div><strong>{stats.played}</strong><span>Played</span></div>
      <div><strong>{winPercent(stats)}</strong><span>Win %</span></div>
      <div><strong>{streak}</strong><span>Current Streak</span></div>
      <div><strong>{stats.maxStreak}</strong><span>Max Streak</span></div>
    </div>

    <h3>Guess Distribution</h3>
    <ol class="dist">
      {#each stats.distribution as count, i (i)}
        <li>
          <span class="n">{i + 1}</span>
          <span class="bar" class:hl={highlight === i + 1}
                style="width: {Math.max(7, (count / maxBar) * 100)}%">{count}</span>
        </li>
      {/each}
    </ol>

    {#if finished}
      <div class="footer">
        <div>
          <h3>Next Puzzle</h3>
          <div class="timer">{countdown}</div>
        </div>
        <button class="share" type="button" onclick={onshare}>Share ↗</button>
      </div>
    {/if}
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    background: rgb(0 0 0 / 0.5);
    display: grid;
    place-items: center;
    z-index: 10;
    padding: 16px;
  }
  .modal {
    position: relative;
    background: var(--bg);
    color: var(--text);
    border-radius: 8px;
    padding: 24px;
    width: min(420px, 100%);
    box-shadow: 0 4px 23px rgb(0 0 0 / 0.3);
    animation: slide 200ms ease-out;
  }
  h2, h3 { text-align: center; text-transform: uppercase; letter-spacing: 0.05em; }
  h2 { font-size: 1rem; margin: 0 0 12px; }
  h3 { font-size: 0.85rem; margin: 16px 0 8px; }
  .close {
    position: absolute; top: 12px; right: 12px;
    background: none; border: 0; color: var(--text); font-size: 1.1rem; cursor: pointer;
  }
  .numbers { display: grid; grid-template-columns: repeat(4, 1fr); text-align: center; }
  .numbers strong { display: block; font-size: 2rem; font-weight: 400; }
  .numbers span { font-size: 0.7rem; }
  .dist { list-style: none; padding: 0; margin: 0; }
  .dist li { display: flex; align-items: center; gap: 6px; margin-bottom: 4px; font-size: 0.85rem; }
  .n { width: 1ch; }
  .bar {
    background: var(--absent); color: #fff; text-align: right;
    padding: 2px 8px; font-weight: 700; box-sizing: border-box;
  }
  .bar.hl { background: var(--correct); }
  .footer { display: flex; align-items: center; justify-content: space-around; gap: 16px; }
  .footer h3 { margin-top: 8px; }
  .timer { font-size: 1.8rem; text-align: center; font-variant-numeric: tabular-nums; }
  .share {
    background: var(--correct); color: #fff; border: 0; border-radius: 4px;
    font: inherit; font-weight: 700; font-size: 1.1rem; padding: 12px 20px;
    text-transform: uppercase; cursor: pointer;
  }
  @keyframes slide { from { transform: translateY(30px); opacity: 0; } }
</style>
