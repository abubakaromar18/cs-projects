<script>
  // One node of the explanation tree; recursive for groups, alternations,
  // lookarounds and repeated sub-patterns.
  import ExplainNode from './ExplainNode.svelte';
  import { groupSlot } from '../lib/highlight.js';
  let { node } = $props();
</script>

<li>
  <div class="row">
    {#if node.raw}
      <code style:background={node.groupIndex ? `var(--g${groupSlot(node.groupIndex)})` : null}>{node.raw}</code>
    {/if}
    <span>{node.text}</span>
  </div>
  {#if node.children.length}
    <ul>
      {#each node.children as child}<ExplainNode node={child} />{/each}
    </ul>
  {/if}
</li>

<style>
  li { margin: 0.3rem 0; }
  .row { display: flex; gap: 0.5rem; align-items: baseline; font-size: 0.875rem; }
  code {
    flex: none;
    max-width: 45%;
    overflow-wrap: anywhere;
    padding: 0.05rem 0.35rem;
    border-radius: 4px;
    background: var(--bg);
    border: 1px solid var(--border);
    font-size: 0.8rem;
  }
  ul { list-style: none; margin: 0; padding-left: 1rem; border-left: 1px dashed var(--border); }
</style>
