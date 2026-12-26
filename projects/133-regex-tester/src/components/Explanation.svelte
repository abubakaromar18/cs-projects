<script>
  // Renders the explanation tree, or the parser's error.
  import ExplainNode from './ExplainNode.svelte';
  let { result } = $props();
</script>

{#if result.ok}
  <ul class="tree">
    {#each result.nodes as node}<ExplainNode {node} />{/each}
  </ul>
{:else}
  <p class="bad">Can't explain: {result.error} (position {result.position}).</p>
{/if}

<style>
  .tree { list-style: none; padding: 0; margin: 0; }
  .bad { color: var(--error); font-size: 0.875rem; }
</style>
