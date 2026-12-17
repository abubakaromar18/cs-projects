import { describe, expect, it } from 'vitest';
import { demoMap, maze, scatteredWalls, wildTerrain } from '../src/grid/generators';
import { Grid, lineBetween, MUD, PLAIN, WALL, WATER } from '../src/grid/grid';
import { pick, seededRandom } from '../src/grid/random';
import { decodeShare, encodeShare } from '../src/grid/shareLink';
import { search } from '../src/search/search';
import { options, randomGrid } from './helpers';

const SIZES = [[25, 15], [41, 21], [61, 31]] as const;
const terrainOf = (grid: Grid) => Array.from({ length: grid.size }, (_, cell) => grid.terrain(cell));

describe('Grid', () => {
  it('keeps the ends apart and off walls', () => {
    const grid = new Grid(10, 10);
    expect(grid.paint(grid.start, WALL)).toBe(false);
    expect(grid.moveStart(grid.goal)).toBe(false);
    expect(grid.moveGoal(grid.start)).toBe(false);
    grid.paint(0, WALL);
    expect(grid.moveGoal(0)).toBe(false);
    expect(grid.paint(grid.start, WATER)).toBe(true);
  });

  it('rejects unusable sizes', () => {
    for (const side of [4, 102, 7.5, NaN]) expect(() => new Grid(side, 10)).toThrow(RangeError);
  });

  it('clones independently', () => {
    const grid = new Grid(6, 6);
    const copy = grid.clone();
    grid.paint(0, MUD);
    grid.moveGoal(3);
    expect(copy.terrain(0)).toBe(PLAIN);
    expect(copy.goal).not.toBe(3);
  });

  it('draws unbroken lines between any two cells', () => {
    const grid = new Grid(20, 15);
    const random = seededRandom(10);
    for (let i = 0; i < 300; i++) {
      const from = pick(random, grid.size);
      const to = pick(random, grid.size);
      const line = lineBetween(grid, from, to);
      expect([line[0], line.at(-1)]).toEqual([from, to]);
      for (let k = 1; k < line.length; k++) {
        const dx = Math.abs(grid.x(line[k]!) - grid.x(line[k - 1]!));
        const dy = Math.abs(grid.y(line[k]!) - grid.y(line[k - 1]!));
        expect(Math.max(dx, dy)).toBe(1);
      }
    }
  });
});

describe('generators', () => {
  it.each(SIZES)('a %i x %i maze without loops is a spanning tree', (width, height) => {
    const grid = maze(width, height, seededRandom(11), 0);
    let open = 0;
    let links = 0;
    for (let cell = 0; cell < grid.size; cell++) {
      if (!grid.isOpen(cell)) continue;
      open++;
      grid.forEachNeighbour(cell, false, () => links++);
    }
    // Connected with exactly V - 1 edges (each link is seen from both sides).
    expect(links / 2).toBe(open - 1);
    const everywhere = grid.clone();
    everywhere.paint(0, PLAIN);
    everywhere.moveGoal(0); // An enclosed corner, so the search visits every open cell.
    expect(search(everywhere, options({ algorithm: 'bfs' })).expanded).toHaveLength(open);
  });

  it('a maze with loops opens extra walls', () => {
    const count = (loops: number) =>
      terrainOf(maze(41, 21, seededRandom(12), loops)).filter((code) => code === PLAIN).length;
    expect(count(0.2)).toBeGreaterThan(count(0));
  });

  it.each(SIZES)('every %i x %i map can be solved', (width, height) => {
    for (let seed = 0; seed < 25; seed++) {
      for (const grid of [
        demoMap(width, height),
        maze(width, height, seededRandom(seed)),
        scatteredWalls(width, height, seededRandom(seed)),
        wildTerrain(width, height, seededRandom(seed)),
      ]) {
        expect(search(grid, options()).path).not.toBeNull();
      }
    }
  });

  it.each(SIZES)('the %i x %i demo map separates the three algorithms', (width, height) => {
    const grid = demoMap(width, height);
    const [bfs, dijkstra, astar] = (['bfs', 'dijkstra', 'astar'] as const).map((algorithm) =>
      search(grid, options({ algorithm })),
    );
    expect(bfs!.path!.length).toBeLessThan(dijkstra!.path!.length);
    expect(bfs!.cost).toBeGreaterThan(dijkstra!.cost);
    expect(astar!.cost).toBe(dijkstra!.cost);
    expect(astar!.expanded.length).toBeLessThan(dijkstra!.expanded.length);
  });

  it('is reproducible from a seed', () => {
    const build = () => terrainOf(wildTerrain(25, 15, seededRandom(5)));
    expect(build()).toEqual(build());
  });
});

describe('share links', () => {
  it('round-trips random maps and settings', () => {
    const random = seededRandom(13);
    for (let i = 0; i < 200; i++) {
      const grid = randomGrid(random, [PLAIN, MUD, WATER, WALL]);
      const chosen = options({ algorithm: 'bfs', heuristic: 'octile', diagonal: i % 2 === 0 });
      const decoded = decodeShare(`#${encodeShare({ grid, options: chosen })}`)!;
      expect(decoded.options).toEqual(chosen);
      expect(decoded.grid).toEqual(grid);
    }
  });

  it('restores swapped ends', () => {
    const grid = new Grid(9, 9);
    const { start, goal } = grid;
    grid.moveStart(0);
    grid.moveGoal(start);
    grid.moveStart(goal);
    expect(decodeShare(encodeShare({ grid, options: options() }))!.grid).toEqual(grid);
  });

  it('rejects damaged links', () => {
    const good = encodeShare({ grid: new Grid(10, 5), options: options() });
    expect(decodeShare(good)).not.toBeNull();
    const change = (key: string, value: string) => {
      const params = new URLSearchParams(good);
      params.set(key, value);
      return params.toString();
    };
    const bad = [
      '',
      '#hello',
      change('size', '10x500'),
      change('size', '10x6'),
      change('map', '49o'),
      change('map', '99999o99999o'),
      change('map', '50z'),
      change('map', '50x'), // walls on both ends
      change('start', '50'),
      change('start', '-1'),
      change('start', new URLSearchParams(good).get('goal')!),
      change('algorithm', 'toString'),
      change('heuristic', ''),
    ];
    for (const link of bad) expect(decodeShare(link), link).toBeNull();
  });
});
