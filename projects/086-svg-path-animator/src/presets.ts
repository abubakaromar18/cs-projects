/**
 * Example shapes in a 200×200 viewBox. They deliberately use different
 * command families (arcs, H/V, polygons, cubics, Q/T, S, multiple subpaths)
 * so the morph engine is exercised on mixed input.
 */

import { formatNumber } from "./serialize.js";

/** Regular star polygon with `points` tips, built with plain L commands. */
export function starPath(cx: number, cy: number, outer: number, inner: number, points = 5): string {
  const parts: string[] = [];
  for (let i = 0; i < points * 2; i++) {
    const r = i % 2 === 0 ? outer : inner;
    const a = -Math.PI / 2 + (i * Math.PI) / points; // start pointing straight up
    const x = formatNumber(cx + r * Math.cos(a));
    const y = formatNumber(cy + r * Math.sin(a));
    parts.push(`${i === 0 ? "M" : "L"}${x} ${y}`);
  }
  return parts.join(" ") + " Z";
}

export const PRESETS: Record<string, string> = {
  circle: "M100 30 A70 70 0 1 1 100 170 A70 70 0 1 1 100 30 Z",
  square: "M40 40 H160 V160 H40 Z",
  triangle: "M100 28 L172 158 L28 158 Z",
  star: starPath(100, 105, 78, 32),
  heart:
    "M100 170 C40 125 18 95 28 62 C38 30 80 24 100 56 C120 24 162 30 172 62 C182 95 160 125 100 170 Z",
  blob: "M100 28 Q165 30 168 95 T110 170 Q45 172 34 115 T100 28 Z",
  wave: "M20 100 C45 40 75 40 100 100 S155 160 180 100",
  rings: "M100 40 a60 60 0 1 0 0.01 0 Z M100 75 a25 25 0 1 1 -0.01 0 Z",
};
