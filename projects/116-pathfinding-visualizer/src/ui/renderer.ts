import { MUD, WALL, WATER, type Grid } from '../grid/grid';
import { CLOSED, FRONTIER, routeTo, type Snapshot } from '../search/trace';

const COLOURS = [
  'open', 'line', 'wall', 'mud', 'mud-mark', 'water', 'water-mark',
  'closed', 'frontier', 'path', 'path-edge', 'trail', 'start', 'goal', 'accent',
] as const;
type Colour = (typeof COLOURS)[number];

export interface Scene {
  grid: Grid;
  snapshot: Snapshot;
  /** The finished path, or null while the search is still running. */
  path: number[] | null;
  /** Keyboard cursor, or null when hidden. */
  cursor: number | null;
}

/** Draws a scene onto a canvas. It keeps no state about the search, only about the drawing surface. */
export class Renderer {
  private readonly canvas: HTMLCanvasElement;
  private readonly context: CanvasRenderingContext2D;
  private colours = {} as Record<Colour, string>;

  constructor(canvas: HTMLCanvasElement) {
    const context = canvas.getContext('2d');
    if (!context) throw new Error('This browser does not support the 2D canvas');
    this.canvas = canvas;
    this.context = context;
    this.readColours();
  }

  /** The palette lives in CSS so that the page and the canvas switch theme together. */
  readColours(): void {
    const style = getComputedStyle(document.documentElement);
    for (const name of COLOURS) this.colours[name] = style.getPropertyValue(`--${name}`).trim();
  }

  /** The cell under a point in client coordinates, clamped to the grid. */
  cellAt(grid: Grid, clientX: number, clientY: number): number {
    const box = this.canvas.getBoundingClientRect();
    const clamp = (value: number, limit: number) => Math.min(Math.max(Math.floor(value), 0), limit - 1);
    const left = box.left + this.canvas.clientLeft;
    const top = box.top + this.canvas.clientTop;
    return grid.index(
      clamp(((clientX - left) / this.canvas.clientWidth) * grid.width, grid.width),
      clamp(((clientY - top) / this.canvas.clientHeight) * grid.height, grid.height),
    );
  }

  draw({ grid, snapshot, path, cursor }: Scene): void {
    const { canvas, context, colours } = this;
    canvas.style.aspectRatio = `${grid.width} / ${grid.height}`;
    // Back the canvas with real device pixels so lines stay sharp on dense screens.
    const ratio = window.devicePixelRatio || 1;
    const width = Math.round(canvas.clientWidth * ratio);
    const height = Math.round((canvas.clientWidth * ratio * grid.height) / grid.width);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    // From here on, one unit is one cell.
    context.setTransform(width / grid.width, 0, 0, width / grid.width, 0, 0);
    context.fillStyle = colours.open;
    context.fillRect(0, 0, grid.width, grid.height);

    for (let cell = 0; cell < grid.size; cell++) {
      const x = grid.x(cell);
      const y = grid.y(cell);
      this.drawTerrain(grid, cell, x, y);
      if (snapshot.status[cell] === CLOSED) {
        context.globalAlpha = 0.5;
        context.fillStyle = colours.closed;
        context.fillRect(x, y, 1, 1);
        context.globalAlpha = 1;
      }
    }
    this.drawGridLines(grid);

    context.strokeStyle = colours.frontier;
    context.lineWidth = 0.16;
    for (let cell = 0; cell < grid.size; cell++) {
      if (snapshot.status[cell] === FRONTIER) context.strokeRect(grid.x(cell) + 0.12, grid.y(cell) + 0.12, 0.76, 0.76);
    }

    if (path) {
      this.drawRoute(grid, path, 0.42, colours['path-edge']);
      this.drawRoute(grid, path, 0.28, colours.path);
    } else if (snapshot.current !== -1) {
      // Mid-search: the best known route to the cell being expanded.
      this.drawRoute(grid, routeTo(snapshot.current, snapshot.parent), 0.14, colours.trail);
    }

    this.drawEnd(grid, grid.start, colours.start, 'S');
    this.drawEnd(grid, grid.goal, colours.goal, 'G');

    if (cursor !== null) {
      context.strokeStyle = colours.accent;
      context.lineWidth = 0.18;
      context.strokeRect(grid.x(cursor), grid.y(cursor), 1, 1);
    }
  }

  private drawTerrain(grid: Grid, cell: number, x: number, y: number): void {
    const { context, colours } = this;
    const terrain = grid.terrain(cell);
    if (terrain === WALL) {
      context.fillStyle = colours.wall;
      context.fillRect(x, y, 1, 1);
    } else if (terrain === MUD) {
      context.fillStyle = colours.mud;
      context.fillRect(x, y, 1, 1);
      // A texture as well as a colour, so terrain is readable without colour vision.
      context.fillStyle = colours['mud-mark'];
      for (const [dx, dy] of [[0.25, 0.3], [0.65, 0.2], [0.45, 0.7]] as const) {
        context.fillRect(x + dx, y + dy, 0.12, 0.12);
      }
    } else if (terrain === WATER) {
      context.fillStyle = colours.water;
      context.fillRect(x, y, 1, 1);
      context.strokeStyle = colours['water-mark'];
      context.lineWidth = 0.07;
      context.beginPath();
      context.moveTo(x + 0.15, y + 0.55);
      context.quadraticCurveTo(x + 0.33, y + 0.3, x + 0.5, y + 0.55);
      context.quadraticCurveTo(x + 0.67, y + 0.8, x + 0.85, y + 0.55);
      context.stroke();
    }
  }

  private drawGridLines(grid: Grid): void {
    const { context, colours } = this;
    context.strokeStyle = colours.line;
    context.lineWidth = 0.04;
    context.beginPath();
    for (let x = 1; x < grid.width; x++) {
      context.moveTo(x, 0);
      context.lineTo(x, grid.height);
    }
    for (let y = 1; y < grid.height; y++) {
      context.moveTo(0, y);
      context.lineTo(grid.width, y);
    }
    context.stroke();
  }

  private drawRoute(grid: Grid, cells: number[], width: number, colour: string): void {
    const { context } = this;
    context.strokeStyle = colour;
    context.lineWidth = width;
    context.lineJoin = 'round';
    context.lineCap = 'round';
    context.beginPath();
    for (const cell of cells) context.lineTo(grid.x(cell) + 0.5, grid.y(cell) + 0.5);
    context.stroke();
    context.lineJoin = 'miter';
  }

  private drawEnd(grid: Grid, cell: number, colour: string, letter: string): void {
    const { context } = this;
    const x = grid.x(cell) + 0.5;
    const y = grid.y(cell) + 0.5;
    context.fillStyle = colour;
    context.beginPath();
    context.arc(x, y, 0.47, 0, Math.PI * 2);
    context.fill();
    context.fillStyle = '#ffffff';
    context.font = '700 0.66px system-ui, sans-serif';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillText(letter, x, y + 0.04);
  }
}
