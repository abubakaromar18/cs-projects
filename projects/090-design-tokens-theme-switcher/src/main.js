/**
 * Browser entry point: wires the ThemeManager to the radio group, the
 * Alt+T shortcut, the live contrast audit and the token swatches.
 */
import tokens from './tokens.js';
import { buildTheme, cssVarName } from './resolve.js';
import { auditTheme } from './contrast.js';
import { ThemeManager } from './theme-manager.js';

const root = document.documentElement;

// localStorage access itself can throw (blocked cookies), so guard it.
let storage = null;
try {
  storage = window.localStorage;
} catch {
  storage = null;
}

const manager = new ThemeManager({
  root,
  storage,
  matchMedia: window.matchMedia?.bind(window),
});

const radios = [...document.querySelectorAll('input[name="theme"]')];
const status = document.getElementById('theme-status');
const auditBody = document.getElementById('audit-body');
const auditTarget = document.getElementById('audit-target');
const swatches = document.getElementById('swatches');

// Resolved token maps are pure data, so compute them once.
const builtThemes = Object.fromEntries(
  Object.keys(tokens.themes).map((name) => [name, buildTheme(tokens, name)]),
);

function label(name) {
  return name.replace('-', ' ').replace(/^\w/, (c) => c.toUpperCase());
}

function renderAudit(theme) {
  const target = tokens.themeTargets[theme] ?? 'AA';
  auditTarget.textContent = `${label(theme)}: WCAG ${target}`;
  const rows = auditTheme(builtThemes[theme], tokens.contrastPairs, target);
  auditBody.replaceChildren(
    ...rows.map((r) => {
      const tr = document.createElement('tr');
      const sample = `<span class="sample" style="color:var(${cssVarName(r.fg)});background:var(${cssVarName(r.bg)});border:1px solid var(--color-border)">Aa</span>`;
      tr.innerHTML = `
        <td><code>${r.fg}</code></td>
        <td><code>${r.bg}</code></td>
        <td>${sample}</td>
        <td>${r.ratio.toFixed(2)}:1 <span class="muted">(≥ ${r.required})</span></td>
        <td class="${r.pass ? 'pass' : 'fail'}">${r.pass ? '✓' : '✗'} ${r.level}</td>`;
      return tr;
    }),
  );
}

function renderSwatches() {
  const computed = getComputedStyle(root);
  const colorPaths = [...builtThemes.light.keys()].filter((p) => p.startsWith('color.'));
  swatches.replaceChildren(
    ...colorPaths.map((path) => {
      const name = cssVarName(path);
      const li = document.createElement('li');
      li.innerHTML = `<span class="chip" style="background:var(${name})"></span>
        <span><code>${name}</code><span class="value">${computed.getPropertyValue(name).trim()}</span></span>`;
      return li;
    }),
  );
}

function render({ preference, theme }) {
  for (const radio of radios) radio.checked = radio.value === preference;
  status.textContent = preference === 'system'
    ? `Following system: ${label(theme)}.`
    : `${label(theme)} theme.`;
  renderAudit(theme);
  renderSwatches();
}

manager.subscribe(render);
render({ preference: manager.preference, theme: manager.theme });

for (const radio of radios) {
  radio.addEventListener('change', () => manager.setPreference(radio.value));
}

document.addEventListener('keydown', (event) => {
  if (event.altKey && event.code === 'KeyT') {
    event.preventDefault();
    manager.cycle();
  }
});

// Keep tabs in sync: a change in one tab fires `storage` in the others.
window.addEventListener('storage', (event) => {
  if (event.key === manager.storageKey) {
    manager.preference = manager.readStored() ?? 'system';
    manager.apply();
  }
});
