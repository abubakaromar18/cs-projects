import type { Grid } from '../grid/grid';

export const HEURISTICS = ['manhattan', 'octile', 'euclidean'] as const;
export type HeuristicName = (typeof HEURISTICS)[number];

/** Estimated cost between two cells that are dx columns and dy rows apart, assuming every cell costs 1. */
const ESTIMATES: Record<HeuristicName, (dx: number, dy: number) => number> = {
  // Exact distance on an open grid with four moves.
  manhattan: (dx, dy) => dx + dy,
  // Exact distance on an open grid with eight moves: diagonals first, then straight.
  octile: (dx, dy) => Math.max(dx, dy) + (Math.SQRT2 - 1) * Math.min(dx, dy),
  // Straight-line distance.
  euclidean: (dx, dy) => Math.hypot(dx, dy),
};

/** Fixes the goal, giving the h(cell) function that A* needs. */
export function heuristicTo(grid: Grid, goal: number, name: HeuristicName): (cell: number) => number {
  const goalX = grid.x(goal);
  const goalY = grid.y(goal);
  const estimate = ESTIMATES[name];
  return (cell) => estimate(Math.abs(grid.x(cell) - goalX), Math.abs(grid.y(cell) - goalY));
}

/**
 * A heuristic is admissible if it never overestimates, which is what guarantees
 * that A* finds a cheapest path. Manhattan counts a diagonal as 2 moves although
 * it costs only √2, so it loses the guarantee once diagonals are allowed.
 */
export function isAdmissible(name: HeuristicName, diagonal: boolean): boolean {
  return !(name === 'manhattan' && diagonal);
}
