// Colour palettes and small colour utilities.

export const PALETTES = {
  ember: { background: '#1b1420', colors: ['#f6bd60', '#f28482', '#e76f51', '#f5cac3', '#84a59d'] },
  tide: { background: '#0b1d2a', colors: ['#90e0ef', '#00b4d8', '#0077b6', '#caf0f8', '#48cae4'] },
  meadow: { background: '#f4f1de', colors: ['#3d405b', '#81b29a', '#e07a5f', '#f2cc8f', '#2a9d8f'] },
  bauhaus: { background: '#f2efe6', colors: ['#d62828', '#003049', '#fcbf49', '#1d1d1d', '#eae2b7'] },
  neon: { background: '#0d0221', colors: ['#ff2a6d', '#05d9e8', '#d1f7ff', '#ff6c11', '#a239ca'] },
  ink: { background: '#faf7f0', colors: ['#111111', '#333333', '#555555', '#8a8a8a', '#b03a2e'] },
};

export const PALETTE_NAMES = Object.keys(PALETTES);

/** Look up a palette by name, or pick one with the given Random. */
export function getPalette(name, rng) {
  if (name && PALETTES[name]) return { name, ...PALETTES[name] };
  const chosen = rng.pick(PALETTE_NAMES);
  return { name: chosen, ...PALETTES[chosen] };
}

/** "#rrggbb" (or "#rgb") -> {r, g, b} with 0..255 channels. */
export function hexToRgb(hex) {
  let h = hex.replace('#', '');
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  if (!/^[0-9a-f]{6}$/i.test(h)) throw new Error(`Invalid hex colour: ${hex}`);
  const n = parseInt(h, 16);
  return { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255 };
}

/** {r, g, b} -> "#rrggbb", clamping and rounding each channel. */
export function rgbToHex({ r, g, b }) {
  const c = (v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0');
  return `#${c(r)}${c(g)}${c(b)}`;
}

/** Linear interpolation between two hex colours, t in [0, 1]. */
export function mixHex(a, b, t) {
  const ca = hexToRgb(a);
  const cb = hexToRgb(b);
  return rgbToHex({
    r: ca.r + (cb.r - ca.r) * t,
    g: ca.g + (cb.g - ca.g) * t,
    b: ca.b + (cb.b - ca.b) * t,
  });
}

/** Sample a continuous gradient through all palette colours, t in [0, 1]. */
export function gradientAt(colors, t) {
  if (colors.length === 1) return colors[0];
  const clamped = Math.max(0, Math.min(1, t));
  const scaled = clamped * (colors.length - 1);
  const i = Math.min(Math.floor(scaled), colors.length - 2);
  return mixHex(colors[i], colors[i + 1], scaled - i);
}
