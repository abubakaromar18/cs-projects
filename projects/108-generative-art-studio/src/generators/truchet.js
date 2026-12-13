// Truchet tiles: a grid of square tiles, each holding two quarter-circle
// arcs in one of two orientations. Purely local random choices combine
// into long continuous meandering paths — emergent global structure.

export default {
  id: 'truchet',
  name: 'Truchet Tiles',
  description: 'Randomly rotated arc tiles that join into winding paths.',
  params: [
    { key: 'cells', label: 'Cells across', min: 4, max: 60, step: 1, default: 16 },
    { key: 'bias', label: 'Orientation bias', min: 0, max: 1, step: 0.05, default: 0.5 },
    { key: 'weight', label: 'Stroke (% of tile)', min: 2, max: 45, step: 1, default: 18 },
    { key: 'colorByRow', label: 'Gradient rows (0/1)', min: 0, max: 1, step: 1, default: 0 },
  ],

  generate({ width, height, rng, palette, params }) {
    const size = width / params.cells;
    const rows = Math.ceil(height / size);
    const weight = (size * params.weight) / 100;
    const commands = [];
    const HALF_PI = Math.PI / 2;

    for (let row = 0; row < rows; row++) {
      for (let col = 0; col < params.cells; col++) {
        const x = col * size;
        const y = row * size;
        const flipped = rng.chance(params.bias);
        const stroke = params.colorByRow
          ? palette.colors[row % palette.colors.length]
          : rng.pick(palette.colors);
        const r = size / 2;
        // Orientation A joins top-left & bottom-right corners;
        // orientation B is A rotated by 90 degrees.
        const arcs = flipped
          ? [
              { cx: x + size, cy: y, start: HALF_PI, stop: Math.PI },
              { cx: x, cy: y + size, start: -HALF_PI, stop: 0 },
            ]
          : [
              { cx: x, cy: y, start: 0, stop: HALF_PI },
              { cx: x + size, cy: y + size, start: Math.PI, stop: Math.PI + HALF_PI },
            ];
        for (const a of arcs) {
          commands.push({ type: 'arc', x: a.cx, y: a.cy, r, start: a.start, stop: a.stop, stroke, weight });
        }
      }
    }
    return commands;
  },
};
