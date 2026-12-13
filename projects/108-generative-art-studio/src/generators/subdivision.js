// Recursive subdivision: split the canvas into rectangles, Mondrian-style.
// A classic divide-and-conquer recursion producing a (k-d-like) binary tree
// of axis-aligned regions whose leaves are the drawn tiles.

/**
 * Recursively split a rectangle. Returns the leaf rectangles.
 * Splits along the longer axis more often so tiles stay reasonably square.
 */
export function subdivide(rect, depth, { rng, minSize, splitChance }) {
  const { w, h } = rect;
  const canSplitX = w >= minSize * 2;
  const canSplitY = h >= minSize * 2;
  // Always split the first level so the canvas is never a single tile.
  const wantSplit = depth === 0 || rng.chance(splitChance);
  if (depth >= 12 || (!canSplitX && !canSplitY) || !wantSplit) return [rect];

  let vertical;
  if (canSplitX && canSplitY) vertical = rng.chance(w / (w + h));
  else vertical = canSplitX;

  // Cut position biased toward thirds/halves rather than uniform.
  const t = rng.pick([1 / 3, 1 / 2, 2 / 3, rng.range(0.3, 0.7)]);
  if (vertical) {
    const cut = Math.max(minSize, Math.min(w - minSize, w * t));
    return [
      ...subdivide({ x: rect.x, y: rect.y, w: cut, h }, depth + 1, { rng, minSize, splitChance }),
      ...subdivide({ x: rect.x + cut, y: rect.y, w: w - cut, h }, depth + 1, { rng, minSize, splitChance }),
    ];
  }
  const cut = Math.max(minSize, Math.min(h - minSize, h * t));
  return [
    ...subdivide({ x: rect.x, y: rect.y, w, h: cut }, depth + 1, { rng, minSize, splitChance }),
    ...subdivide({ x: rect.x, y: rect.y + cut, w, h: h - cut }, depth + 1, { rng, minSize, splitChance }),
  ];
}

export default {
  id: 'subdivision',
  name: 'Recursive Subdivision',
  description: 'Divide-and-conquer splitting into a grid of tiles.',
  params: [
    { key: 'splitChance', label: 'Split probability', min: 0.3, max: 0.95, step: 0.05, default: 0.75 },
    { key: 'minSize', label: 'Min tile (%)', min: 2, max: 25, step: 1, default: 6 },
    { key: 'border', label: 'Border (px)', min: 0, max: 16, step: 1, default: 6 },
    { key: 'fillRatio', label: 'Coloured tiles', min: 0, max: 1, step: 0.05, default: 0.35 },
  ],

  generate({ width, height, rng, palette, params }) {
    const minSize = (Math.min(width, height) * params.minSize) / 100;
    const tiles = subdivide({ x: 0, y: 0, w: width, h: height }, 0, {
      rng, minSize, splitChance: params.splitChance,
    });
    // Line colour: the darkest-looking palette colour (lowest luma).
    const luma = (hex) => {
      const n = parseInt(hex.slice(1), 16);
      return 0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255);
    };
    const line = [...palette.colors].sort((a, b) => luma(a) - luma(b))[0];
    const accents = palette.colors.filter((c) => c !== line);

    return tiles.map((t) => ({
      type: 'rect',
      x: t.x, y: t.y, w: t.w, h: t.h,
      fill: rng.chance(params.fillRatio) ? rng.pick(accents) : palette.background,
      stroke: params.border > 0 ? line : undefined,
      weight: params.border,
    }));
  },
};
