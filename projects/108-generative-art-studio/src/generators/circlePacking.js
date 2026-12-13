// Circle packing: greedily place non-overlapping circles by rejection
// sampling. A uniform spatial hash grid makes each overlap test touch only
// nearby circles instead of every circle placed so far (O(1) vs O(n)).

export class SpatialGrid {
  constructor(width, height, cellSize) {
    this.cellSize = cellSize;
    this.cols = Math.max(1, Math.ceil(width / cellSize));
    this.rows = Math.max(1, Math.ceil(height / cellSize));
    this.cells = Array.from({ length: this.cols * this.rows }, () => []);
  }

  _cellIndex(cx, cy) {
    return cy * this.cols + cx;
  }

  _clampCol(c) {
    return Math.max(0, Math.min(this.cols - 1, c));
  }

  _clampRow(r) {
    return Math.max(0, Math.min(this.rows - 1, r));
  }

  /** Insert a circle into every cell its bounding box covers. */
  insert(circle) {
    const c0 = this._clampCol(Math.floor((circle.x - circle.r) / this.cellSize));
    const c1 = this._clampCol(Math.floor((circle.x + circle.r) / this.cellSize));
    const r0 = this._clampRow(Math.floor((circle.y - circle.r) / this.cellSize));
    const r1 = this._clampRow(Math.floor((circle.y + circle.r) / this.cellSize));
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) this.cells[this._cellIndex(c, r)].push(circle);
    }
  }

  /** True if a circle at (x, y, r) plus padding would overlap any stored circle. */
  collides(x, y, r, padding = 0) {
    const reach = r + padding;
    const c0 = this._clampCol(Math.floor((x - reach) / this.cellSize));
    const c1 = this._clampCol(Math.floor((x + reach) / this.cellSize));
    const r0 = this._clampRow(Math.floor((y - reach) / this.cellSize));
    const r1 = this._clampRow(Math.floor((y + reach) / this.cellSize));
    for (let row = r0; row <= r1; row++) {
      for (let col = c0; col <= c1; col++) {
        for (const o of this.cells[this._cellIndex(col, row)]) {
          const min = o.r + r + padding;
          const dx = o.x - x;
          const dy = o.y - y;
          if (dx * dx + dy * dy < min * min) return true;
        }
      }
    }
    return false;
  }
}

/** Pure packing routine, exported separately so it can be tested directly. */
export function packCircles({ width, height, rng, attempts, minR, maxR, padding }) {
  const grid = new SpatialGrid(width, height, maxR * 2);
  const circles = [];
  for (let i = 0; i < attempts; i++) {
    const x = rng.range(0, width);
    const y = rng.range(0, height);
    // Try the largest radius that fits here, shrinking toward minR. Starting
    // from a random max keeps the size distribution varied.
    let r = rng.range(minR, maxR);
    while (r >= minR) {
      const inside = x - r >= 0 && x + r <= width && y - r >= 0 && y + r <= height;
      if (inside && !grid.collides(x, y, r, padding)) {
        const circle = { x, y, r };
        circles.push(circle);
        grid.insert(circle);
        break;
      }
      r *= 0.8;
    }
  }
  return circles;
}

export default {
  id: 'circles',
  name: 'Circle Packing',
  description: 'Non-overlapping circles found by rejection sampling.',
  params: [
    { key: 'attempts', label: 'Attempts', min: 200, max: 20000, step: 100, default: 6000 },
    { key: 'maxRadius', label: 'Max radius (%)', min: 2, max: 25, step: 0.5, default: 10 },
    { key: 'minRadius', label: 'Min radius (%)', min: 0.2, max: 3, step: 0.1, default: 0.6 },
    { key: 'padding', label: 'Gap (px)', min: 0, max: 12, step: 0.5, default: 2 },
    { key: 'rings', label: 'Max inner rings', min: 0, max: 6, step: 1, default: 3 },
  ],

  generate({ width, height, rng, palette, params }) {
    const s = Math.min(width, height) / 100;
    const maxR = Math.max(params.maxRadius, params.minRadius) * s;
    const minR = params.minRadius * s;
    const circles = packCircles({
      width, height, rng, attempts: params.attempts, minR, maxR, padding: params.padding,
    });

    const commands = [];
    for (const c of circles) {
      commands.push({ type: 'circle', x: c.x, y: c.y, r: c.r, fill: rng.pick(palette.colors) });
      // Concentric rings give larger circles some texture.
      const rings = c.r > minR * 4 ? rng.int(0, params.rings) : 0;
      for (let k = 1; k <= rings; k++) {
        commands.push({
          type: 'circle', x: c.x, y: c.y, r: c.r * (1 - k / (rings + 1)),
          stroke: palette.background, weight: Math.max(0.5, c.r * 0.04),
        });
      }
    }
    return commands;
  },
};
