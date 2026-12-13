# Generative Art Studio

A small browser studio for **seeded, reproducible generative art**, built with [p5.js](https://p5js.org/).
Pick a sketch, type any seed (`sunset`, `k7q2-mzx9`, your name…), tweak the sliders, and export a PNG or a
crisp vector SVG. The whole state lives in the URL, so a link reproduces the exact same piece on any machine.

| Flow Field | Circle Packing | Recursive Subdivision | Truchet Tiles |
|:---:|:---:|:---:|:---:|
| ![flow](docs/flow.svg) | ![circles](docs/circles.svg) | ![subdivision](docs/subdivision.svg) | ![truchet](docs/truchet.svg) |

*(All four rendered headlessly from seed `demo-42` with `bin/render.js`.)*

## Sketches

| Id | Sketch | What it does |
|---|---|---|
| `flow` | Flow Field | Particles follow a vector field whose angle comes from fractal Perlin noise. |
| `circles` | Circle Packing | Rejection-samples non-overlapping circles, accelerated by a spatial hash grid. |
| `subdivision` | Recursive Subdivision | Divide-and-conquer splitting of the canvas into Mondrian-style tiles. |
| `truchet` | Truchet Tiles | Random quarter-arc tiles whose local choices join into long continuous paths. |

## CS concepts demonstrated

- **Deterministic PRNGs** — `mulberry32` plus an FNV-1a/murmur-finalizer string hash turn any text seed into a
  reproducible stream. `Math.random()` can't be seeded, so reproducibility needs our own generator.
- **Independent random streams** — `Random.fork(label)` derives child streams, so changing the palette never
  changes the composition (there's a test for exactly that).
- **Gradient (Perlin) noise & fBm** — a from-scratch 2D noise with a seeded permutation table, quintic fade
  curve and multi-octave fractal Brownian motion.
- **Sampling distributions** — uniform, weighted choice, Fisher–Yates shuffle and Box–Muller Gaussian sampling.
- **Numerical integration** — flow lines are traced with explicit Euler steps through a vector field.
- **Spatial hashing** — circle packing checks only neighbouring grid cells, making each overlap test ~O(1)
  instead of O(n).
- **Recursion / divide and conquer** — subdivision builds a binary space partition whose leaves are tiles.
- **Emergence** — Truchet tiles: purely local random decisions create global structure.
- **Separation of concerns** — generators are *pure functions* that return renderer-agnostic drawing commands.
  The same commands go to the p5 canvas (drawn progressively across frames to keep the UI responsive) or to the
  SVG exporter.
- **State serialisation** — studio state round-trips through the URL hash (`encodeState`/`decodeState`).

## Project layout

```
index.html, style.css      Studio page (p5.js 1.9.4 from cdnjs)
src/
  rng.js                   Seeded PRNG, string hash, Random helper class
  noise.js                 Seeded 2D Perlin noise + fBm
  palettes.js              Palettes and colour maths (hex/rgb, mixing, gradients)
  scene.js                 Generator registry, params, buildScene, URL state
  generators/              flowField, circlePacking, subdivision, truchet
  render.js                p5 renderer (instance mode, progressive drawing)
  svg.js                   Scene -> SVG exporter
  studio.js                UI wiring
bin/render.js              Headless CLI: render any sketch to SVG in Node
test/                      node:test suites (47 tests)
```

## Run it

No build step and no npm dependencies. ES modules need to be served over HTTP (not `file://`):

```bash
npm start              # python3 -m http.server 8080
# open http://localhost:8080
```

Any static server works (`npx serve`, VS Code Live Server, …). An internet connection is needed for the p5.js CDN.

**Shortcuts:** <kbd>Space</kbd> / <kbd>R</kbd> new seed · <kbd>S</kbd> save PNG.

## Render from the command line

```bash
npm run render -- flow sunset --palette ember --particles=900 -o flow.svg
node bin/render.js truchet my-seed --palette neon --cells=24 --size 1200 -o tiles.svg
node bin/render.js circles               # SVG to stdout, seed "studio"
```

```
$ node bin/render.js subdivision demo-42 --size 400 --palette bauhaus -o docs/subdivision.svg
Wrote docs/subdivision.svg: 16 shapes, palette "bauhaus"
```

Parameters use `--key=value` with the same keys as the studio sliders; out-of-range values are clamped.

## Test

```bash
npm test               # node --test test/*.test.js (Node 18+)
```

The suite covers PRNG determinism, ranges and distribution (uniformity, Gaussian mean/sd), noise properties
(zero at lattice points, bounded, continuous), colour maths, and for every generator: same seed ⇒ identical
scene, different seed ⇒ different scene, valid SVG output. Geometry invariants are checked directly:
packed circles never overlap or leave the canvas, and subdivision tiles exactly cover the canvas with no overlap.

```
# tests 47
# pass 47
# fail 0
```

## Ideas for extensions

- Animated sketches (time as a third noise dimension) with GIF/WebM export via `p5.saveGif`.
- Poisson-disc sampling as an alternative to rejection sampling for evenly spaced points.
- A plotter-friendly mode: merge and sort polylines to minimise pen travel (a TSP heuristic).
- Palette extraction from an uploaded image using k-means clustering.
- A gallery page that renders thumbnails for a range of seeds side by side.
