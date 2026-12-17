import { lineBetween, type Grid, type Terrain } from '../grid/grid';

export interface GridInputHost {
  readonly grid: Grid;
  readonly tool: Terrain;
  cellAt(clientX: number, clientY: number): number;
  /** Called once before the first change of a stroke, so that a stroke is one undo step. */
  beginEdit(): void;
  /** Called after each change. */
  edited(): void;
  /** The cell under the pointer or keyboard cursor, or null when there is none. */
  point(cell: number | null, source: 'pointer' | 'keyboard'): void;
}

type Stroke = { pointerId: number; last: number; moving: 'start' | 'goal' | null; changed: boolean };

/** Turns pointer and keyboard events on the canvas into edits of the grid. */
export function attachGridInput(canvas: HTMLCanvasElement, host: GridInputHost): void {
  let stroke: Stroke | null = null;
  let cursor: number | null = null;

  /** Runs one edit, taking the undo copy first but only if the edit does something. */
  const edit = (changesGrid: (grid: Grid) => boolean, continuing: boolean): boolean => {
    if (!continuing) {
      if (!changesGrid(host.grid.clone())) return false;
      host.beginEdit();
    }
    const changed = changesGrid(host.grid);
    if (changed) host.edited();
    return changed;
  };

  const strokeTo = (cell: number) => {
    if (!stroke) return;
    const { last, moving } = stroke;
    stroke.last = cell;
    const changed = edit((grid) => {
      if (moving === 'start') return grid.moveStart(cell);
      if (moving === 'goal') return grid.moveGoal(cell);
      let any = false;
      for (const at of lineBetween(grid, last, cell)) any = grid.paint(at, host.tool) || any;
      return any;
    }, stroke.changed);
    stroke.changed ||= changed;
  };

  canvas.addEventListener('pointerdown', (event) => {
    if (stroke || event.button !== 0) return;
    const cell = host.cellAt(event.clientX, event.clientY);
    const { start, goal } = host.grid;
    const moving = cell === start ? 'start' : cell === goal ? 'goal' : null;
    stroke = { pointerId: event.pointerId, last: cell, moving, changed: false };
    canvas.setPointerCapture(event.pointerId);
    strokeTo(cell);
  });

  canvas.addEventListener('pointermove', (event) => {
    const cell = host.cellAt(event.clientX, event.clientY);
    if (stroke?.pointerId === event.pointerId && cell !== stroke.last) strokeTo(cell);
    if (!stroke) {
      const isEnd = cell === host.grid.start || cell === host.grid.goal;
      canvas.style.cursor = isEnd ? 'grab' : '';
    }
    host.point(cell, 'pointer');
  });

  const endStroke = (event: PointerEvent) => {
    if (stroke?.pointerId === event.pointerId) stroke = null;
  };
  canvas.addEventListener('pointerup', endStroke);
  canvas.addEventListener('pointercancel', endStroke);
  canvas.addEventListener('pointerleave', () => host.point(null, 'pointer'));

  const ARROWS: Record<string, [number, number]> = {
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
  };

  canvas.addEventListener('keydown', (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const { grid } = host;
    // A map change can shrink the grid under the cursor.
    if (cursor === null || cursor >= grid.size) cursor = grid.start;
    const at = cursor;
    const arrow = ARROWS[event.key];
    if (arrow) {
      const x = grid.x(at) + arrow[0];
      const y = grid.y(at) + arrow[1];
      if (grid.contains(x, y)) cursor = grid.index(x, y);
    } else if (event.key === ' ') {
      edit((target) => target.paint(at, host.tool), false);
    } else if (event.key.toLowerCase() === 's') {
      edit((target) => target.moveStart(at), false);
    } else if (event.key.toLowerCase() === 'g') {
      edit((target) => target.moveGoal(at), false);
    } else {
      return;
    }
    event.preventDefault();
    host.point(cursor, 'keyboard');
  });

  canvas.addEventListener('blur', () => {
    cursor = null;
    host.point(null, 'keyboard');
  });
}
