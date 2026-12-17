import { search } from '../search/search';
import { Grid, MUD, PLAIN, WALL, WATER, type Terrain } from './grid';
import { pick, type Random } from './random';

function fill(grid: Grid, left: number, top: number, right: number, bottom: number, terrain: Terrain): void {
  for (let y = top; y <= bottom; y++) {
    for (let x = left; x <= right; x++) {
      if (grid.contains(x, y)) grid.paint(grid.index(x, y), terrain);
    }
  }
}

/**
 * The opening map. A lake sits on the straight line to the goal, so BFS wades
 * through it while the cost-aware searches walk around, and a C-shaped wall
 * gives the A* heuristic a dead end to fall into.
 */
export function demoMap(width: number, height: number): Grid {
  const grid = new Grid(width, height);
  const at = (fraction: number, side: number) => Math.round(fraction * (side - 1));
  fill(grid, at(0.25, width), at(0.2, height), at(0.42, width), height - 1, WATER);
  fill(grid, at(0.25, width), at(0.8, height), at(0.42, width), height - 1, MUD);
  const back = at(0.78, width);
  // Above the lake's top edge, so the route around the lake leads into the trap.
  const top = at(0.1, height);
  const bottom = at(0.75, height);
  fill(grid, back, top, back, bottom, WALL);
  fill(grid, at(0.65, width), top, back, top, WALL);
  fill(grid, at(0.65, width), bottom, back, bottom, WALL);
  return grid;
}

/**
 * Maze by randomised depth-first search (the "recursive backtracker", with an
 * explicit stack so large mazes cannot overflow the call stack).
 *
 * Rooms are the cells with odd coordinates; carving knocks out the wall between
 * two rooms. That alone yields a spanning tree, where only one route exists and
 * every algorithm must find it. `loops` is the fraction of the remaining inner
 * walls to open afterwards, which gives the searches something to choose between.
 */
export function maze(width: number, height: number, random: Random, loops = 0.06): Grid {
  if (width % 2 === 0 || height % 2 === 0) throw new RangeError('A maze needs odd sides');
  const open = new Uint8Array(width * height);
  const at = (x: number, y: number) => y * width + x;
  const stack: [number, number][] = [[1, 1]];
  open[at(1, 1)] = 1;

  while (stack.length > 0) {
    const [x, y] = stack.at(-1)!;
    const unvisited = ([[0, -2], [2, 0], [0, 2], [-2, 0]] as const)
      .map(([dx, dy]) => [x + dx, y + dy] as [number, number])
      .filter(([nx, ny]) => nx > 0 && ny > 0 && nx < width && ny < height && !open[at(nx, ny)]);
    if (unvisited.length === 0) {
      stack.pop();
      continue;
    }
    const [nx, ny] = unvisited[pick(random, unvisited.length)]!;
    open[at((x + nx) / 2, (y + ny) / 2)] = 1;
    open[at(nx, ny)] = 1;
    stack.push([nx, ny]);
  }

  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      // Exactly one odd coordinate means "wall between two rooms"; both even is a pillar.
      if ((x + y) % 2 === 1 && random() < loops) open[at(x, y)] = 1;
    }
  }

  const grid = new Grid(width, height);
  grid.moveStart(grid.index(1, 1));
  grid.moveGoal(grid.index(width - 2, height - 2));
  for (let cell = 0; cell < grid.size; cell++) grid.paint(cell, open[cell] ? PLAIN : WALL);
  return grid;
}

/** Independent random walls. Retries until a route exists, which at this density is nearly always at once. */
export function scatteredWalls(width: number, height: number, random: Random, density = 0.28): Grid {
  for (let attempt = 0; attempt < 100; attempt++) {
    const grid = new Grid(width, height);
    for (let cell = 0; cell < grid.size; cell++) {
      if (random() < density) grid.paint(cell, WALL);
    }
    if (search(grid, { algorithm: 'bfs', heuristic: 'manhattan', diagonal: false }).path) return grid;
  }
  return new Grid(width, height);
}

/**
 * Lakes ringed by mud: white noise, blurred until neighbouring cells agree, then
 * cut at two quantiles so each map has the same share of water and mud.
 */
export function wildTerrain(width: number, height: number, random: Random): Grid {
  const grid = new Grid(width, height);
  let field = Array.from({ length: grid.size }, () => random());
  for (let pass = 0; pass < 3; pass++) {
    field = field.map((_, cell) => {
      let sum = 0;
      let count = 0;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const x = grid.x(cell) + dx;
          const y = grid.y(cell) + dy;
          if (!grid.contains(x, y)) continue;
          sum += field[grid.index(x, y)]!;
          count++;
        }
      }
      return sum / count;
    });
  }
  const sorted = [...field].sort((a, b) => a - b);
  const waterLine = sorted[Math.floor(grid.size * 0.25)]!;
  const mudLine = sorted[Math.floor(grid.size * 0.45)]!;
  field.forEach((value, cell) => {
    if (cell === grid.start || cell === grid.goal) return;
    grid.paint(cell, value < waterLine ? WATER : value < mudLine ? MUD : PLAIN);
  });
  return grid;
}
