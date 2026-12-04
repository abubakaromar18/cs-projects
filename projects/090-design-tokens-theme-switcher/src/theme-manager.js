/**
 * ThemeManager: turns a user *preference* ("system", "light", "dark",
 * "high-contrast") into an effective *theme*, applies it to the document
 * root, remembers it, and follows OS changes while the preference is
 * "system".
 *
 * Every browser dependency (root element, storage, matchMedia) is injected,
 * so the class is fully testable in Node with tiny fakes.
 */

export const THEMES = ['light', 'dark', 'high-contrast'];
export const PREFERENCES = ['system', ...THEMES];
export const STORAGE_KEY = 'theme-preference';

/**
 * Pure resolution rule. Accessibility needs outrank aesthetics, so an OS
 * request for more contrast beats an OS request for dark mode.
 */
export function resolveTheme(preference, { prefersDark = false, prefersMoreContrast = false } = {}) {
  if (THEMES.includes(preference)) return preference;
  if (prefersMoreContrast) return 'high-contrast';
  return prefersDark ? 'dark' : 'light';
}

/** Cycle to the next preference (used by the keyboard shortcut). */
export function nextPreference(current) {
  const i = PREFERENCES.indexOf(current);
  return PREFERENCES[(i + 1) % PREFERENCES.length];
}

const QUERIES = {
  dark: '(prefers-color-scheme: dark)',
  contrast: '(prefers-contrast: more)',
};

export class ThemeManager {
  /**
   * @param {object}   opts
   * @param {Element}  opts.root        element that receives data-theme (usually <html>)
   * @param {Storage}  [opts.storage]   localStorage-like; failures are tolerated
   * @param {Function} [opts.matchMedia] window.matchMedia-like
   */
  constructor({ root, storage = null, matchMedia = null, storageKey = STORAGE_KEY }) {
    this.root = root;
    this.storage = storage;
    this.storageKey = storageKey;
    this.listeners = new Set();
    this.media = matchMedia
      ? { dark: matchMedia(QUERIES.dark), contrast: matchMedia(QUERIES.contrast) }
      : null;
    this.onMediaChange = () => {
      if (this.preference === 'system') this.apply();
    };
    if (this.media) {
      for (const mql of Object.values(this.media)) mql.addEventListener?.('change', this.onMediaChange);
    }
    this.preference = this.readStored() ?? 'system';
    this.theme = null;
    this.apply();
  }

  /** Read the saved preference; storage can be missing, full or blocked. */
  readStored() {
    try {
      const value = this.storage?.getItem(this.storageKey);
      return PREFERENCES.includes(value) ? value : null;
    } catch {
      return null;
    }
  }

  /** Current OS signals (all false when matchMedia is unavailable). */
  systemSignals() {
    return {
      prefersDark: Boolean(this.media?.dark.matches),
      prefersMoreContrast: Boolean(this.media?.contrast.matches),
    };
  }

  setPreference(preference) {
    if (!PREFERENCES.includes(preference)) {
      throw new RangeError(`Unknown preference "${preference}". Expected one of: ${PREFERENCES.join(', ')}`);
    }
    this.preference = preference;
    try {
      if (preference === 'system') this.storage?.removeItem(this.storageKey);
      else this.storage?.setItem(this.storageKey, preference);
    } catch {
      /* private mode / quota: the theme still applies for this page view */
    }
    this.apply();
  }

  cycle() {
    this.setPreference(nextPreference(this.preference));
  }

  /** Write the effective theme to the DOM and notify listeners if it changed. */
  apply() {
    const theme = resolveTheme(this.preference, this.systemSignals());
    this.root.dataset.theme = theme;
    this.root.dataset.themePreference = this.preference;
    const previous = this.theme;
    this.theme = theme;
    const state = { preference: this.preference, theme, previous };
    for (const fn of this.listeners) fn(state);
    return state;
  }

  /** Subscribe to changes; returns an unsubscribe function. */
  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  destroy() {
    if (this.media) {
      for (const mql of Object.values(this.media)) mql.removeEventListener?.('change', this.onMediaChange);
    }
    this.listeners.clear();
  }
}
