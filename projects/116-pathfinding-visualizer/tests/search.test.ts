import { describe, expect, it } from 'vitest';
import { Grid, MUD, PLAIN, WALL, WATER, type Terrain } from '../src/grid/grid';
import { seededRandom } from '../src/grid/random';
import { heuristicTo, HEURISTICS, isAdmissible } from '../src/search/heuristics';
import { ALGORITHMS, search } from '../src/search/search';
import { options, parse, randomGrid, trueCosts } from './helpers';

const MIXED: Terrain[] = [PLAIN, PLAIN, PLAIN, MUD, WATER, WALL];
const ROUNDS = 300;

describe('known maps', () => {
  const detour = parse(`
    .......
    .www...
    Swww..G
    .www...
    .......`);

  it('BFS takes the fewest moves, straight through the water', () => {
    const { path, cost } = search(detour, options({ algorithm: 'bfs' }));
    expect(path).toHaveLength(7);
    expect(cost).toBe(33);
  });

  it.each(['dijkstra', 'astar'] as const)('%s walks around the water', (algorithm) => {
    const { path, cost } = search(detour, options({ algorithm }));
    expect(path).toHaveLength(11);
    expect(cost).toBe(10);
  });

  it.each(ALGORITHMS)('%s reports an enclosed goal after trying every reachable cell', (algorithm) => {
    const grid = parse(`
      S...#.
      ....#G
      ....#.
      ....#.
      ....#.`);
    const trace = search(grid, options({ algorithm }));
    expect(trace.path).toBeNull();
    expect(trace.cost).toBe(Infinity);
    expect(trace.expanded).toHaveLength(20);
  });

  it.each(ALGORITHMS)('%s does not cut corners diagonally', (algorithm) => {
    const grid = parse(`
      S#...
      .G...
      .....
      .....
      .....`);
    const { path } = search(grid, options({ algorithm, diagonal: true, heuristic: 'octile' }));
    expect(path).toEqual([0, 5, 6]);
  });

  it('A* goes straight to the goal on open ground', () => {
    const grid = new Grid(41, 21);
    expect(search(grid, options()).expanded).toHaveLength(39);
    expect(search(grid, options({ algorithm: 'dijkstra' })).expanded.length).toBeGreaterThan(600);
  });

  it('Manhattan with diagonals can miss the cheapest path, as the page warns', () => {
    const random = seededRandom(1);
    let worse = 0;
    for (let i = 0; i < ROUNDS; i++) {
      const grid = randomGrid(random, MIXED);
      const found = search(grid, options({ diagonal: true })).cost;
      if (found > search(grid, options({ diagonal: true, algorithm: 'dijkstra' })).cost + 1e-9) worse++;
    }
    expect(isAdmissible('manhattan', true)).toBe(false);
    expect(worse).toBeGreaterThan(0);
  });
});

describe.each([false, true])('random maps, diagonal = %s', (diagonal) => {
  const heuristics = HEURISTICS.filter((name) => isAdmissible(name, diagonal));

  it('Dijkstra and A* match the Bellman-Ford cost', () => {
    const random = seededRandom(2);
    let reachable = 0;
    for (let i = 0; i < ROUNDS; i++) {
      const grid = randomGrid(random, MIXED);
      const expected = trueCosts(grid, diagonal)[grid.goal]!;
      if (expected < Infinity) reachable++;
      for (const choice of [options({ algorithm: 'dijkstra' }), ...heuristics.map((heuristic) => options({ heuristic }))]) {
        const { cost, path } = search(grid, { ...choice, diagonal });
        if (expected === Infinity) expect(path).toBeNull();
        else expect(cost).toBeCloseTo(expected, 8);
      }
    }
    // Guards against a generator change that makes the test pass on blocked maps only.
    expect(reachable).toBeGreaterThan(ROUNDS / 2);
  });

  it('BFS finds the fewest moves', () => {
    const random = seededRandom(3);
    for (let i = 0; i < ROUNDS; i++) {
      const grid = randomGrid(random, MIXED);
      const { path } = search(grid, options({ algorithm: 'bfs', diagonal }));
      expect(path ? path.length - 1 : Infinity).toBe(trueCosts(grid, diagonal, true)[grid.goal]);
    }
  });

  it('paths are unbroken, and every trace is well formed', () => {
    const random = seededRandom(4);
    for (let i = 0; i < ROUNDS; i++) {
      const grid = randomGrid(random, MIXED);
      for (const algorithm of ALGORITHMS) {
        const { path, expanded, relaxations } = search(grid, options({ algorithm, diagonal, heuristic: 'octile' }));
        expect(expanded[0]).toBe(grid.start);
        expect(new Set(expanded).size).toBe(expanded.length);
        for (let r = 1; r < relaxations.length; r++) {
          const { step, parent } = relaxations[r]!;
          expect(step).toBeGreaterThanOrEqual(relaxations[r - 1]!.step);
          expect(parent).toBe(expanded[step - 1]);
        }
        if (!path) continue;
        expect(path[0]).toBe(grid.start);
        expect(path.at(-1)).toBe(grid.goal);
        for (let p = 1; p < path.length; p++) {
          const neighbours: number[] = [];
          grid.forEachNeighbour(path[p - 1]!, diagonal, (next) => neighbours.push(next));
          expect(neighbours).toContain(path[p]);
        }
      }
    }
  });

  it('admissible heuristics never overestimate, and are consistent', () => {
    const random = seededRandom(5);
    for (let i = 0; i < 60; i++) {
      const grid = randomGrid(random, MIXED);
      const fromStart = trueCosts(grid, diagonal);
      for (const name of heuristics) {
        const toStart = heuristicTo(grid, grid.start, name);
        for (let cell = 0; cell < grid.size; cell++) {
          expect(toStart(cell)).toBeLessThanOrEqual(fromStart[cell]! + 1e-9);
          grid.forEachNeighbour(cell, diagonal, (next, cost) => {
            expect(toStart(cell)).toBeLessThanOrEqual(cost + toStart(next) + 1e-9);
          });
        }
      }
    }
  });
});

it('A* with a consistent heuristic never expands a cell that Dijkstra does not', () => {
  // A* only expands cells with g + h <= C, so g < C for all but the goal, and
  // Dijkstra expands every such cell. Four-way Manhattan keeps the sums exact.
  const random = seededRandom(6);
  for (let i = 0; i < ROUNDS; i++) {
    const grid = randomGrid(random, MIXED);
    const dijkstra = new Set(search(grid, options({ algorithm: 'dijkstra' })).expanded);
    for (const cell of search(grid, options()).expanded) expect(dijkstra.has(cell)).toBe(true);
  }
});
