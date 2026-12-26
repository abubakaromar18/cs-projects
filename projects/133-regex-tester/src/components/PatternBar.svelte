<script>
  // The /pattern/flags input row with flag toggles and a syntax-error banner
  // that points a caret at the offending character.
  import { VALID_FLAGS, normaliseFlags } from '../lib/matcher.js';

  let { pattern = $bindable(), flags = $bindable(), error = null, position = null } = $props();

  const FLAG_NAMES = {
    d: 'indices', g: 'global', i: 'ignore case', m: 'multiline',
    s: 'dotAll', u: 'unicode', v: 'unicode sets', y: 'sticky',
  };

  function toggle(flag) {
    let next = flags.includes(flag) ? flags.replace(flag, '') : flags + flag;
    // u and v are mutually exclusive; switching one on turns the other off.
    if (flag === 'u' && next.includes('u')) next = next.replace('v', '');
    if (flag === 'v' && next.includes('v')) next = next.replace('u', '');
    flags = normaliseFlags(next);
  }
</script>

<div class={["bar", { invalid: error }]}>
  <span class="slash">/</span>
  <input
    class="pattern"
    aria-label="Regular expression"
    spellcheck="false"
    autocomplete="off"
    bind:value={pattern}
  />
  <span class="slash">/{flags}</span>
</div>

<div class="flags" role="group" aria-label="Flags">
  {#each VALID_FLAGS.split('').filter((f) => f !== 'd') as f}
    <button aria-pressed={flags.includes(f)} title={FLAG_NAMES[f]} onclick={() => toggle(f)}>
      <code>{f}</code> {FLAG_NAMES[f]}
    </button>
  {/each}
</div>

{#if error}
  <div class="error" role="alert">
    <strong>Syntax error:</strong> {error}
    {#if position !== null}
      <pre>{pattern}
{' '.repeat(position)}^</pre>
    {/if}
  </div>
{/if}

<style>
  .bar {
    display: flex;
    align-items: center;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0 0.75rem;
    background: var(--panel);
    font-family: var(--mono);
    font-size: 1.1rem;
  }
  .bar.invalid { border-color: var(--error); }
  .slash { color: var(--muted); }
  .pattern {
    flex: 1;
    border: 0;
    background: transparent;
    padding: 0.6rem 0.25rem;
    font-family: var(--mono);
    font-size: 1.1rem;
    outline: none;
  }
  .flags { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .flags button { font-size: 0.8rem; padding: 0.2rem 0.5rem; }
  .flags button[aria-pressed='true'] { background: var(--accent); color: white; border-color: var(--accent); }
  .error {
    color: var(--error);
    font-size: 0.875rem;
  }
  .error pre { margin: 0.25rem 0 0; font-family: var(--mono); }
</style>
