# 128 · Fractal Explorer

A multithreaded escape-time fractal renderer and explorer in Rust, with **zero
external dependencies**. It renders the Mandelbrot set, Julia sets and the
Burning Ship to PNG/PPM, produces deep-zoom frame sequences, benchmarks thread
scaling, and includes an interactive terminal explorer for panning and zooming
without a GUI.

```text
$ fractal ascii --cols 72 --rows 22
::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::
::::::::::::::::::::::::::::::::::::::::---:::::::::::::::::::::::::::::
::::::::::::::::::::::::::::::::::::::::--=---::::::::::::::::::::::::::
::::::::::::::::::::::::::::::::::::::--=-+=---:::::::::::::::::::::::::
::::::::::::::::::::::::::::::::::------=@@@=----:::::::::::::::::::::::
::::::::::::::::::::::::::::::::--+---=*==@+*+-=----::::::::::::::::::::
::::::::::::::::::::::::::::::-----@#@@@@@@@@@@@@@@--:::::::::::::::::::
:::::::::::::::::::::------------@@@@@@@@@@@@@@@@@=---::::::::::::::::::
::::::::::::::::::::---==---=---=@@@@@@@@@@@@@@@@@@@--::::::::::::::::::
::::::::::::::::::------@@@@@@=-@@@@@@@@@@@@@@@@@@@=--::::::::::::::::::
:::::::::::::-------=+=@@@@@@@@+@@@@@@@@@@@@@@@@@@@--:::::::::::::::::::
::::::::::----------=@@@@@@@@@@@@@@@@@@@@@@@@@@@@@---:::::::::::::::::::
:::::::::::::::::------@@@@@@@@=@@@@@@@@@@@@@@@@@@@@-:::::::::::::::::::
:::::::::::::::::::-----@=++@*--@@@@@@@@@@@@@@@@@@@=--::::::::::::::::::
:::::::::::::::::::::-----------=@@@@@@@@@@@@@@@@@@==-::::::::::::::::::
::::::::::::::::::::::::::-------+*@@@@@@@@@@@@@@@=--:::::::::::::::::::
:::::::::::::::::::::::::::::::----@=%@@@@@@@@@=-===-:::::::::::::::::::
:::::::::::::::::::::::::::::::::-------=@@@+-------::::::::::::::::::::
:::::::::::::::::::::::::::::::::::::---=+@%---:::::::::::::::::::::::::
:::::::::::::::::::::::::::::::::::::::-------::::::::::::::::::::::::::
::::::::::::::::::::::::::::::::::::::::-----:::::::::::::::::::::::::::
::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::
```

## Features

- **Fractals:** Mandelbrot (`z² + c`), Julia (`z² + k`, choose any `k`), Burning Ship.
- **Smooth colouring:** a continuous (fractional) iteration count removes colour banding.
- **Parallel rendering:** worker threads claim rows from a shared atomic counter, so the load balances itself.
- **Deep zoom sequences:** a fixed zoom factor per frame; the iteration budget grows automatically with magnification.
- **Interactive explorer:** pan with `w/a/s/d`, zoom with `+`/`-`, save the current view as a PNG with `p FILE`.
- **Benchmark mode:** renders the same view with 1, 2, 4, … threads and reports the speed-up.
- **Hand-written PNG encoder:** CRC-32, Adler-32 and the zlib/DEFLATE stored-block format; PPM output too.
- **Three palettes:** `rainbow` (cosine gradient), `fire`, `gray`.

## Key CS concepts

| Concept | Where |
|---|---|
| Escape-time algorithms, complex dynamics | `src/fractal.rs` |
| Continuous iteration count `ν = n + 1 − log₂(log|z| / log R)` | `fractal::smooth` |
| Algebraic shortcuts: closed-form main-cardioid and period-2-bulb tests | `fractal::in_main_cardioid_or_bulb` |
| Cycle detection (Brent-style periodicity checking) to exit interior orbits early | `fractal::iterate` |
| Affine coordinate transforms; zooming about a fixed point (`c' = p − (p − c)/k`) | `src/viewport.rs` |
| Floating-point precision limits (f64 has about 16 significant digits) | `Viewport::near_precision_limit` |
| Data parallelism with **dynamic scheduling** (`AtomicUsize::fetch_add` work queue) | `src/render.rs` |
| Scoped threads and disjoint mutable borrows (`thread::scope`, `chunks_mut`) | `render::render_iterations` |
| Binary file formats, checksums (table-driven CRC-32, Adler-32), zlib framing | `src/image.rs` |

