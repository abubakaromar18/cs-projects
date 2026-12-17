# Pathfinding Visualizer

Draw a map and watch BFS, Dijkstra and A* search it, one cell at a time. It is written in plain TypeScript on a
canvas, with no framework and no runtime dependencies.

![A* on the default map: it goes around the lake, fills a dead end, then finds the goal](docs/screenshot.png)

## Features

- **Paint** walls, mud (cost 4) and water (cost 10), and drag the start and goal. Once a search has finished,
  the path re-routes live as you edit.
- **Scrub the search** like a video: play, step, or drag the timeline in either direction.
- **Compare** all three algorithms on the same map: cells expanded, moves, and path cost.
- **Inspect** any cell to see its g, h and f values at that moment of the search.
- **Generate** mazes, scattered walls and terrain in three sizes. Undo works for every map change.
- **Share** a map and its settings as a link. Everything is in the URL, so there is no server.
- Diagonal moves and three A* heuristics. Works with mouse, touch or keyboard, in light and dark themes.

| Key (map focused) | Action |
| --- | --- |
| Arrow keys | Move the cursor |
| `Space` | Paint with the selected terrain |
| `S`, `G` | Place the start or goal |
| `P`, `,`, `.` | Play or pause, step back, step forward |
| `Ctrl/Cmd+Z` | Undo (works anywhere on the page) |

## Example

Results on the default 41 × 21 map:

| Algorithm | Cells expanded | Moves | Path cost |
| --- | ---: | ---: | ---: |
| BFS | 820 | 50 | 122 |
| Dijkstra | 767 | 56 | 56 |
| A* (Manhattan) | 357 | 56 | 56 |

BFS finds the fewest moves but wades through the lake. Dijkstra and A* agree on the cheapest route, and A* gets
there with less than half the work, even though the C-shaped wall is placed to mislead it.

## Key CS concepts

| Concept | Where |
| --- | --- |
| **Breadth-first search** with an array queue, O(V + E) | `search/search.ts` |
| **Dijkstra as a special case of A\***: the same loop with h = 0 | `search/search.ts` |
| **Admissible and consistent heuristics**, and what breaks without them | `search/heuristics.ts` |
| **Indexed binary heap** with O(log n) decrease-key, so no stale entries | `search/indexedHeap.ts` |
| **Event log and replay**: searches record changes, and any moment is rebuilt from the log | `search/trace.ts` |
| **Spanning-tree mazes** by randomised depth-first search with an explicit stack | `grid/generators.ts` |
| **Bresenham's line algorithm**, so fast strokes leave no gaps | `grid/grid.ts` |
| **Run-length encoding** and strict parsing of untrusted links | `grid/shareLink.ts` |
| **Testing against an oracle**: random maps checked against Bellman-Ford | `tests/search.test.ts` |

### Design notes

- **The search is not animated while it runs.** It finishes at once and leaves a log. Playing backwards is then as
  easy as forwards, and the algorithms contain no display code.
- **Ties matter.** On open ground many cells share the same f. Preferring the lower h makes A* expand 39 cells on an
  empty 41 × 21 map, where Dijkstra expands over 600.
- **Manhattan plus diagonals is allowed on purpose.** Manhattan counts a diagonal as 2 although it costs √2, so
  A* can miss the cheapest path. The page says so, and the table shows when it happens.
- **Diagonal moves cannot cut corners:** both cells beside the diagonal must be free of walls.

## Project layout

```
index.html        page structure
src/grid/         grid model, map generators, share links (no DOM)
src/search/       BFS, Dijkstra, A*, heap, heuristics, traces (no DOM)
src/ui/           canvas drawing, input, playback, and the app that connects them
tests/            Vitest unit and property tests
e2e/              tests of the built page in real Chromium
```

## Build, run, test

Requires Node.js 22.12 or newer.

```bash
npm install
npm run dev        # development server with hot reload
npm test           # unit and property tests
npm run build      # type-check and build into dist/
npm run preview    # serve the production build
```

The browser tests need Playwright, which is left out of the dependencies because it downloads a browser:

```bash
npm install --no-save playwright && npx playwright install chromium
npm run test:e2e
```

## Possible extensions

- Greedy best-first search, bidirectional search, or jump point search.
- Weighted A* with a slider that trades path quality for speed.
- Waypoints that the path must visit in order.
- D* Lite, which repairs a path after an edit instead of searching again.
- Hexagonal grids.
