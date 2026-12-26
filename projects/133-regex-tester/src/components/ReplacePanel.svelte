<script>
  // Live preview of String.prototype.replace with the current pattern.
  let { replacement = $bindable(), result } = $props();
</script>

<details open>
  <summary>Replace</summary>
  <input
    aria-label="Replacement string"
    placeholder="Replacement, e.g. $1 or $<name> or $&"
    spellcheck="false"
    bind:value={replacement}
  />
  {#if result?.ok}
    <pre>{result.output}</pre>
  {:else if result}
    <p class="bad">{result.error}</p>
  {/if}
</details>

<style>
  summary { font-weight: 600; cursor: pointer; margin-bottom: 0.4rem; }
  input {
    width: 100%;
    padding: 0.45rem 0.6rem;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--panel);
    font-family: var(--mono);
  }
  pre {
    margin: 0.5rem 0 0;
    padding: 0.6rem;
    background: var(--panel);
    border-radius: 6px;
    white-space: pre-wrap;
    font-family: var(--mono);
    font-size: 0.9rem;
  }
  .bad { color: var(--error); }
</style>
