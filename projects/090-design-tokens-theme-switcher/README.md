# Design Tokens Theme Switcher

Light, dark and high-contrast theming driven entirely by **CSS custom properties** that are generated from a single **design-token** file. A small, dependency-free JavaScript layer picks the theme (your choice, or the OS preference), remembers it, and keeps the page in sync. A **WCAG contrast audit** runs at build time, in the tests and live in the page, so a theme that isn't legible can't ship.

Plain CSS + JavaScript (ES modules). No frameworks, no bundler, no npm dependencies.

## Features

- **Three-tier tokens** (primitives → base → per-theme semantic tokens) in `src/tokens.js`, with `{alias}` references, including aliases inside larger values (`0 0 0 {focus.width} {color.focus}`)
- **Generator** that compiles tokens to `styles/tokens.css`; components in `styles/app.css` use only `var(--…)`, never literal colours
- **Theme switcher** with four preferences (System, Light, Dark, High contrast), built from real radio buttons, plus an <kbd>Alt</kbd>+<kbd>T</kbd> shortcut
- **System mode** follows `prefers-color-scheme` and `prefers-contrast` live, and more contrast beats dark
- **No flash of the wrong theme**: a tiny inline script sets `data-theme` before first paint
- **Works without JS**: CSS media queries pick a theme from OS settings when `data-theme` is absent
- **Persistence** in `localStorage` that tolerates blocked or full storage, and **cross-tab sync** through the `storage` event
- **High contrast goes beyond colour**: 2px borders, 4px focus rings, no shadows, no motion
- **Contrast audit**: light/dark must meet WCAG AA and high contrast must meet AAA for 14 required foreground/background pairs. The build refuses to write CSS that fails.
- `color-scheme` set per theme, so native controls and scrollbars match; transitions are turned off under `prefers-reduced-motion`

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Tree flattening (recursive traversal of nested objects) | `flatten()` in `src/resolve.js` |
| Reference resolution as graph traversal: DFS with memoisation | `resolveAll()` |
| Cycle detection with an explicit visiting stack (`a -> b -> c -> a`) | `resolveAll()` / `TokenError` |
| Scoped lookup (local scope shadows outer scope, like variable lookup in a compiler) | theme tokens before primitives |
| Code generation: data model → CSS text | `generateCss()`, `scripts/build-css.js` |
| Colour science: gamma decoding (sRGB → linear) and luminance weighting | `src/contrast.js` |
| Precedence and the CSS cascade (`data-theme` > media queries; contrast query last) | `styles/tokens.css` |
| Dependency injection for testability (DOM, storage and `matchMedia` are fakes in tests) | `src/theme-manager.js` |
| Observer pattern (subscribe/unsubscribe, media query listeners) | `ThemeManager` |
| Build-time invariants and "generated file is up to date" checks | `npm run check`, `test/tokens.test.js` |

## Project layout

```
src/
  tokens.js         primitives, base tokens, themes, WCAG targets, required pairs
  resolve.js        flatten, deep-merge, alias resolution, CSS generation
  contrast.js       colour parsing, relative luminance, contrast ratio, audit
  theme-manager.js  preference → theme, persistence, OS-change tracking
  main.js           browser wiring: switcher, shortcut, live audit, swatches
scripts/
  build-css.js      tokens.js → styles/tokens.css (runs the audit first)
  serve.js          tiny static server bound to 127.0.0.1
styles/
  tokens.css        GENERATED, do not edit
  app.css           component styles (variables only)
test/               node:test suites (31 tests)
index.html          demo page
```

## Build, run and test

Requires Node.js 18 or newer (22 recommended for the test glob).

```bash
npm run build   # audit contrast + regenerate styles/tokens.css
npm start       # build, then serve at http://localhost:5173
npm test        # run all tests
npm run check   # CI: fail if tokens.css is stale or a theme fails contrast
```

ES modules don't load from `file://`, so use `npm start` (or any static server) rather than double-clicking `index.html`.

## Example output

```
$ npm run build
light          target AA   14/14 pairs pass  (lowest 4.76:1)
dark           target AA   14/14 pairs pass  (lowest 3.75:1)
high-contrast  target AAA  14/14 pairs pass  (lowest 7.59:1)
Wrote …/styles/tokens.css
```

The lowest dark ratio (3.75:1) is a *UI* pair (strong border on surface), whose AA threshold is 3:1. All text pairs are at least 4.5:1.

Break a token, e.g. set `light.color.text-muted` to `{gray.300}`, and the build stops:

```
light          target AA   12/14 pairs pass  (lowest 1.42:1)
  ✗ color.text-muted on color.surface: 1.48:1 < 4.5:1
  ✗ color.text-muted on color.bg: 1.42:1 < 4.5:1

2 contrast failure(s); tokens.css not written.
```

Point `light.color.accent` at `{color.link}` (which already aliases the accent) and the cycle is caught with the whole chain:

```
TokenError: Circular alias: color.accent -> color.link -> color.accent
```

Generated CSS (excerpt):

```css
:root,
[data-theme="light"] {
  color-scheme: light;
  --space-1: 0.25rem;
  …
  --focus-ring: 0 0 0 3px #2563eb;
  --color-text: #0f172a;
}

@media (prefers-contrast: more) {
  :root:not([data-theme]) {
    color-scheme: dark;
    --border-width: 2px;
    --color-accent: #fde047;
    …
  }
}
```

## How the contrast maths works

For each sRGB channel `c` in 0–1, linearise it: `c ≤ 0.04045 ? c/12.92 : ((c+0.055)/1.055)^2.4`.
Relative luminance is `L = 0.2126 R + 0.7152 G + 0.0722 B`. The contrast ratio is `(L_light + 0.05) / (L_dark + 0.05)`, which runs from 1:1 up to 21:1 (black on white).

| Level | Normal text | Large text | UI components |
|---|---|---|---|
| AA  | 4.5 | 3   | 3 |
| AAA | 7   | 4.5 | 4.5 (house rule; WCAG has no AAA for non-text) |

## Possible extensions

- Read and write the W3C Design Tokens Community Group format (`$value` / `$type`) and export tokens to other platforms (iOS, Android, Tailwind config)
- Switch the colour maths to APCA (the proposed WCAG 3 contrast model) and compare results with WCAG 2
- Add a "dim" or sepia theme, or let users build a custom accent colour with a live contrast check
- Generate palettes in OKLCH so lightness steps look perceptually even
- Visual regression tests: screenshot each theme with Playwright and diff the images
- Add a `forced-colors` (Windows High Contrast Mode) stylesheet using system colour keywords
