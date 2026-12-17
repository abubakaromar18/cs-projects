import { Grid, MUD, PLAIN, WALL, WATER, type Terrain } from '../src/grid/grid';
import { pick, type Random } from '../src/grid/random';
import type { SearchOptions } from '../src/search/search';

/** Builds a grid from a drawing: `.` open, `m` mud, `w` water, `#` wall, `S` start, `G` goal. */
export function parse(drawing: string): Grid {
  const rows = drawing.trim().split('\n').map((row) => row.trim());
  const grid = new Grid(rows[0]!.length, rows.length);
  const text = rows.join('');
  // Two passes, so the ends never block each other from moving.
  const start = text.indexOf('S');
  const goal = text.indexOf('G');
  if (grid.goal === start) grid.moveGoal(goal);
  grid.moveStart(start);
  grid.moveGoal(goal);
  const codes: Record<string, Terrain> = { m: MUD, w: WATER, '#': WALL };
  [...text].forEach((letter, cell) => grid.paint(cell, codes[letter] ?? PLAIN));
  return grid;
}

export function randomGrid(random: Random, terrains: readonly Terrain[]): Grid {
  const grid = new Grid(5 + pick(random, 10), 5 + pick(random, 8));
  grid.moveStart(pick(random, grid.size));
  grid.moveGoal(pick(random, grid.size));
  for (let cell = 0; cell < grid.size; cell++) grid.paint(cell, terrains[pick(random, terrains.length)]!);
  return grid;
}

export function options(changes: Partial<SearchOptions> = {}): SearchOptions {
  return { algorithm: 'astar', heuristic: 'manhattan', diagonal: false, ...changes };
}

/**
 * Cheapest cost from the start to every cell by Bellman-Ford: relax every edge
 * until nothing changes. Slow, but shares no logic with the code under test.
 */
export function trueCosts(grid: Grid, diagonal: boolean, unitCosts = false): number[] {
  const best = new Array<number>(grid.size).fill(Infinity);
  best[grid.start] = 0;
  for (let changed = true; changed; ) {
    changed = false;
    for (let cell = 0; cell < grid.size; cell++) {
      if (best[cell] === Infinity) continue;
      grid.forEachNeighbour(cell, diagonal, (next, cost) => {
        const candidate = best[cell]! + (unitCosts ? 1 : cost);
        if (candidate < best[next]! - 1e-12) {
          best[next] = candidate;
          changed = true;
        }
      });
    }
  }
  return best;
}
