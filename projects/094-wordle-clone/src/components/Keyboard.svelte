<script>
  // On-screen QWERTY keyboard. Keys are coloured with the best status each
  // letter has earned so far (see keyboardStatus in evaluate.js).

  /** @type {{ status: Record<string, string>, onkey: (key: string) => void }} */
  let { status, onkey } = $props();

  const ROWS = [
    ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p'],
    ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l'],
    ['enter', 'z', 'x', 'c', 'v', 'b', 'n', 'm', 'backspace'],
  ];
</script>

<div class="keyboard" aria-label="Keyboard">
  {#each ROWS as row, r (r)}
    <div class="row">
      {#if r === 1}<span class="spacer"></span>{/if}
      {#each row as key (key)}
        <button
          type="button"
          class="key {status[key] ?? ''}"
          class:wide={key.length > 1}
          aria-label={key === 'backspace' ? 'delete' : key}
          onclick={() => onkey(key)}
        >
          {#if key === 'backspace'}⌫{:else}{key}{/if}
        </button>
      {/each}
      {#if r === 1}<span class="spacer"></span>{/if}
    </div>
  {/each}
</div>

<style>
  .keyboard {
    width: min(500px, 100%);
    margin: 0 auto;
    user-select: none;
  }
  .row {
    display: flex;
    gap: 6px;
    margin-bottom: 8px;
  }
  .spacer { flex: 0.5; }
  .key {
    flex: 1;
    height: 58px;
    border: 0;
    border-radius: 4px;
    background: var(--key-bg);
    color: var(--text);
    font: inherit;
    font-weight: 700;
    font-size: 0.9rem;
    text-transform: uppercase;
    cursor: pointer;
    padding: 0;
    transition: background-color 200ms;
    -webkit-tap-highlight-color: transparent;
  }
  .key.wide { flex: 1.5; font-size: 0.75rem; }
  .key.correct { background: var(--correct); color: #fff; }
  .key.present { background: var(--present); color: #fff; }
  .key.absent  { background: var(--absent); color: #fff; }
  .key:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
</style>
