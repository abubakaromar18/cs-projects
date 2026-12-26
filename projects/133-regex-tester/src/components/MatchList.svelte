<script>
  // Tabular view of every match and its capture groups.
  import { groupSlot } from '../lib/highlight.js';

  let { matches, truncated } = $props();
  const VISIBLE = 200;

  const show = (value) => (value === null ? 'undefined' : JSON.stringify(value));
</script>

<section>
  <h2>Matches</h2>
  {#if matches.length === 0}
    <p class="empty">No matches.</p>
  {:else}
    <table>
      <thead><tr><th>#</th><th>Range</th><th>Text / groups</th></tr></thead>
      <tbody>
        {#each matches.slice(0, VISIBLE) as m (m.index)}
          <tr>
            <td>{m.index + 1}</td>
            <td><code>{m.start}–{m.end}</code></td>
            <td>
              <code class="whole">{show(m.text)}</code>
              {#each m.captures as c}
                <div class="cap">
                  <span class="chip g{groupSlot(c.index)}">{c.name ?? `$${c.index}`}</span>
                  <code class={{ missing: c.text === null }}>{show(c.text)}</code>
                  {#if c.start !== null}<small>@{c.start}</small>{/if}
                </div>
              {/each}
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    {#if matches.length > VISIBLE || truncated}
      <p class="empty">Showing the first {Math.min(VISIBLE, matches.length)} matches{truncated ? ' (match limit reached)' : ''}.</p>
    {/if}
  {/if}
</section>

<style>
  h2 { font-size: 1rem; margin: 0 0 0.5rem; }
  table { width: 100%; border-collapse: collapse; font-size: 0.875rem; }
  th, td { text-align: left; padding: 0.35rem 0.5rem; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { color: var(--muted); font-weight: 600; }
  .cap { display: flex; gap: 0.4rem; align-items: baseline; margin-top: 0.2rem; }
  .chip { font-family: var(--mono); font-size: 0.75rem; padding: 0 0.35rem; border-radius: 4px; }
  .missing { color: var(--muted); font-style: italic; }
  small { color: var(--muted); }
  .empty { color: var(--muted); font-size: 0.875rem; }
</style>
