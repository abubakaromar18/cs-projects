<script>
  // Root component: owns the game, stats and settings; wires physical and
  // on-screen keyboard input to the pure game reducer in lib/game.js and
  // persists everything to localStorage.
  import Board from './components/Board.svelte';
  import Keyboard from './components/Keyboard.svelte';
  import StatsModal from './components/StatsModal.svelte';
  import { addLetter, removeLetter, submitGuess, setHardMode, createGame } from './lib/game.js';
  import { keyboardStatus } from './lib/evaluate.js';
  import { answerForDay, dayIndex, puzzleNumber } from './lib/daily.js';
  import { shareText } from './lib/share.js';
  import * as store from './lib/stats.js';

  const storage = (() => {
    try { return window.localStorage; } catch { return null; }
  })();

  const now = new Date();
  const day = dayIndex(now);
  const puzzleNo = puzzleNumber(now);

  let settings = $state(store.loadSettings(storage));
  let stats = $state.raw(store.loadStats(storage));
  let game = $state.raw(
    store.loadGame(storage, day) ?? createGame(answerForDay(day), { hardMode: settings.hardMode }),
  );

  let toast = $state('');
  let shake = $state(false);
  let showStats = $state(false);
  let toastTimer;

  const finished = $derived(game.status !== 'playing');
  const keys = $derived(keyboardStatus(game.rows));
  const streak = $derived(store.displayStreak(stats, day));

  // Persist on every change.
  $effect(() => store.saveGame(storage, day, game));
  $effect(() => store.saveSettings(storage, $state.snapshot(settings)));

  // Apply the high-contrast palette to the whole document.
  $effect(() => {
    document.documentElement.toggleAttribute('data-contrast', settings.highContrast);
  });

  // Reopen the stats on load if today's game is already over.
  if (game.status !== 'playing') showStats = true;

  function flash(message, ms = 1500) {
    toast = message;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toast = ''), ms);
  }

  const WIN_WORDS = ['Genius', 'Magnificent', 'Impressive', 'Splendid', 'Great', 'Phew'];

  function handleKey(key) {
    if (finished) return;
    if (key === 'enter') {
      const { state, error } = submitGuess(game);
      if (error) {
        flash(error);
        shake = true;
        setTimeout(() => (shake = false), 500);
        return;
      }
      game = state;
      if (game.status !== 'playing') onFinish();
    } else if (key === 'backspace') {
      game = removeLetter(game);
    } else {
      game = addLetter(game, key);
    }
  }

  function onFinish() {
    const won = game.status === 'won';
    stats = store.recordResult(stats, { day, won, guesses: game.rows.length });
    store.saveStats(storage, stats);
    // Let the tile-flip animation finish before announcing the result.
    setTimeout(() => {
      flash(won ? WIN_WORDS[game.rows.length - 1] : game.answer.toUpperCase(), won ? 1500 : 4000);
      setTimeout(() => (showStats = true), 1600);
    }, 1400);
  }

  function onWindowKey(e) {
    if (e.ctrlKey || e.metaKey || e.altKey || showStats) return;
    if (e.key === 'Enter') handleKey('enter');
    else if (e.key === 'Backspace') handleKey('backspace');
    else if (/^[a-z]$/i.test(e.key)) handleKey(e.key.toLowerCase());
    else return;
    e.preventDefault();
  }

  function toggleHard() {
    if (game.rows.length > 0 && !finished) {
      flash('Hard mode can only be changed at the start of a round');
      return;
    }
    settings.hardMode = !settings.hardMode;
    game = setHardMode(game, settings.hardMode);
  }

  async function share() {
    const text = shareText(game, puzzleNo, {
      highContrast: settings.highContrast,
      darkMode: matchMedia('(prefers-color-scheme: dark)').matches,
    });
    try {
      if (navigator.share && matchMedia('(pointer: coarse)').matches) {
        await navigator.share({ text });
      } else {
        await navigator.clipboard.writeText(text);
        flash('Copied results to clipboard');
      }
    } catch {
      flash('Could not share — copy failed');
    }
  }
</script>

<svelte:window onkeydown={onWindowKey} />

<header>
  <div class="toggles">
    <label title="Revealed hints must be used in subsequent guesses">
      <input type="checkbox" checked={settings.hardMode} onclick={(e) => { e.preventDefault(); toggleHard(); }} />
      Hard
    </label>
    <label title="Colour-blind friendly palette">
      <input type="checkbox" bind:checked={settings.highContrast} />
      Contrast
    </label>
  </div>
  <h1>Wordle Clone</h1>
  <button type="button" class="icon" aria-label="Statistics" onclick={() => (showStats = true)}>📊</button>
</header>

<main>
  <p class="sub">Puzzle #{puzzleNo}{game.hardMode ? ' · Hard mode' : ''}</p>
  <Board rows={game.rows} current={game.current} {shake} bounce={game.status === 'won'} />
  <Keyboard status={keys} onkey={handleKey} />
</main>

{#if toast}
  <div class="toast" role="status" aria-live="polite">{toast}</div>
{/if}

{#if showStats}
  <StatsModal
    {stats}
    {streak}
    {finished}
    highlight={game.status === 'won' ? game.rows.length : null}
    onshare={share}
    onclose={() => (showStats = false)}
  />
{/if}

<style>
  header {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    border-bottom: 1px solid var(--tile-border);
    padding: 8px 16px;
  }
  h1 { margin: 0; font-size: 1.6rem; letter-spacing: 0.04em; }
  .toggles { display: flex; gap: 10px; font-size: 0.8rem; }
  .toggles label { display: flex; align-items: center; gap: 3px; cursor: pointer; }
  .icon { justify-self: end; background: none; border: 0; font-size: 1.4rem; cursor: pointer; }
  main {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 8px 16px 16px;
    max-width: 500px;
    margin: 0 auto;
  }
  .sub { text-align: center; margin: 0; font-size: 0.8rem; opacity: 0.7; }
  .toast {
    position: fixed;
    top: 72px;
    left: 50%;
    transform: translateX(-50%);
    background: var(--text);
    color: var(--bg);
    padding: 12px 16px;
    border-radius: 4px;
    font-weight: 700;
    z-index: 20;
  }
</style>
