# SVG Path Animator

Animate and morph SVG paths in the browser, written in **TypeScript** with no runtime dependencies.
Paste any two `d` strings (or pick a preset) and the app will:

- **Morph** one shape into the other, even when they use different commands (arcs vs. lines vs. curves) and have different numbers of points or subpaths
- **Draw on** the path with an animated stroke, using a path length the app computes itself
- **Follow the path** with an arrow that moves at constant speed and turns with the curve's tangent

It also has nine easing curves (including CSS `ease`, back, elastic and bounce), a timeline scrubber, play/pause, ping-pong looping, adjustable duration, and a copyable `d` string for the current frame. Parse errors are reported inline with the position of the problem. The page supports dark mode and doesn't autoplay when `prefers-reduced-motion` is set.

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Hand-written tokenizer and parser** for the SVG path grammar: implicit command repetition, `1-2.5.5`-style packed numbers, separator-free arc flags, and errors that report a position | `src/parser.ts` |
| **Canonical representation.** Every command family is normalised to absolute cubic Béziers, so the later stages only deal with one kind of segment | `src/normalize.ts` |
| **Degree elevation.** A quadratic is converted to a cubic exactly | `quadToCubic` in `src/geometry.ts` |
| **Elliptical arcs.** Endpoint-to-centre conversion (SVG spec F.6.5), correction for radii that are too small (F.6.6), and ≤ 90° cubic approximation with handle length `k = 4/3·tan(θ/4)` | `arcToCubics` |
| **De Casteljau subdivision.** Splitting a curve adds segments without changing the shape | `splitCubic`, `subdivideTo` |
| **Structural matching for morphing.** Equal subpath and segment counts, then a brute-force search over start-point rotation and winding direction to minimise total squared distance (an assignment problem) | `src/morph.ts` |
| **Arc-length parameterisation.** A cumulative-length lookup table, binary search, and linear interpolation inside each bracket, so motion runs at constant speed | `PathSampler` in `src/measure.ts` |
| **Numerical root finding.** CSS `cubic-bezier()` needs x⁻¹(t). It uses Newton's method, with bisection as a fallback that always converges | `cubicBezier` in `src/easing.ts` |
| **Injected clock.** A pure `timelineState(elapsed)` function plus an `Animator` driven by a `Scheduler` interface (`requestAnimationFrame` in the browser, a fake clock in tests) | `src/animator.ts` |

## Project layout

```
086-svg-path-animator/
├── index.html          # page shell; loads dist/main.js as an ES module
├── styles.css          # layout, light/dark theme
├── src/
│   ├── parser.ts       # d string → PathCommand[]
│   ├── geometry.ts     # points, cubic eval/derivative/split/length
│   ├── normalize.ts    # PathCommand[] → absolute cubic subpaths (incl. arcs)
│   ├── morph.ts        # compatibility, alignment, interpolation
│   ├── measure.ts      # PathSampler (length, point-at-length), draw-on dash math
│   ├── serialize.ts    # subpaths → compact d string
│   ├── easing.ts       # easing library + cubic-bezier solver
│   ├── animator.ts     # timeline maths + rAF animator
│   ├── presets.ts      # example shapes (arcs, H/V, polygon, cubics, Q/T, S, multi-subpath)
│   └── main.ts         # DOM wiring only
└── test/               # node:test suites (55 tests)
```

## Build, run, test

Requires Node 18+.

```bash
npm install
npm test          # compiles src + tests with tsc and runs node --test
npm start         # builds to dist/ and serves at http://localhost:5173
```

`npm run typecheck` checks types without writing any output. Browsers block ES modules on `file://`, so open the page through a local server, such as `npm start` or `python3 -m http.server`, rather than straight from disk.

## Example usage

The core modules have no DOM code, so they also work in Node:

```ts
import { createMorph } from "./src/morph.js";
import { PathSampler } from "./src/measure.js";
import { toCubics } from "./src/normalize.js";

const m = createMorph(
  "M100 30 A70 70 0 1 1 100 170 A70 70 0 1 1 100 30 Z", // circle made of arcs
  "M40 40 H160 V160 H40 Z",                             // square made of H/V
);
m.at(0);    // "M100 30 C138.66 30 170 61.34 170 100 C..." (the circle as cubics)
m.at(0.5);  // a rounded square halfway between the two
m.at(1);    // "M40 40 C80 40 120 40 160 40 ..." (the square, its corner matched to the circle's top)

const s = new PathSampler(toCubics("M0 0 L30 40"));
s.totalLength;   // 50
s.pointAt(0.5);  // { x: 15, y: 20, angle: 53.13 }
```

Test output (abridged):

```
# tests 55
# suites 12
# pass 55
# fail 0
```

## Possible extensions

- Match subpaths by area or position instead of document order, solving the pairing with the Hungarian algorithm
- Use adaptive (curvature-aware) subdivision instead of always splitting the longest segment, so points are spread more evenly
- Keyframe sequences (A → B → C) with a different easing for each leg, and export the result as a CSS `@keyframes` or SMIL `<animate>` snippet
- Import shapes from an uploaded `.svg` file, flattening `<rect>`, `<circle>` and `<polygon>` elements into paths
- Draw-on mode with several subpaths revealed one after another
