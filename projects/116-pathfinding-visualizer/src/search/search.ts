import type { Grid } from '../grid/grid';
import { heuristicTo, type HeuristicName } from './heuristics';
import { IndexedHeap } from './indexedHeap';
import { routeTo, type Relaxation, type Trace } from './trace';

export { HEURISTICS, type HeuristicName } from './heuristics';

export const ALGORITHMS = ['bfs', 'dijkstra', 'astar'] as const;
export type AlgorithmName = (typeof ALGORITHMS)[number];

export interface SearchOptions {
  algorithm: AlgorithmName;
  /** Only A* uses this. */
  heuristic: HeuristicName;
  diagonal: boolean;
}

export function search(grid: Grid, options: SearchOptions): Trace {
  switch (options.algorithm) {
    case 'bfs':
      return breadthFirst(grid, options.diagonal);
    case 'dijkstra':
      // Dijkstra is A* with no idea where the goal is.
      return bestFirst(grid, options.diagonal, () => 0);
    case 'astar':
      return bestFirst(grid, options.diagonal, heuristicTo(grid, grid.goal, options.heuristic));
  }
}

/**
 * Breadth-first search: expands cells in the order they were discovered.
 * Finds a path with the fewest moves, and is blind to terrain cost.
 * O(V + E) time.
 */
function breadthFirst(grid: Grid, diagonal: boolean): Trace {
  const moves = new Float64Array(grid.size).fill(Infinity);
  const parent = new Int32Array(grid.size).fill(-1);
  const relaxations: Relaxation[] = [{ step: 0, cell: grid.start, parent: -1, g: 0 }];
  const queue = [grid.start];
  moves[grid.start] = 0;

  // `head` walks along the array instead of shift(), which would cost O(n) per cell.
  // Everything before it has been expanded, so the queue is also the expansion log.
  for (let head = 0; head < queue.length; ) {
    const cell = queue[head++]!;
    if (cell === grid.goal) return finish(grid, queue.slice(0, head), relaxations, parent, true);
    grid.forEachNeighbour(cell, diagonal, (next) => {
      if (moves[next] !== Infinity) return;
      moves[next] = moves[cell]! + 1;
      parent[next] = cell;
      relaxations.push({ step: head, cell: next, parent: cell, g: moves[next]! });
      queue.push(next);
    });
  }
  return finish(grid, queue, relaxations, parent, false);
}

/**
 * The loop shared by Dijkstra and A*: always expand the frontier cell with the
 * lowest f = g + h, where g is the cost so far and h estimates what is left.
 * O((V + E) log V) time.
 *
 * Expanded cells are final. That is correct when h is consistent (it never drops
 * by more than the cost of a move), as all heuristics here are unless Manhattan
 * is combined with diagonals; then the path found may not be the cheapest.
 */
function bestFirst(grid: Grid, diagonal: boolean, h: (cell: number) => number): Trace {
  const g = new Float64Array(grid.size).fill(Infinity);
  const parent = new Int32Array(grid.size).fill(-1);
  const closed = new Uint8Array(grid.size);
  const frontier = new IndexedHeap(grid.size);
  const relaxations: Relaxation[] = [{ step: 0, cell: grid.start, parent: -1, g: 0 }];
  const expanded: number[] = [];
  g[grid.start] = 0;
  frontier.set(grid.start, h(grid.start), h(grid.start));

  for (let cell = frontier.pop(); cell !== undefined; cell = frontier.pop()) {
    closed[cell] = 1;
    expanded.push(cell);
    if (cell === grid.goal) return finish(grid, expanded, relaxations, parent, true);
    const soFar = g[cell]!;
    grid.forEachNeighbour(cell, diagonal, (next, cost) => {
      const candidate = soFar + cost;
      if (closed[next] || candidate >= g[next]!) return;
      g[next] = candidate;
      parent[next] = cell!;
      relaxations.push({ step: expanded.length, cell: next, parent: cell!, g: candidate });
      // Equal f is common on open ground. Preferring the smaller h pushes
      // towards the goal instead of widening the search across every tie.
      frontier.set(next, candidate + h(next), h(next));
    });
  }
  return finish(grid, expanded, relaxations, parent, false);
}

function finish(
  grid: Grid,
  expanded: number[],
  relaxations: Relaxation[],
  parent: Int32Array,
  found: boolean,
): Trace {
  const path = found ? routeTo(grid.goal, parent) : null;
  return { expanded, relaxations, path, cost: path ? pathCost(grid, path) : Infinity };
}

/** Terrain cost of walking a path. The start is free, since it is never entered. */
export function pathCost(grid: Grid, path: readonly number[]): number {
  let total = 0;
  for (let i = 1; i < path.length; i++) {
    const from = path[i - 1]!;
    const to = path[i]!;
    const isDiagonal = grid.x(from) !== grid.x(to) && grid.y(from) !== grid.y(to);
    total += grid.cost(to) * (isDiagonal ? Math.SQRT2 : 1);
  }
  return total;
}
