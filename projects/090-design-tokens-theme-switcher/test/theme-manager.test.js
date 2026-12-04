import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ThemeManager, resolveTheme, nextPreference, PREFERENCES, STORAGE_KEY } from '../src/theme-manager.js';

/** Minimal fakes for the three browser dependencies. */
function fakeRoot() {
  return { dataset: {} };
}
function fakeStorage(initial = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
  };
}
function fakeMedia({ dark = false, contrast = false } = {}) {
  const lists = {
    '(prefers-color-scheme: dark)': makeList(dark),
    '(prefers-contrast: more)': makeList(contrast),
  };
  function makeList(matches) {
    const listeners = new Set();
    return {
      matches,
      addEventListener: (_, fn) => listeners.add(fn),
      removeEventListener: (_, fn) => listeners.delete(fn),
      set(value) {
        this.matches = value;
        for (const fn of listeners) fn({ matches: value });
      },
      listeners,
    };
  }
  const matchMedia = (q) => lists[q];
  matchMedia.dark = lists['(prefers-color-scheme: dark)'];
  matchMedia.contrast = lists['(prefers-contrast: more)'];
  return matchMedia;
}

test('resolveTheme: explicit choice wins, then contrast, then dark, then light', () => {
  const both = { prefersDark: true, prefersMoreContrast: true };
  assert.equal(resolveTheme('light', both), 'light');
  assert.equal(resolveTheme('system', both), 'high-contrast');
  assert.equal(resolveTheme('system', { prefersDark: true }), 'dark');
  assert.equal(resolveTheme('system', {}), 'light');
  assert.equal(resolveTheme('system'), 'light');
});

test('nextPreference cycles through all preferences', () => {
  let p = 'system';
  const seen = [];
  for (let i = 0; i < PREFERENCES.length; i++) seen.push((p = nextPreference(p)));
  assert.deepEqual(seen, ['light', 'dark', 'high-contrast', 'system']);
});

test('defaults to system and applies the OS theme to the root', () => {
  const root = fakeRoot();
  const m = new ThemeManager({ root, storage: fakeStorage(), matchMedia: fakeMedia({ dark: true }) });
  assert.equal(m.preference, 'system');
  assert.equal(root.dataset.theme, 'dark');
  assert.equal(root.dataset.themePreference, 'system');
});

test('restores a saved preference and ignores garbage values', () => {
  const root = fakeRoot();
  new ThemeManager({ root, storage: fakeStorage({ [STORAGE_KEY]: 'high-contrast' }) });
  assert.equal(root.dataset.theme, 'high-contrast');

  const root2 = fakeRoot();
  new ThemeManager({ root: root2, storage: fakeStorage({ [STORAGE_KEY]: 'neon' }) });
  assert.equal(root2.dataset.theme, 'light');
});

test('setPreference persists explicit choices and clears storage for system', () => {
  const storage = fakeStorage();
  const m = new ThemeManager({ root: fakeRoot(), storage });
  m.setPreference('dark');
  assert.equal(storage.getItem(STORAGE_KEY), 'dark');
  m.setPreference('system');
  assert.equal(storage.getItem(STORAGE_KEY), null);
  assert.throws(() => m.setPreference('sepia'), RangeError);
});

test('follows OS changes only while the preference is system', () => {
  const root = fakeRoot();
  const media = fakeMedia();
  const m = new ThemeManager({ root, matchMedia: media });
  assert.equal(root.dataset.theme, 'light');

  media.dark.set(true);
  assert.equal(root.dataset.theme, 'dark');
  media.contrast.set(true);
  assert.equal(root.dataset.theme, 'high-contrast');

  m.setPreference('light');
  media.contrast.set(false);
  media.dark.set(true);
  assert.equal(root.dataset.theme, 'light');
});

test('notifies subscribers with previous theme; unsubscribe and destroy work', () => {
  const media = fakeMedia();
  const m = new ThemeManager({ root: fakeRoot(), matchMedia: media });
  const events = [];
  const off = m.subscribe((s) => events.push(s));
  m.setPreference('dark');
  m.cycle(); // dark -> high-contrast
  assert.deepEqual(events, [
    { preference: 'dark', theme: 'dark', previous: 'light' },
    { preference: 'high-contrast', theme: 'high-contrast', previous: 'dark' },
  ]);
  off();
  m.setPreference('light');
  assert.equal(events.length, 2);

  m.destroy();
  assert.equal(media.dark.listeners.size, 0);
  assert.equal(media.contrast.listeners.size, 0);
});

test('survives storage that throws (private mode, blocked cookies)', () => {
  const broken = {
    getItem() { throw new Error('SecurityError'); },
    setItem() { throw new Error('QuotaExceededError'); },
    removeItem() { throw new Error('SecurityError'); },
  };
  const root = fakeRoot();
  const m = new ThemeManager({ root, storage: broken });
  assert.equal(root.dataset.theme, 'light');
  m.setPreference('dark');
  assert.equal(root.dataset.theme, 'dark');
});

test('works with no storage and no matchMedia at all', () => {
  const root = fakeRoot();
  const m = new ThemeManager({ root });
  m.setPreference('high-contrast');
  assert.equal(root.dataset.theme, 'high-contrast');
});
