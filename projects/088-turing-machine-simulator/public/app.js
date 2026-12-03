/**
 * Browser UI: renders the tape around the head, a state × symbol rule
 * table with the active transition highlighted, and step/run controls.
 * All simulation logic lives in src/ and is shared with the CLI and tests.
 */
import { TuringMachine, Status } from '/src/machine.js';
import { parseMachine, WILDCARD } from '/src/parser.js';
import { EXAMPLES } from '/src/examples.js';

const $ = (id) => document.getElementById(id);
const VISIBLE_RADIUS = 10; // cells shown on each side of the head
const MOVE_NAME = { [-1]: 'L', 0: 'S', 1: 'R' };

let tm = null;
let timer = null;

// ---------- setup ----------
for (const [key, ex] of Object.entries(EXAMPLES)) {
  $('example').add(new Option(ex.title, key));
}
$('example').addEventListener('change', () => loadExample($('example').value));
$('source').addEventListener('input', debounce(rebuild, 250));
$('input').addEventListener('change', rebuild);
$('reset').addEventListener('click', rebuild);
$('step').addEventListener('click', () => { stop(); doStep(); });
$('run').addEventListener('click', () => (timer ? stop() : start()));
$('finish').addEventListener('click', () => { stop(); if (tm) { tm.run(1_000_000); render(); } });
$('speed').addEventListener('input', () => { if (timer) { stop(); start(); } });

loadExample(Object.keys(EXAMPLES)[0]);

// ---------- machine lifecycle ----------
function loadExample(key) {
  const ex = EXAMPLES[key];
  $('source').value = ex.source;
  $('input').value = ex.input;
  $('description').textContent = ex.description;
  rebuild();
}

/** Re-parse the program and reset onto the current input. */
function rebuild() {
  stop();
  try {
    tm = new TuringMachine(parseMachine($('source').value), $('input').value);
    $('error').textContent = '';
  } catch (e) {
    tm = null;
    $('error').textContent = e.message;
  }
  render();
}

function doStep() {
  if (!tm) return;
  const t = tm.step();
  if (!t || tm.halted) stop(); // stop first so render() disables the controls
  render(t);
}

function start() {
  if (!tm || tm.halted) return;
  const fps = Number($('speed').value);
  timer = setInterval(() => {
    doStep();
    if (tm && tm.steps >= 1_000_000 && !tm.halted) {
      tm.status = Status.LIMIT; // safety valve for non-halting machines
      stop();
      render();
    }
  }, 1000 / fps);
  $('run').textContent = 'Pause';
}

function stop() {
  clearInterval(timer);
  timer = null;
  $('run').textContent = 'Run';
}

// ---------- rendering ----------
function render(transition = null) {
  const halted = !tm || tm.halted || tm.status === Status.LIMIT;
  $('step').disabled = halted;
  $('run').disabled = halted && !timer;
  $('finish').disabled = halted;

  if (!tm) {
    $('tape').replaceChildren();
    $('rules').replaceChildren();
    $('status').textContent = 'error';
    $('status').className = 'badge rejected';
    return;
  }

  $('state').textContent = tm.state;
  $('steps').textContent = tm.steps;
  $('head').textContent = tm.head;
  $('status').textContent = tm.status;
  $('status').className = `badge ${tm.status}`;
  $('last').textContent = transition
    ? `δ(${transition.state}, ${transition.read}) = (${transition.next}, ${transition.write}, ${MOVE_NAME[transition.move]})`
    : tm.haltReason ?? ' ';

  renderTape(transition);
  renderRules();
}

function renderTape(transition) {
  const cells = [];
  for (let pos = tm.head - VISIBLE_RADIUS; pos <= tm.head + VISIBLE_RADIUS; pos++) {
    const sym = tm.tape.read(pos);
    const el = document.createElement('div');
    el.className = 'cell';
    if (sym === tm.spec.blank) el.classList.add('blank');
    if (pos === tm.head) el.classList.add('active');
    if (transition && pos === transition.head) el.classList.add('written');
    el.textContent = sym;
    const idx = document.createElement('small');
    idx.textContent = pos;
    el.append(idx);
    cells.push(el);
  }
  $('tape').replaceChildren(...cells);
}

/** Rows are states, columns are tape symbols; each cell shows "write move next". */
function renderRules() {
  const { spec } = tm;
  const symbols = [...spec.alphabet].sort();
  const hasWildcard = [...spec.rules.values()].some((m) => m.has(WILDCARD));
  if (hasWildcard) symbols.push(WILDCARD);

  const current = tm.halted ? null : tm.lookup(tm.state, tm.tape.read(tm.head));
  const table = $('rules');
  const head = `<tr><th>state</th>${symbols.map((s) => `<th>${esc(s)}</th>`).join('')}</tr>`;
  const rows = [...spec.states].map((state) => {
    const cls = spec.accept.has(state) ? 'halt-accept' : spec.reject.has(state) ? 'halt-reject' : '';
    const byRead = spec.rules.get(state) ?? new Map();
    const tds = symbols.map((sym) => {
      const r = byRead.get(sym);
      if (!r) return '<td></td>';
      const active = r === current ? ' class="current"' : '';
      return `<td${active}>${esc(r.write)} ${MOVE_NAME[r.move]} ${esc(r.next)}</td>`;
    });
    const marker = state === tm.state ? '▶ ' : '';
    return `<tr><th class="${cls}">${marker}${esc(state)}</th>${tds.join('')}</tr>`;
  });
  table.innerHTML = head + rows.join('');
}

// ---------- helpers ----------
function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}
