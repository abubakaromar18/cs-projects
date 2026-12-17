/** "At this step, a better way to reach `cell` was found: through `parent`, at cost `g`." */
export interface Relaxation {
  step: number;
  cell: number;
  parent: number;
  g: number;
}

/**
 * A complete recording of one search.
 *
 * The searches run to the end at once and only log what changed. Playback is
 * then a matter of choosing how much of the log to apply, so it can go
 * backwards or jump anywhere without running the search again.
 *
 * Step 0 is the state before the first expansion; step k is after the k-th.
 */
export interface Trace {
  /** Cells in the order they were expanded. */
  expanded: number[];
  /** In order of step. */
  relaxations: Relaxation[];
  /** Start to goal inclusive, or null if the goal cannot be reached. */
  path: number[] | null;
  /** Terrain cost of the path; Infinity without one. */
  cost: number;
}

export const UNSEEN = 0;
export const FRONTIER = 1;
export const CLOSED = 2;

/** What the algorithm knew at one moment. */
export interface Snapshot {
  status: Uint8Array;
  /** Best known cost from the start, or Infinity. For BFS this counts moves. */
  g: Float64Array;
  /** Previous cell on the best known route, or -1. */
  parent: Int32Array;
  /** The cell expanded by this step, or -1 at step 0. */
  current: number;
}

/** Rebuilds the state after `step` expansions by replaying that much of the log. */
export function snapshotAt(trace: Trace, step: number, gridSize: number): Snapshot {
  const status = new Uint8Array(gridSize);
  const g = new Float64Array(gridSize).fill(Infinity);
  const parent = new Int32Array(gridSize).fill(-1);
  for (const change of trace.relaxations) {
    if (change.step > step) break;
    status[change.cell] = FRONTIER;
    g[change.cell] = change.g;
    parent[change.cell] = change.parent;
  }
  // Second, because an expanded cell was always relaxed earlier.
  for (let i = 0; i < step; i++) status[trace.expanded[i]!] = CLOSED;
  return { status, g, parent, current: step > 0 ? trace.expanded[step - 1]! : -1 };
}

/** Follows parent links back from a cell, returning the route from the start. */
export function routeTo(cell: number, parent: Int32Array): number[] {
  const route: number[] = [];
  for (let at = cell; at !== -1; at = parent[at]!) route.push(at);
  return route.reverse();
}
