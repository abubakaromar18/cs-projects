<script>
  // An editable textarea layered over a <pre> that renders the highlighted
  // segments. The textarea's text is transparent (only its caret shows), so
  // the user types "into" the highlights. Both layers share font metrics and
  // the backdrop's scroll is synced to the textarea's.
  import { groupSlot } from '../lib/highlight.js';

  let { text = $bindable(), segments } = $props();
  let backdrop;

  function syncScroll(event) {
    backdrop.scrollTop = event.currentTarget.scrollTop;
    backdrop.scrollLeft = event.currentTarget.scrollLeft;
  }

  function classes(seg) {
    if (seg.match === null) return 'plain';
    const parts = [seg.match % 2 ? 'm alt' : 'm'];
    if (seg.group !== null) parts.push(`g${groupSlot(seg.group)}`);
    if (seg.marker) parts.push('marker');
    return parts.join(' ');
  }
</script>

<div class="wrap">
  <pre class="backdrop" bind:this={backdrop} aria-hidden="true">{#each segments as seg}<mark
      class={classes(seg)} title={seg.match !== null ? `Match ${seg.match + 1}${seg.group ? `, group ${seg.group}` : ''}` : null}>{seg.text}</mark>{/each}{'\n'}</pre>
  <textarea
    aria-label="Test string"
    spellcheck="false"
    bind:value={text}
    onscroll={syncScroll}
  ></textarea>
</div>

<style>
  .wrap {
    position: relative;
    height: 14rem;
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }
  .backdrop, textarea {
    position: absolute;
    inset: 0;
    margin: 0;
    padding: 0.75rem;
    font-family: var(--mono);
    font-size: 0.95rem;
    line-height: 1.5;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    overflow: auto;
    border: 0;
  }
  .backdrop { color: var(--text); pointer-events: none; }
  textarea {
    background: transparent;
    color: transparent;
    caret-color: var(--text);
    resize: none;
  }
  mark { color: inherit; border-radius: 2px; }
  mark.plain { background: transparent; }
  mark.m { background: var(--match); box-shadow: inset 0 -2px 0 var(--accent); }
  mark.m.alt { background: var(--match-alt); }
  /* .m.gN outranks .m.alt so groups keep their colour in every other match. */
  mark.m.g0 { background: var(--g0); } mark.m.g1 { background: var(--g1); } mark.m.g2 { background: var(--g2); }
  mark.m.g3 { background: var(--g3); } mark.m.g4 { background: var(--g4); } mark.m.g5 { background: var(--g5); }
  mark.marker { border-left: 2px solid var(--accent); margin-left: -1px; }
</style>
