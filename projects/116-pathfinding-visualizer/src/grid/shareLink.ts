import { ALGORITHMS, HEURISTICS, type SearchOptions } from '../search/search';
import { Grid, MAX_SIDE, MIN_SIDE, WALL, type Terrain } from './grid';

/** One letter per terrain code. */
const LETTERS = 'omwx';

export interface SharedState {
  grid: Grid;
  options: SearchOptions;
}

/** Packs the map and settings into a URL fragment. Terrain is run-length encoded: "ooooxx" becomes "4o2x". */
export function encodeShare({ grid, options }: SharedState): string {
  let runs = '';
  for (let cell = 0; cell < grid.size; ) {
    let end = cell + 1;
    while (end < grid.size && grid.terrain(end) === grid.terrain(cell)) end++;
    runs += `${end - cell}${LETTERS[grid.terrain(cell)]}`;
    cell = end;
  }
  return new URLSearchParams({
    size: `${grid.width}x${grid.height}`,
    start: String(grid.start),
    goal: String(grid.goal),
    algorithm: options.algorithm,
    heuristic: options.heuristic,
    diagonal: options.diagonal ? '1' : '0',
    map: runs,
  }).toString();
}

/**
 * Reads a fragment made by encodeShare. Links come from other people, so nothing
 * is trusted: any malformed part yields null rather than a half-built grid.
 */
export function decodeShare(fragment: string): SharedState | null {
  const params = new URLSearchParams(fragment.replace(/^#/, ''));
  const size = /^(\d{1,3})x(\d{1,3})$/.exec(params.get('size') ?? '');
  if (!size) return null;
  const width = Number(size[1]);
  const height = Number(size[2]);
  if (Math.min(width, height) < MIN_SIDE || Math.max(width, height) > MAX_SIDE) return null;

  const map = params.get('map') ?? '';
  if (!/^(\d{1,5}[omwx])+$/.test(map)) return null;
  const terrain: Terrain[] = [];
  for (const [, count, letter] of map.matchAll(/(\d+)([omwx])/g)) {
    // Checked before expanding, so a huge count cannot exhaust memory.
    if (terrain.length + Number(count) > width * height) return null;
    for (let i = 0; i < Number(count); i++) terrain.push(LETTERS.indexOf(letter!) as Terrain);
  }
  if (terrain.length !== width * height) return null;

  const start = parseCell(params.get('start'), terrain);
  const goal = parseCell(params.get('goal'), terrain);
  if (start === null || goal === null || start === goal) return null;

  const algorithm = ALGORITHMS.find((name) => name === params.get('algorithm'));
  const heuristic = HEURISTICS.find((name) => name === params.get('heuristic'));
  if (!algorithm || !heuristic) return null;

  const grid = new Grid(width, height);
  placeEnds(grid, start, goal);
  terrain.forEach((code, cell) => grid.paint(cell, code));
  return { grid, options: { algorithm, heuristic, diagonal: params.get('diagonal') === '1' } };
}

function parseCell(text: string | null, terrain: Terrain[]): number | null {
  if (!text || !/^\d{1,5}$/.test(text)) return null;
  const cell = Number(text);
  return cell < terrain.length && terrain[cell] !== WALL ? cell : null;
}

/** Moves both ends on an open grid, even when each wants the cell the other is on. */
function placeEnds(grid: Grid, start: number, goal: number): void {
  if (start === grid.goal) {
    const spare = [0, 1, 2].find((cell) => cell !== grid.start && cell !== start)!;
    grid.moveGoal(spare);
  }
  grid.moveStart(start);
  grid.moveGoal(goal);
}