### Why dynamic scheduling?

Pixel cost varies enormously. An interior point costs `max_iter` iterations,
while most exterior points escape within a few. If the image were split into N
equal horizontal bands, the thread holding the band that crosses the set would
finish last and everyone else would sit idle. Here, each thread repeatedly
takes the next row number from an atomic counter, so a thread that finishes
early simply takes more rows. `RenderStats::rows_per_thread` shows the
resulting distribution.

Measured in this repo's 2-core build container (1200×800, 2000 iterations,
seahorse valley):

```text
$ fractal bench --size 1200x800 --center -0.7436,0.1318 --span 0.01 --iter 2000
1200x800 @ 2000 iter
  1 threads      1.1s  speed-up  1.00x  rows/thread [800]
  2 threads   545.6ms  speed-up  1.99x  rows/thread [398, 402]
```

## Build, run, test

Requires a stable Rust toolchain (edition 2021).

```bash
cargo build --release
cargo test --release            # 23 integration tests
cargo clippy --all-targets      # clean
```

### Examples

```bash
# Classic full view
./target/release/fractal render -o mandelbrot.png

# Seahorse valley at 1920x1080 with the fire palette
./target/release/fractal render --center -0.7436,0.1318 --span 0.01 \
    --size 1920x1080 --palette fire -o seahorse.png

# A Julia set and the Burning Ship
./target/release/fractal render --kind julia --julia -0.8,0.156 -o julia.png
./target/release/fractal render --kind ship --center -1.762,-0.028 --span 0.08 -o ship.png

# 120-frame zoom, 1.1x per frame, then encode with ffmpeg
./target/release/fractal zoom --center -0.743643887,0.131825904 \
    --frames 120 --factor 1.1 --size 640x480 --dir frames
ffmpeg -framerate 24 -i frames/frame_%04d.png zoom.mp4

# Interactive terminal explorer
./target/release/fractal explore
```

Sample `render` output:

```text
wrote mandelbrot.png (600x400, 349 iter max) in 60.4ms on 2 threads; rows/thread [197, 203]
```

## Project layout

```text
src/
  lib.rs        crate root, re-exports
  viewport.rs   pixel ↔ complex mapping, zoom/pan
  fractal.rs    escape-time iteration, smooth count, cardioid test
  palette.rs    colour schemes
  render.rs     parallel + serial renderers, auto iteration budget
  image.rs      RGB buffer, PPM + PNG encoders, CRC-32, Adler-32
  ascii.rs      terminal preview
  main.rs       CLI (render | zoom | ascii | explore | bench)
tests/
  fractal_tests.rs
```

The tests cover: known members and non-members of the set, the cardioid
shortcut agreeing with brute-force iteration, continuity of the smooth count,
the point symmetry of Julia sets, the parallel render matching the serial one
**bit-for-bit** for 1 to 500 threads, zoom-about-cursor invariance, CRC/Adler
reference vectors, and a full PNG chunk walk with an independent stored-block
inflater.

## Possible extensions

- **Perturbation theory / arbitrary precision** to zoom past about 10¹³, where f64 runs out of precision.
- **SIMD** (`std::simd` or explicit AVX) to iterate 4–8 pixels per instruction.
- **Real DEFLATE compression** (LZ77 + Huffman) in the PNG writer.
- **Mariani–Silver / boundary tracing**: subdivide rectangles and fill any whose border is uniformly inside.
- A windowed GUI (e.g. `minifb` or `pixels`) with mouse-wheel zoom built on `Viewport::zoom_at`.
- Distance-estimation rendering and histogram-equalised colouring.
- Progressive rendering (coarse to fine) for a responsive interactive explorer.
