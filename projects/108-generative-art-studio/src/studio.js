// Studio UI: wires the controls, URL hash and p5 canvas together.
// p5 is loaded globally from a CDN script tag and used in *instance mode*
// so it never pollutes the global namespace.

import { GENERATORS, getGenerator, buildScene, encodeState, decodeState } from './scene.js';
import { PALETTE_NAMES } from './palettes.js';
import { randomSeed } from './rng.js';
import { progressiveRenderer } from './render.js';
import { sceneToSvg } from './svg.js';

const SIZE = 800;
const $ = (sel) => document.querySelector(sel);

const state = decodeState(location.hash);
if (!state.seed) state.seed = randomSeed();

const ui = {
  generator: $('#generator'),
  description: $('#description'),
  seed: $('#seed'),
  palette: $('#palette'),
  params: $('#params'),
  status: $('#status'),
};

// ---- Controls --------------------------------------------------------------

function populateStaticControls() {
  for (const g of GENERATORS) ui.generator.add(new Option(g.name, g.id));
  ui.palette.add(new Option('Random (from seed)', ''));
  for (const name of PALETTE_NAMES) ui.palette.add(new Option(name, name));
}

function buildParamSliders() {
  const gen = getGenerator(state.generator);
  ui.description.textContent = gen.description;
  ui.params.replaceChildren();
  for (const p of gen.params) {
    const id = `param-${p.key}`;
    const row = document.createElement('div');
    row.className = 'param';
    row.innerHTML = `
      <label for="${id}">${p.label}<output id="${id}-out"></output></label>
      <input type="range" id="${id}" min="${p.min}" max="${p.max}" step="${p.step}">`;
    const input = row.querySelector('input');
    const out = row.querySelector('output');
    input.value = state.params[p.key];
    out.textContent = input.value;
    input.addEventListener('input', () => {
      out.textContent = input.value;
      state.params[p.key] = Number(input.value);
      scheduleRender();
    });
    ui.params.append(row);
  }
}

function syncControls() {
  ui.generator.value = state.generator;
  ui.seed.value = state.seed;
  ui.palette.value = state.palette || '';
  buildParamSliders();
}

// ---- Rendering -------------------------------------------------------------

let instance = null;
let step = null;
let scene = null;
let pending = null;

/** Debounce re-renders while a slider is being dragged. */
function scheduleRender() {
  clearTimeout(pending);
  pending = setTimeout(render, 120);
}

function render() {
  history.replaceState(null, '', `#${encodeState(state)}`);
  const t0 = performance.now();
  scene = buildScene({ ...state, width: SIZE, height: SIZE });
  const ms = (performance.now() - t0).toFixed(0);
  ui.status.textContent = `${scene.commands.length} shapes · palette “${scene.palette.name}” · generated in ${ms} ms`;
  step = progressiveRenderer(instance, scene);
  instance.loop();
}

if (typeof window.p5 !== 'function') {
  ui.status.textContent = 'Could not load p5.js from the CDN — check your connection. (SVG export via `npm run render` still works offline.)';
  throw new Error('p5.js not loaded');
}

instance = new window.p5((p) => {
  p.setup = () => {
    p.pixelDensity(Math.min(2, window.devicePixelRatio || 1));
    p.createCanvas(SIZE, SIZE).parent('canvas-holder');
    p.noLoop();
    render();
  };
  p.draw = () => {
    if (!step) return;
    const { done } = step();
    if (done) p.noLoop();
  };
  p.keyPressed = (e) => {
    if (e && e.target && e.target.tagName === 'INPUT') return;
    if (p.key === ' ' || p.key === 'r') newSeed();
    if (p.key === 's') savePng();
    return false;
  };
});

// ---- Actions ---------------------------------------------------------------

function newSeed() {
  state.seed = randomSeed();
  ui.seed.value = state.seed;
  render();
}

function savePng() {
  instance.saveCanvas(`${state.generator}-${state.seed}`, 'png');
}

function exportSvg() {
  const blob = new Blob([sceneToSvg(scene)], { type: 'image/svg+xml' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${state.generator}-${state.seed}.svg`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

async function copyLink() {
  try {
    await navigator.clipboard.writeText(location.href);
    ui.status.textContent = 'Link copied — anyone opening it sees this exact piece.';
  } catch {
    ui.status.textContent = location.href;
  }
}

populateStaticControls();
syncControls();

ui.generator.addEventListener('change', () => {
  state.generator = ui.generator.value;
  state.params = decodeState(`g=${state.generator}`).params; // reset to defaults
  buildParamSliders();
  render();
});
ui.seed.addEventListener('change', () => {
  state.seed = ui.seed.value.trim() || randomSeed();
  render();
});
ui.palette.addEventListener('change', () => {
  state.palette = ui.palette.value || null;
  render();
});
$('#randomize').addEventListener('click', newSeed);
$('#save-png').addEventListener('click', savePng);
$('#save-svg').addEventListener('click', exportSvg);
$('#copy-link').addEventListener('click', copyLink);
window.addEventListener('hashchange', () => {
  Object.assign(state, decodeState(location.hash));
  if (!state.seed) state.seed = randomSeed();
  syncControls();
  render();
});
