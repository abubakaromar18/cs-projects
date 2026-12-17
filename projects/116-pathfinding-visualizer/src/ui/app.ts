import { demoMap, maze, scatteredWalls, wildTerrain } from '../grid/generators';
import { Grid, TERRAINS, WALL, type Terrain } from '../grid/grid';
import { seededRandom } from '../grid/random';
import { decodeShare, encodeShare } from '../grid/shareLink';
import { heuristicTo, isAdmissible } from '../search/heuristics';
import { ALGORITHMS, search, type AlgorithmName, type HeuristicName, type SearchOptions } from '../search/search';
import { CLOSED, snapshotAt, UNSEEN, type Snapshot, type Trace } from '../search/trace';
import { attachGridInput, type GridInputHost } from './gridInput';
import { Player } from './player';
import { Renderer } from './renderer';

const LABELS: Record<AlgorithmName, string> = { bfs: 'BFS', dijkstra: 'Dijkstra', astar: 'A*' };
const UNDO_LIMIT = 100;

const element = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

/** Costs are whole numbers unless diagonals are involved. */
const format = (value: number) => (Number.isInteger(value) ? String(value) : value.toFixed(1));

/**
 * Owns the application state and connects the search code to the page.
 * Data flows one way: an event changes the state, `recompute` reruns the
 * searches if the map or settings changed, and `draw` shows the result.
 */
export class App implements GridInputHost {
  grid: Grid;
  tool: Terrain = WALL;
  private options: SearchOptions = { algorithm: 'astar', heuristic: 'manhattan', diagonal: false };
  private traces!: Record<AlgorithmName, Trace>;
  private snapshot!: Snapshot;
  private readonly undoStack: Grid[] = [];
  private readonly player = new Player();
  private readonly renderer: Renderer;
  private pointerCell: number | null = null;
  private cursor: number | null = null;
  private lastFrame = 0;
  /** A message that replaces the cell details until the next interaction. */
  private notice: string | null = null;

  private readonly canvas = element<HTMLCanvasElement>('grid');
  private readonly playButton = element<HTMLButtonElement>('play');
  private readonly undoButton = element<HTMLButtonElement>('undo');
  private readonly timeline = element<HTMLInputElement>('timeline');
  private readonly sizeSelect = element<HTMLSelectElement>('size');
  private readonly speedSelect = element<HTMLSelectElement>('speed');
  private readonly heuristicSelect = element<HTMLSelectElement>('heuristic');
  private readonly diagonalBox = element<HTMLInputElement>('diagonal');

  constructor() {
    this.renderer = new Renderer(this.canvas);
    const shared = decodeShare(location.hash);
    if (shared) {
      this.grid = shared.grid;
      this.options = shared.options;
    } else {
      // Cells on a phone would be too small to tap at the default size.
      if (window.innerWidth < 600) this.sizeSelect.value = '25x15';
      this.grid = demoMap(...this.chosenSize());
    }
    this.buildResults();
    this.bind();
    this.showOptions();
    this.recompute('start');
    if (!shared && location.hash.length > 1) {
      this.announce('That link does not contain a valid map, so the default map is shown.', true);
    }
  }

  // --- GridInputHost ---------------------------------------------------------

  cellAt(clientX: number, clientY: number): number {
    return this.renderer.cellAt(this.grid, clientX, clientY);
  }

  beginEdit(): void {
    this.undoStack.push(this.grid.clone());
    if (this.undoStack.length > UNDO_LIMIT) this.undoStack.shift();
    this.undoButton.disabled = false;
  }

  edited(): void {
    // Once a search has been started, edits show the finished result at once,
    // so dragging the goal re-routes the path live.
    this.recompute(this.player.position === 0 ? 'start' : 'end');
  }

  point(cell: number | null, source: 'pointer' | 'keyboard'): void {
    if (cell !== null) this.notice = null;
    if (source === 'pointer') this.pointerCell = cell;
    else this.cursor = cell;
    if (source === 'keyboard' && cell !== null) this.announce(this.describe(cell));
    this.draw();
  }

  // --- State changes ---------------------------------------------------------

