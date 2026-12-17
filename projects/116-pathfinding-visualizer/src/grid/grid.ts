/** Terrain codes. They double as indexes into TERRAINS. */
export const PLAIN = 0;
export const MUD = 1;
export const WATER = 2;
export const WALL = 3;

export type Terrain = typeof PLAIN | typeof MUD | typeof WATER | typeof WALL;

/** `cost` is the price of entering a cell. The cheapest cost must stay 1: the heuristics rely on it. */
export const TERRAINS: readonly { name: string; cost: number }[] = [
  { name: 'open', cost: 1 },
  { name: 'mud', cost: 4 },
  { name: 'water', cost: 10 },
  { name: 'wall', cost: Infinity },
];

export const MIN_SIDE = 5;
export const MAX_SIDE = 101;

const STRAIGHT = [[0, -1], [1, 0], [0, 1], [-1, 0]] as const;
const DIAGONAL = [[1, -1], [1, 1], [-1, 1], [-1, -1]] as const;

/**
 * A weighted grid with one start and one goal.
 *
 * Cells are addressed by a single index (y * width + x), which lets every
 * algorithm use flat typed arrays instead of maps keyed by coordinates.
 *
 * Invariant: start and goal are different cells, and neither is a wall. All
 * mutators return false and change nothing if they would break it.
 */
export class Grid {
  readonly width: number;
  readonly height: number;
  private readonly cells: Uint8Array;
  private startCell: number;
  private goalCell: number;

  constructor(width: number, height: number) {
    for (const side of [width, height]) {
      if (!Number.isInteger(side) || side < MIN_SIDE || side > MAX_SIDE) {
        throw new RangeError(`Grid sides must be whole numbers from ${MIN_SIDE} to ${MAX_SIDE}`);
      }
    }
    this.width = width;
    this.height = height;
    this.cells = new Uint8Array(width * height);
    const middle = Math.floor(height / 2);
    this.startCell = this.index(1, middle);
    this.goalCell = this.index(width - 2, middle);
  }

  get size(): number {
    return this.cells.length;
  }
  get start(): number {
    return this.startCell;
  }
  get goal(): number {
    return this.goalCell;
  }

  index(x: number, y: number): number {
    return y * this.width + x;
  }
  x(cell: number): number {
    return cell % this.width;
  }
  y(cell: number): number {
    return Math.floor(cell / this.width);
  }
  contains(x: number, y: number): boolean {
    return x >= 0 && y >= 0 && x < this.width && y < this.height;
  }

  terrain(cell: number): Terrain {
    return this.cells[cell] as Terrain;
  }
  /** Cost of stepping into a cell orthogonally. */
  cost(cell: number): number {
    return TERRAINS[this.cells[cell]!]!.cost;
  }
  isOpen(cell: number): boolean {
    return this.cells[cell] !== WALL;
  }

  paint(cell: number, terrain: Terrain): boolean {
    if (this.cells[cell] === terrain) return false;
    if (terrain === WALL && (cell === this.startCell || cell === this.goalCell)) return false;
    this.cells[cell] = terrain;
    return true;
  }

  moveStart(cell: number): boolean {
    if (!this.isOpen(cell) || cell === this.goalCell || cell === this.startCell) return false;
    this.startCell = cell;
    return true;
  }
  moveGoal(cell: number): boolean {
    if (!this.isOpen(cell) || cell === this.goalCell || cell === this.startCell) return false;
    this.goalCell = cell;
    return true;
  }

  /**
   * Calls `visit` for each cell reachable in one move, with the cost of that move.
   * A diagonal covers √2 times the distance, and is blocked if either cell
   * beside it is a wall, so that paths never squeeze through corners.
   */
  forEachNeighbour(cell: number, diagonal: boolean, visit: (next: number, cost: number) => void): void {
    const x = this.x(cell);
    const y = this.y(cell);
    for (const [dx, dy] of STRAIGHT) {
      if (!this.contains(x + dx, y + dy)) continue;
      const next = this.index(x + dx, y + dy);
      if (this.isOpen(next)) visit(next, this.cost(next));
    }
    if (!diagonal) return;
    for (const [dx, dy] of DIAGONAL) {
      if (!this.contains(x + dx, y + dy)) continue;
      const next = this.index(x + dx, y + dy);
      const clear = this.isOpen(this.index(x + dx, y)) && this.isOpen(this.index(x, y + dy));
      if (clear && this.isOpen(next)) visit(next, this.cost(next) * Math.SQRT2);
    }
  }

  clone(): Grid {
    const copy = new Grid(this.width, this.height);
    copy.cells.set(this.cells);
    copy.startCell = this.startCell;
    copy.goalCell = this.goalCell;
    return copy;
  }
}

/** Cells on a straight line between two cells (Bresenham), so fast strokes leave no gaps. */
export function lineBetween(grid: Grid, from: number, to: number): number[] {
  let x = grid.x(from);
  let y = grid.y(from);
  const endX = grid.x(to);
  const endY = grid.y(to);
  const dx = Math.abs(endX - x);
  const dy = -Math.abs(endY - y);
  const stepX = x < endX ? 1 : -1;
  const stepY = y < endY ? 1 : -1;
  let error = dx + dy;
  const cells: number[] = [];
  for (;;) {
    cells.push(grid.index(x, y));
    if (x === endX && y === endY) return cells;
    const doubled = 2 * error;
    if (doubled >= dy) {
      error += dy;
      x += stepX;
    }
    if (doubled <= dx) {
      error += dx;
      y += stepY;
    }
  }
}
