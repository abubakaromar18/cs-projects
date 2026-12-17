import { describe, expect, it } from 'vitest';
import { PLAIN, MUD, WALL, WATER } from '../src/grid/grid';
import { pick, seededRandom } from '../src/grid/random';
import { IndexedHeap } from '../src/search/indexedHeap';
import { ALGORITHMS, search } from '../src/search/search';
import { CLOSED, FRONTIER, routeTo, snapshotAt, UNSEEN } from '../src/search/trace';
import { Player } from '../src/ui/player';
import { options, parse, randomGrid } from './helpers';

describe('IndexedHeap', () => {
  it('breaks equal priorities with the tie-breaker', () => {
    const heap = new IndexedHeap(3);
    heap.set(0, 5, 3);
    heap.set(1, 5, 1);
    heap.set(2, 5, 2);
    expect([heap.pop(), heap.pop(), heap.pop(), heap.pop()]).toEqual([1, 2, 0, undefined]);
  });

  it('matches a sorted list under random inserts, updates and pops', () => {
    const random = seededRandom(7);
    const heap = new IndexedHeap(40);
    const model = new Map<number, number>();
    for (let i = 0; i < 20_000; i++) {
      if (random() < 0.6) {
        const id = pick(random, 40);
        const priority = random();
        heap.set(id, priority);
        model.set(id, priority);
      } else {
        const expected = [...model].sort((a, b) => a[1] - b[1])[0]?.[0];
        expect(heap.pop()).toBe(expected);
        if (expected !== undefined) model.delete(expected);
      }
      expect(heap.size).toBe(model.size);
    }
    for (let id = 0; id < 40; id++) expect(heap.contains(id)).toBe(model.has(id));
  });
});

describe('snapshotAt', () => {
  const grid = parse(`
    S....
    .....
    .....
    .....
    ....G`);

  it('starts with only the start on the frontier', () => {
    const { status, current } = snapshotAt(search(grid, options()), 0, grid.size);
    expect(current).toBe(-1);
    expect(status[0]).toBe(FRONTIER);
    expect(status.filter((value) => value !== UNSEEN)).toHaveLength(1);
  });

  it('shows the neighbours after one step', () => {
    const { status, g, parent } = snapshotAt(search(grid, options()), 1, grid.size);
    expect(status[0]).toBe(CLOSED);
    expect([status[1], status[5]]).toEqual([FRONTIER, FRONTIER]);
    expect([g[1], parent[1]]).toEqual([1, 0]);
  });

  it('ends on the reported path for every algorithm', () => {
    const random = seededRandom(8);
    for (let i = 0; i < 100; i++) {
      const map = randomGrid(random, [PLAIN, PLAIN, MUD, WATER, WALL]);
      for (const algorithm of ALGORITHMS) {
        const trace = search(map, options({ algorithm }));
        const last = snapshotAt(trace, trace.expanded.length, map.size);
        if (trace.path) expect(routeTo(map.goal, last.parent)).toEqual(trace.path);
        else expect(last.status.includes(FRONTIER)).toBe(false);
      }
    }
  });

  it('shows a cell being improved when a cheaper route turns up', () => {
    // The cell after the mud is reached through it first, then more cheaply from the side.
    const random = seededRandom(9);
    let improved = 0;
    for (let i = 0; i < 100; i++) {
      const map = randomGrid(random, [PLAIN, MUD, WATER]);
      const trace = search(map, options({ algorithm: 'dijkstra', diagonal: true }));
      const best = new Map<number, number>();
      for (const { cell, g } of trace.relaxations) {
        if (best.has(cell)) improved++;
        expect(g).toBeLessThan(best.get(cell) ?? Infinity);
        best.set(cell, g);
      }
    }
    expect(improved).toBeGreaterThan(0);
  });
});

describe('Player', () => {
  const started = (length: number, speed: number) => {
    const player = new Player();
    player.speed = speed;
    player.load(length, 'start');
    player.play();
    return player;
  };

  it('advances by elapsed time, whatever the frame rate', () => {
    const smooth = started(1000, 100);
    const choppy = started(1000, 100);
    for (let i = 0; i < 200; i++) smooth.tick(5);
    for (let i = 0; i < 10; i++) choppy.tick(100);
    expect(choppy.position).toBe(100);
    expect(Math.abs(smooth.position - choppy.position)).toBeLessThanOrEqual(1);
  });

  it('stops at the end, and play starts over', () => {
    const player = started(10, 100);
    player.tick(5000);
    expect([player.position, player.playing]).toEqual([10, false]);
    player.play();
    expect([player.position, player.playing]).toEqual([0, true]);
  });

  it('clamps seeks and pauses', () => {
    const player = started(10, 100);
    player.seek(99);
    expect([player.position, player.playing]).toEqual([10, false]);
    player.seek(-3);
    expect(player.position).toBe(0);
    expect(player.tick(1000)).toBe(false);
  });
});
