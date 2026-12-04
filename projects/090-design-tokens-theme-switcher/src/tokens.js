/**
 * Design tokens: the single source of truth for every colour, size and
 * timing value in the UI.
 *
 * The tokens are organised in three tiers, the same layering used by most
 * production design systems:
 *
 *   1. primitives  – raw values with no meaning attached ("blue 600").
 *   2. base        – theme-independent semantic tokens (spacing, radii, type).
 *   3. themes      – semantic colour tokens per theme ("text", "accent").
 *
 * Components only ever use tier 2 and 3 tokens (as CSS custom properties),
 * so swapping a theme is just swapping one set of variable values.
 *
 * A string of the form "{path.to.token}" is an alias. Aliases may also be
 * embedded inside a larger value, e.g. "0 0 0 3px {color.focus}".
 */

export const primitives = {
  gray: {
    0: '#ffffff',
    50: '#f8fafc',
    100: '#f1f5f9',
    200: '#e2e8f0',
    300: '#cbd5e1',
    500: '#64748b',
    600: '#475569',
    700: '#334155',
    800: '#1e293b',
    900: '#0f172a',
    950: '#020617',
    1000: '#000000',
  },
  blue: { 300: '#93c5fd', 400: '#60a5fa', 600: '#2563eb', 700: '#1d4ed8' },
  green: { 400: '#4ade80', 700: '#15803d' },
  red: { 400: '#f87171', 700: '#b91c1c' },
  amber: { 300: '#fcd34d', 800: '#92400e' },
  yellow: { 300: '#fde047' },
  cyan: { 300: '#67e8f9' },
};

/** Theme-independent tokens. Themes may override any of these. */
export const base = {
  space: { 1: '0.25rem', 2: '0.5rem', 3: '0.75rem', 4: '1rem', 6: '1.5rem', 8: '2rem' },
  radius: { sm: '4px', md: '8px', lg: '14px', pill: '999px' },
  font: {
    body: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
    mono: "ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace",
    'size-sm': '0.875rem',
    'size-md': '1rem',
    'size-lg': '1.25rem',
    'size-xl': '1.75rem',
  },
  border: { width: '1px' },
  focus: { width: '3px', ring: '0 0 0 {focus.width} {color.focus}' },
  shadow: { card: '0 1px 2px rgb(15 23 42 / 0.06), 0 4px 12px rgb(15 23 42 / 0.08)' },
  motion: { duration: '180ms', easing: 'cubic-bezier(0.2, 0, 0, 1)' },
};

/** Semantic colour tokens (plus overrides) for each theme. */
export const themes = {
  light: {
    color: {
      bg: '{gray.50}',
      surface: '{gray.0}',
      'surface-raised': '{gray.0}',
      text: '{gray.900}',
      'text-muted': '{gray.600}',
      border: '{gray.200}',
      'border-strong': '{gray.500}',
      accent: '{blue.700}',
      'on-accent': '{gray.0}',
      link: '{color.accent}',
      focus: '{blue.600}',
      success: '{green.700}',
      danger: '{red.700}',
      warning: '{amber.800}',
    },
  },
  dark: {
    color: {
      bg: '{gray.950}',
      surface: '{gray.900}',
      'surface-raised': '{gray.800}',
      text: '{gray.50}',
      'text-muted': '{gray.300}',
      border: '{gray.700}',
      'border-strong': '{gray.500}',
      accent: '{blue.400}',
      'on-accent': '{gray.950}',
      link: '{blue.300}',
      focus: '{blue.400}',
      success: '{green.400}',
      danger: '{red.400}',
      warning: '{amber.300}',
    },
    shadow: { card: '0 1px 2px rgb(0 0 0 / 0.4), 0 4px 16px rgb(0 0 0 / 0.35)' },
  },
  'high-contrast': {
    color: {
      bg: '{gray.1000}',
      surface: '{gray.1000}',
      'surface-raised': '{gray.1000}',
      text: '{gray.0}',
      'text-muted': '{gray.200}',
      border: '{gray.0}',
      'border-strong': '{gray.0}',
      accent: '{yellow.300}',
      'on-accent': '{gray.1000}',
      link: '{cyan.300}',
      focus: '{yellow.300}',
      success: '{green.400}',
      danger: '{red.400}',
      warning: '{amber.300}',
    },
    // High contrast is about more than colour: thicker strokes, no subtle
    // shadows (they vanish on black) and no decorative motion.
    border: { width: '2px' },
    focus: { width: '4px' },
    shadow: { card: 'none' },
    motion: { duration: '0ms' },
  },
};

/** WCAG conformance target each theme must meet. */
export const themeTargets = {
  light: 'AA',
  dark: 'AA',
  'high-contrast': 'AAA',
};

/**
 * Foreground/background pairs that must be legible in every theme.
 * kind "text" uses the text thresholds (WCAG 1.4.3 / 1.4.6);
 * kind "ui" uses the non-text thresholds (WCAG 1.4.11) for borders/focus.
 */
export const contrastPairs = [
  { fg: 'color.text', bg: 'color.bg', kind: 'text' },
  { fg: 'color.text', bg: 'color.surface', kind: 'text' },
  { fg: 'color.text', bg: 'color.surface-raised', kind: 'text' },
  { fg: 'color.text-muted', bg: 'color.surface', kind: 'text' },
  { fg: 'color.text-muted', bg: 'color.bg', kind: 'text' },
  { fg: 'color.on-accent', bg: 'color.accent', kind: 'text' },
  { fg: 'color.link', bg: 'color.surface', kind: 'text' },
  { fg: 'color.success', bg: 'color.surface', kind: 'text' },
  { fg: 'color.danger', bg: 'color.surface', kind: 'text' },
  { fg: 'color.warning', bg: 'color.surface', kind: 'text' },
  { fg: 'color.accent', bg: 'color.surface', kind: 'ui' },
  { fg: 'color.border-strong', bg: 'color.surface', kind: 'ui' },
  { fg: 'color.focus', bg: 'color.bg', kind: 'ui' },
  { fg: 'color.focus', bg: 'color.surface', kind: 'ui' },
];

export const tokens = { primitives, base, themes, themeTargets, contrastPairs };
export default tokens;
