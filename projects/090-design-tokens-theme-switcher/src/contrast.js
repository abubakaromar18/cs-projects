/**
 * WCAG 2.x colour-contrast maths.
 *
 * Contrast ratio = (L1 + 0.05) / (L2 + 0.05), where L is the relative
 * luminance of the lighter (L1) and darker (L2) colour. Luminance is a
 * weighted sum of the *linearised* sRGB channels, because sRGB values are
 * gamma-encoded and the eye is far more sensitive to green than blue.
 */

/** Parse #rgb, #rrggbb or rgb(r g b) / rgb(r, g, b) into [r, g, b] (0-255). */
export function parseColor(input) {
  const s = String(input).trim().toLowerCase();
  let m = s.match(/^#([0-9a-f]{3})$/);
  if (m) return [...m[1]].map((c) => parseInt(c + c, 16));
  m = s.match(/^#([0-9a-f]{6})$/);
  if (m) return [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16));
  m = s.match(/^rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})/);
  if (m) {
    const rgb = m.slice(1, 4).map(Number);
    if (rgb.every((v) => v <= 255)) return rgb;
  }
  throw new TypeError(`Unsupported colour: "${input}"`);
}

/** sRGB channel (0-255) -> linear-light value (0-1). */
function linearize(channel) {
  const c = channel / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

/** Relative luminance per WCAG 2.x: 0 for black, 1 for white. */
export function relativeLuminance(color) {
  const [r, g, b] = parseColor(color).map(linearize);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Contrast ratio between two colours, from 1 (identical) to 21 (black/white). */
export function contrastRatio(a, b) {
  const la = relativeLuminance(a);
  const lb = relativeLuminance(b);
  const [hi, lo] = la >= lb ? [la, lb] : [lb, la];
  return (hi + 0.05) / (lo + 0.05);
}

/** Minimum ratios by conformance level and content kind. */
export const THRESHOLDS = {
  AA: { text: 4.5, large: 3, ui: 3 },
  AAA: { text: 7, large: 4.5, ui: 4.5 },
};
// WCAG has no AAA level for non-text contrast; we use 4.5 as a stricter
// house rule so high-contrast borders and focus rings stand out.

/** Highest level a ratio achieves for the given kind: "AAA", "AA" or "Fail". */
export function wcagLevel(ratio, kind = 'text') {
  if (ratio >= THRESHOLDS.AAA[kind]) return 'AAA';
  if (ratio >= THRESHOLDS.AA[kind]) return 'AA';
  return 'Fail';
}

/**
 * Check every required pair in a resolved theme against a target level.
 * Returns one row per pair, with `pass` telling whether the target is met.
 */
export function auditTheme(flat, pairs, target = 'AA') {
  return pairs.map(({ fg, bg, kind }) => {
    const fgValue = flat.get(fg);
    const bgValue = flat.get(bg);
    if (fgValue === undefined || bgValue === undefined) {
      throw new Error(`Audit pair references missing token: ${fgValue === undefined ? fg : bg}`);
    }
    const ratio = contrastRatio(fgValue, bgValue);
    const required = THRESHOLDS[target][kind];
    return {
      fg,
      bg,
      kind,
      fgValue,
      bgValue,
      ratio: Math.round(ratio * 100) / 100,
      required,
      level: wcagLevel(ratio, kind),
      pass: ratio >= required,
    };
  });
}
