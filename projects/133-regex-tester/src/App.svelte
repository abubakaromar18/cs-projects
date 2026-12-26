<script>
  // Root component: owns the tester state, derives the explanation and
  // syntax errors synchronously, and computes matches on a worker so that a
  // catastrophically backtracking pattern can't freeze the page.
  import PatternBar from './components/PatternBar.svelte';
  import TestArea from './components/TestArea.svelte';
  import MatchList from './components/MatchList.svelte';
  import Explanation from './components/Explanation.svelte';
  import ReplacePanel from './components/ReplacePanel.svelte';
  import { explain, describeFlags } from './lib/explain.js';
  import { compile } from './lib/matcher.js';
  import { segment } from './lib/highlight.js';
  import { encodeState, decodeState } from './lib/permalink.js';
  import { MatchRunner } from './lib/runner.js';
  import { PRESETS } from './lib/presets.js';

  const initial = decodeState(location.hash.slice(1)) ?? PRESETS[0];

  let pattern = $state(initial.pattern);
  let flags = $state(initial.flags);
  let text = $state(initial.text);
  let replacement = $state(initial.replacement);

  let matches = $state.raw([]);
  let truncated = $state(false);
  let status = $state('idle'); // idle | running | done | timeout | error
  let elapsed = $state(0);
  let copied = $state(false);

  const compiled = $derived(compile(pattern, flags));
  const explanation = $derived(explain(pattern, flags));
  const groups = $derived(explanation.ok ? explanation.groups : []);
  const segments = $derived(status === 'done' ? segment(text, matches) : [{ text, start: 0, end: text.length, match: null, group: null }]);
  // The replace preview also executes the regex, so it is computed in the
  // worker alongside the matches rather than here on the main thread.
  let replaced = $state.raw(null);

  const runner = new MatchRunner({
    createWorker: () =>
      typeof Worker === 'undefined'
        ? null
        : new Worker(new URL('./lib/match.worker.js', import.meta.url), { type: 'module' }),
  });

  // Re-run matching whenever the inputs change, debounced while typing.
  $effect(() => {
    const job = { pattern, flags, text, replacement, groups: $state.snapshot(groups) };
    if (!compiled.ok) {
      status = 'error';
      matches = [];
      replaced = null;
      return;
    }
    status = 'running';
    const timer = setTimeout(async () => {
      const outcome = await runner.run(job);
      if (outcome.status === 'superseded') return;
      if (outcome.status === 'timeout') {
        status = 'timeout';
        matches = [];
        replaced = null;
        return;
      }
      matches = outcome.result.matches;
      truncated = outcome.result.truncated;
      replaced = outcome.result.replaced ?? null;
      elapsed = outcome.elapsed;
      status = 'done';
    }, 120);
    return () => clearTimeout(timer);
  });

  // Keep the URL shareable.
  $effect(() => {
    const token = encodeState({ pattern, flags, text, replacement });
    history.replaceState(null, '', `#${token}`);
  });

  function loadPreset(event) {
    const preset = PRESETS[Number(event.currentTarget.value)];
    if (!preset) return;
    ({ pattern, flags, text, replacement } = preset);
    event.currentTarget.value = '';
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(location.href);
      copied = true;
      setTimeout(() => (copied = false), 1500);
    } catch {
      /* clipboard unavailable: the URL bar already holds the link */
    }
  }
</script>

<header>
  <h1>Regex Tester</h1>
  <div class="actions">
    <select aria-label="Load an example" onchange={loadPreset}>
      <option value="">Try an example…</option>
      {#each PRESETS as preset, i}
        <option value={i}>{preset.label}</option>
      {/each}
    </select>
    <button onclick={copyLink}>{copied ? 'Copied!' : 'Copy link'}</button>
  </div>
</header>

<main>
  <section class="left">
    <PatternBar bind:pattern bind:flags error={compiled.ok ? null : compiled.error}
      position={explanation.ok ? null : explanation.position} />

    <div class="status" aria-live="polite">
      {#if status === 'error'}
        <span class="bad">Pattern does not compile.</span>
      {:else if status === 'timeout'}
        <span class="bad">Matching took too long and was stopped — this pattern likely backtracks catastrophically.
          Try making nested quantifiers unambiguous (e.g. <code>^a+$</code> instead of <code>^(a+)+$</code>).</span>
      {:else if status === 'running'}
        <span>Matching…</span>
      {:else if status === 'done'}
        <span>{matches.length}{truncated ? '+' : ''} match{matches.length === 1 ? '' : 'es'},
          {groups.length} group{groups.length === 1 ? '' : 's'} · {elapsed.toFixed(1)} ms</span>
      {/if}
    </div>

    <TestArea bind:text {segments} />
    <ReplacePanel bind:replacement result={replaced} />
    <MatchList {matches} {truncated} />
  </section>

  <aside class="right">
    <h2>Explanation</h2>
    {#if describeFlags(compiled.flags ?? flags).length}
      <ul class="flags">
        {#each describeFlags(compiled.flags ?? flags) as line}<li>{line}</li>{/each}
      </ul>
    {/if}
    <Explanation result={explanation} />
  </aside>
</main>

<style>
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0.75rem 1.25rem;
    border-bottom: 1px solid var(--border);
  }
  h1 { font-size: 1.25rem; margin: 0; }
  h2 { font-size: 1rem; margin: 0 0 0.5rem; }
  .actions { display: flex; gap: 0.5rem; }
  main {
    display: grid;
    grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
    gap: 1.25rem;
    padding: 1.25rem;
    max-width: 1300px;
    margin: 0 auto;
  }
  @media (max-width: 860px) { main { grid-template-columns: 1fr; } }
  .left { display: flex; flex-direction: column; gap: 1rem; }
  .right {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 1rem;
    align-self: start;
  }
  .status { font-size: 0.875rem; color: var(--muted); min-height: 1.25rem; }
  .bad { color: var(--error); }
  .flags { margin: 0 0 0.75rem; padding-left: 1.1rem; font-size: 0.85rem; color: var(--muted); }
</style>
