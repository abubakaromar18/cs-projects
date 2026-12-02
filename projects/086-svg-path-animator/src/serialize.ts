/** Turning normalised geometry back into a compact SVG `d` string. */

import type { Subpath } from "./normalize.js";

/** Round to `precision` decimals and drop trailing zeros ("12.50" → "12.5", "-0" → "0"). */
export function formatNumber(n: number, precision = 2): string {
  const f = Number(n.toFixed(precision));
  return Object.is(f, -0) ? "0" : String(f);
}

/** Serialise cubic subpaths as `M x y C ... Z`. */
export function toPathString(subpaths: Subpath[], precision = 2): string {
  const f = (n: number) => formatNumber(n, precision);
  const parts: string[] = [];
  for (const sub of subpaths) {
    const first = sub.segments[0];
    if (!first) continue;
    parts.push(`M${f(first[0].x)} ${f(first[0].y)}`);
    for (const [, c1, c2, p] of sub.segments) {
      parts.push(`C${f(c1.x)} ${f(c1.y)} ${f(c2.x)} ${f(c2.y)} ${f(p.x)} ${f(p.y)}`);
    }
    if (sub.closed) parts.push("Z");
  }
  return parts.join(" ");
}