  private bind(): void {
    attachGridInput(this.canvas, this);

    element('tools').addEventListener('change', (event) => {
      this.tool = Number((event.target as HTMLInputElement).value) as Terrain;
    });
    element('maps').addEventListener('click', (event) => {
      const kind = (event.target as HTMLElement).dataset.map;
      if (kind) this.replaceGrid(this.generate(kind));
    });
    this.sizeSelect.addEventListener('change', () => this.replaceGrid(demoMap(...this.chosenSize())));
    this.undoButton.addEventListener('click', () => this.undo());
    element('share').addEventListener('click', () => void this.share());

    element('results').addEventListener('change', (event) => {
      this.options.algorithm = (event.target as HTMLInputElement).value as AlgorithmName;
      this.recompute(this.player.position === 0 ? 'start' : 'end');
    });
    this.heuristicSelect.addEventListener('change', () => {
      this.options.heuristic = this.heuristicSelect.value as HeuristicName;
      this.edited();
    });
    this.diagonalBox.addEventListener('change', () => {
      this.options.diagonal = this.diagonalBox.checked;
      this.edited();
    });

    this.playButton.addEventListener('click', () => this.togglePlay());
    element('back').addEventListener('click', () => this.seek(this.player.position - 1));
    element('forward').addEventListener('click', () => this.seek(this.player.position + 1));
    this.timeline.addEventListener('input', () => this.seek(Number(this.timeline.value)));
    this.speedSelect.addEventListener('change', () => this.readSpeed());
    this.readSpeed();

    document.addEventListener('keydown', (event) => {
      if ((event.ctrlKey || event.metaKey) && !event.shiftKey && event.key.toLowerCase() === 'z') {
        event.preventDefault();
        this.undo();
      }
    });
    // Single-letter shortcuts only apply to the focused map, where they cannot clash with typing or assistive tools.
    this.canvas.addEventListener('keydown', (event) => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.key.toLowerCase() === 'p') this.togglePlay();
      else if (event.key === ',') this.seek(this.player.position - 1);
      else if (event.key === '.') this.seek(this.player.position + 1);
    });

    new ResizeObserver(() => this.draw()).observe(this.canvas);
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
      this.renderer.readColours();
      this.draw();
    });
    window.addEventListener('hashchange', () => {
      const shared = decodeShare(location.hash);
      if (!shared) return;
      this.options = shared.options;
      this.showOptions();
      this.replaceGrid(shared.grid);
    });
  }

  private chosenSize(): [number, number] {
    const [width, height] = this.sizeSelect.value.split('x').map(Number);
    return [width!, height!];
  }

  private generate(kind: string): Grid {
    const [width, height] = this.chosenSize();
    const random = seededRandom(Math.floor(Math.random() * 2 ** 32));
    switch (kind) {
      case 'maze':
        return maze(width, height, random);
      case 'scattered':
        return scatteredWalls(width, height, random);
      case 'terrain':
        return wildTerrain(width, height, random);
      case 'empty':
        return new Grid(width, height);
      default:
        return demoMap(width, height);
    }
  }

  private replaceGrid(grid: Grid): void {
    this.beginEdit();
    this.grid = grid;
    this.pointerCell = null;
    this.recompute('start');
  }

  private undo(): void {
    const previous = this.undoStack.pop();
    if (!previous) return;
    this.undoButton.disabled = this.undoStack.length === 0;
    this.grid = previous;
    this.pointerCell = null;
    this.edited();
  }

  private async share(): Promise<void> {
    const url = new URL(location.href);
    url.hash = encodeShare({ grid: this.grid, options: this.options });
    // replaceState does not fire hashchange, so the map is not reloaded.
    history.replaceState(null, '', url);
    try {
      await navigator.clipboard.writeText(url.href);
      this.announce('Link copied.', true);
    } catch {
      this.announce('Could not reach the clipboard. The link is in the address bar.', true);
    }
  }

  /** Runs all three searches: one is shown, and the table compares them. A large map takes a few milliseconds. */
  private recompute(where: 'start' | 'end'): void {
    const run = (algorithm: AlgorithmName) => search(this.grid, { ...this.options, algorithm });
    this.traces = { bfs: run('bfs'), dijkstra: run('dijkstra'), astar: run('astar') };
    this.player.load(this.trace.expanded.length, where);
    this.notice = null;
    this.showSize();
    this.showResults();
    this.draw();
  }

  private get trace(): Trace {
    return this.traces[this.options.algorithm];
  }

  // --- Playback --------------------------------------------------------------

  private readSpeed(): void {
    this.player.speed = Number(this.speedSelect.value);
  }

  private togglePlay(): void {
    this.notice = null;
    if (this.player.playing) {
      this.player.pause();
    } else {
      this.player.play();
      this.lastFrame = performance.now();
      requestAnimationFrame(this.onFrame);
    }
    this.draw();
  }

  private readonly onFrame = (now: number): void => {
    if (!this.player.playing) return;
    const moved = this.player.tick(Math.max(0, now - this.lastFrame));
    this.lastFrame = now;
    if (moved) this.draw();
    if (this.player.playing) requestAnimationFrame(this.onFrame);
    else this.announce(this.outcome());
  };

  private seek(position: number): void {
    this.notice = null;
    this.player.seek(position);
    this.draw();
  }

  // --- Output ----------------------------------------------------------------

  private draw(): void {
    const { player, trace } = this;
    this.snapshot = snapshotAt(trace, player.position, this.grid.size);
    this.renderer.draw({
      grid: this.grid,
      snapshot: this.snapshot,
      path: player.atEnd ? trace.path : null,
      cursor: this.cursor,
    });
    this.playButton.textContent = player.playing ? 'Pause' : player.atEnd ? 'Replay' : 'Play';
    this.timeline.max = String(player.length);
    this.timeline.value = String(player.position);
    element('progress').textContent = `${player.position} / ${player.length}`;
    const cell = this.pointerCell ?? this.cursor;
    const details =
      cell !== null ? this.describe(cell) : player.atEnd ? this.outcome() : 'Point at a cell to see its values.';
    element('inspect').textContent = this.notice ?? details;
  }

  private outcome(): string {
    const { path, cost, expanded } = this.trace;
    const name = LABELS[this.options.algorithm];
    return path
      ? `${name} found a path of ${path.length - 1} moves costing ${format(cost)}, after expanding ${expanded.length} cells.`
      : `${name} expanded all ${expanded.length} reachable cells. There is no path to the goal.`;
  }

  /** The numbers the algorithm holds for a cell at this point of the search. */
  private describe(cell: number): string {
    const { grid, snapshot } = this;
    const { name, cost } = TERRAINS[grid.terrain(cell)]!;
    const role = cell === grid.start ? ', start' : cell === grid.goal ? ', goal' : '';
    const place = `Column ${grid.x(cell) + 1}, row ${grid.y(cell) + 1}: ${name}${role}`;
    if (!grid.isOpen(cell)) return place;
    const status = snapshot.status[cell];
    if (status === UNSEEN) return `${place}, cost ${cost}. Not found yet.`;
    const g = snapshot.g[cell]!;
    let values: string;
    if (this.options.algorithm === 'bfs') values = `${g} moves from start`;
    else if (this.options.algorithm === 'dijkstra') values = `g = ${format(g)}`;
    else {
      const h = heuristicTo(grid, grid.goal, this.options.heuristic)(cell);
      values = `g = ${format(g)}, h = ${format(h)}, f = ${format(g + h)}`;
    }
    return `${place}, cost ${cost}. ${status === CLOSED ? 'Expanded' : 'On the frontier'}, ${values}.`;
  }

  private buildResults(): void {
    element('results').innerHTML = ALGORITHMS.map(
      (name) => `<tr data-algorithm="${name}">
        <th scope="row"><label><input type="radio" name="algorithm" value="${name}" />${LABELS[name]}</label></th>
        <td></td><td></td><td></td></tr>`,
    ).join('');
  }

  private showOptions(): void {
    const { algorithm, heuristic, diagonal } = this.options;
    document.querySelector<HTMLInputElement>(`input[name="algorithm"][value="${algorithm}"]`)!.checked = true;
    this.heuristicSelect.value = heuristic;
    this.diagonalBox.checked = diagonal;
  }

  /** Undo and links can change the size. A size the menu does not offer leaves it as it was. */
  private showSize(): void {
    const size = `${this.grid.width}x${this.grid.height}`;
    if ([...this.sizeSelect.options].some((option) => option.value === size)) this.sizeSelect.value = size;
  }

  private showResults(): void {
    const cheapest = this.traces.dijkstra.cost;
    for (const name of ALGORITHMS) {
      const { expanded, path, cost } = this.traces[name];
      const cells = document.querySelectorAll(`tr[data-algorithm="${name}"] td`);
      cells[0]!.textContent = String(expanded.length);
      cells[1]!.textContent = path ? String(path.length - 1) : 'no path';
      cells[2]!.textContent = path ? format(cost) : '–';
      // Tolerance: the same diagonal path summed in another order differs in the last bits.
      const excess = path ? Math.round((cost / cheapest - 1) * 100) : 0;
      if (path && cost > cheapest + 1e-9) {
        const extra = document.createElement('small');
        extra.textContent = excess > 0 ? ` (+${excess}%)` : ' (+<1%)';
        cells[2]!.append(extra);
      }
    }
    const { heuristic, diagonal } = this.options;
    element('note').textContent = isAdmissible(heuristic, diagonal)
      ? 'Dijkstra and A* always find a cheapest path. BFS finds the fewest moves and ignores terrain.'
      : 'Manhattan overestimates when diagonals are allowed, so A* may miss the cheapest path. Octile fits eight-way movement.';
  }

  /** Tells screen readers; with `visible`, also shows the message under the map. */
  private announce(message: string, visible = false): void {
    element('announce').textContent = message;
    if (!visible) return;
    this.notice = message;
    this.draw();
  }
}
