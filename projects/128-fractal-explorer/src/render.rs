//! Multithreaded rendering.
//!
//! Escape-time fractals are *embarrassingly parallel* – every pixel is
//! independent – but very *unevenly* expensive: a row crossing the set costs
//! `max_iter` per pixel while a row in the exterior may escape in two steps.
//! Statically splitting the image into N equal bands therefore leaves most
//! threads idle while one grinds through the set.
//!
//! Instead, workers share an `AtomicUsize` "next row" counter and repeatedly
//! claim the next unrendered row (`fetch_add`). Fast threads simply take more
//! rows. This is the simplest form of dynamic scheduling / work distribution.
//!
//! Rows are written into disjoint `&mut` slices obtained with
//! `chunks_mut`, so no locking is needed on the output buffer: each row slice
//! sits behind its own `Mutex<Option<&mut [_]>>` which is taken exactly once.

use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use crate::fractal::{Escape, Fractal};
use crate::image::Image;
use crate::palette::Palette;
use crate::viewport::Viewport;

/// Timing and load-balance information from a render.
#[derive(Debug, Clone)]
pub struct RenderStats {
    pub threads: usize,
    pub elapsed: Duration,
    /// Rows rendered by each worker – shows the dynamic balancing at work.
    pub rows_per_thread: Vec<usize>,
    /// Total iterations performed (approximate cost measure).
    pub total_iterations: u64,
    pub inside_pixels: usize,
}

/// Render iteration results for every pixel using `threads` workers.
/// Returned in row-major order.
pub fn render_iterations(
    fractal: &Fractal,
    view: &Viewport,
    threads: usize,
) -> (Vec<Escape>, RenderStats) {
    let threads = threads.max(1).min(view.height);
    let start = Instant::now();
    let mut out = vec![Escape::Inside; view.width * view.height];

    let next_row = AtomicUsize::new(0);
    let total_iter = AtomicU64::new(0);
    // One slot per row; each is claimed by exactly one worker.
    let rows: Vec<Mutex<Option<&mut [Escape]>>> =
        out.chunks_mut(view.width).map(|r| Mutex::new(Some(r))).collect();

    let rows_per_thread: Vec<usize> = thread::scope(|s| {
        let handles: Vec<_> = (0..threads)
            .map(|_| {
                let rows = &rows;
                let next_row = &next_row;
                let total_iter = &total_iter;
                s.spawn(move || {
                    let mut done = 0usize;
                    let mut local_iter = 0u64;
                    loop {
                        let y = next_row.fetch_add(1, Ordering::Relaxed);
                        if y >= view.height {
                            break;
                        }
                        let row = rows[y].lock().unwrap().take().expect("row claimed twice");
                        local_iter += render_row(fractal, view, y, row);
                        done += 1;
                    }
                    total_iter.fetch_add(local_iter, Ordering::Relaxed);
                    done
                })
            })
            .collect();
        handles.into_iter().map(|h| h.join().expect("worker panicked")).collect()
    });
    drop(rows);

    let inside_pixels = out.iter().filter(|e| e.is_inside()).count();
    let stats = RenderStats {
        threads,
        elapsed: start.elapsed(),
        rows_per_thread,
        total_iterations: total_iter.into_inner(),
        inside_pixels,
    };
    (out, stats)
}

/// Fill one row; returns an iteration-cost estimate for statistics.
fn render_row(fractal: &Fractal, view: &Viewport, y: usize, row: &mut [Escape]) -> u64 {
    let mut cost = 0u64;
    for (x, slot) in row.iter_mut().enumerate() {
        let (re, im) = view.pixel_to_complex(x, y);
        let e = fractal.escape(re, im);
        cost += match e {
            Escape::Inside => fractal.max_iter as u64,
            Escape::Escaped(nu) => nu.ceil() as u64,
        };
        *slot = e;
    }
    cost
}

/// Single-threaded reference implementation used to verify the parallel one.
pub fn render_serial(fractal: &Fractal, view: &Viewport) -> Vec<Escape> {
    let mut out = Vec::with_capacity(view.width * view.height);
    for y in 0..view.height {
        for x in 0..view.width {
            let (re, im) = view.pixel_to_complex(x, y);
            out.push(fractal.escape(re, im));
        }
    }
    out
}

/// Render straight to a coloured image.
pub fn render(
    fractal: &Fractal,
    view: &Viewport,
    palette: Palette,
    threads: usize,
) -> (Image, RenderStats) {
    let (iters, stats) = render_iterations(fractal, view, threads);
    let mut img = Image::new(view.width, view.height);
    for (i, e) in iters.iter().enumerate() {
        img.set(i % view.width, i / view.width, palette.color(*e, fractal.max_iter));
    }
    (img, stats)
}

/// Heuristic iteration budget for a zoom depth: deeper views need more
/// iterations to resolve the boundary. Grows logarithmically with
/// magnification.
pub fn auto_max_iter(view: &Viewport, base: u32) -> u32 {
    let mag = view.magnification().max(1.0);
    let extra = 50.0 * mag.log10().powf(1.25);
    (base as f64 + extra).min(100_000.0) as u32
}

/// Number of threads to use when the user didn't specify.
pub fn default_threads() -> usize {
    thread::available_parallelism().map(|n| n.get()).unwrap_or(1)
}
