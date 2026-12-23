//! Escape-time iteration.
//!
//! For each point we iterate `z ← f(z, c)` and count the steps until
//! `|z| > R`. Points that never escape within `max_iter` steps are treated as
//! members of the set.

/// Which family of fractal to iterate.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Kind {
    /// `z ← z² + c`, `z₀ = 0`, `c` = pixel.
    Mandelbrot,
    /// `z ← z² + k`, `z₀` = pixel, `k` fixed.
    Julia { k_re: f64, k_im: f64 },
    /// `z ← (|Re z| + i|Im z|)² + c` – the "Burning Ship".
    BurningShip,
}

impl Kind {
    /// Parse a CLI name. Julia takes its constant separately.
    pub fn parse(name: &str, julia_k: (f64, f64)) -> Option<Kind> {
        match name.to_ascii_lowercase().as_str() {
            "mandelbrot" | "m" => Some(Kind::Mandelbrot),
            "julia" | "j" => Some(Kind::Julia { k_re: julia_k.0, k_im: julia_k.1 }),
            "burning-ship" | "burningship" | "ship" | "b" => Some(Kind::BurningShip),
            _ => None,
        }
    }
}

/// Bailout radius. A large radius (rather than the minimal 2) makes the
/// smooth-colouring formula below accurate, eliminating visible banding.
const BAILOUT: f64 = 256.0;
const BAILOUT_SQ: f64 = BAILOUT * BAILOUT;

/// Iteration result for one point.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Escape {
    /// Did not escape within the iteration budget.
    Inside,
    /// Escaped; carries the *smooth* (fractional) iteration count.
    Escaped(f64),
}

impl Escape {
    pub fn is_inside(&self) -> bool {
        matches!(self, Escape::Inside)
    }
}

/// A fully configured fractal.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Fractal {
    pub kind: Kind,
    pub max_iter: u32,
}

impl Fractal {
    pub fn new(kind: Kind, max_iter: u32) -> Self {
        assert!(max_iter > 0, "max_iter must be positive");
        Self { kind, max_iter }
    }

    /// Iterate the point (re, im).
    pub fn escape(&self, re: f64, im: f64) -> Escape {
        match self.kind {
            Kind::Mandelbrot => {
                if in_main_cardioid_or_bulb(re, im) {
                    return Escape::Inside;
                }
                iterate(0.0, 0.0, re, im, self.max_iter, false)
            }
            Kind::Julia { k_re, k_im } => iterate(re, im, k_re, k_im, self.max_iter, false),
            Kind::BurningShip => iterate(0.0, 0.0, re, im, self.max_iter, true),
        }
    }
}

/// Core loop, shared by all kinds. Written with separate real/imaginary
/// `f64`s (no complex type) so the compiler keeps everything in registers.
#[inline]
fn iterate(mut zr: f64, mut zi: f64, cr: f64, ci: f64, max_iter: u32, abs_fold: bool) -> Escape {
    // Periodicity checking (Brent's algorithm): if z returns exactly to a
    // previously saved value, the orbit is cyclic and will never escape. This
    // makes interior points – the slowest ones – dramatically cheaper.
    let mut saved_r = zr;
    let mut saved_i = zi;
    let mut period_len: u32 = 8;
    let mut since_save: u32 = 0;

    let mut zr2 = zr * zr;
    let mut zi2 = zi * zi;
    for n in 0..max_iter {
        if abs_fold {
            zr = zr.abs();
            zi = zi.abs();
        }
        // (zr + i zi)² = zr² - zi² + 2 i zr zi
        zi = 2.0 * zr * zi + ci;
        zr = zr2 - zi2 + cr;
        zr2 = zr * zr;
        zi2 = zi * zi;
        let mag2 = zr2 + zi2;
        if mag2 > BAILOUT_SQ {
            return Escape::Escaped(smooth(n + 1, mag2));
        }
        if zr == saved_r && zi == saved_i {
            return Escape::Inside;
        }
        since_save += 1;
        if since_save == period_len {
            since_save = 0;
            period_len = period_len.saturating_mul(2);
            saved_r = zr;
            saved_i = zi;
        }
    }
    Escape::Inside
}

/// Normalised iteration count:  `ν = n + 1 − log₂(log |z|)`, rebased so that
/// the value is continuous across iteration bands. Using the bailout radius R
/// keeps ν roughly in [n−1, n+1].
#[inline]
fn smooth(n: u32, mag2: f64) -> f64 {
    let log_zn = 0.5 * mag2.ln(); // ln |z|
    let nu = (log_zn / BAILOUT.ln()).log2();
    (n as f64 + 1.0 - nu).max(0.0)
}

/// Closed-form membership tests for the two largest components of the
/// Mandelbrot set. Points there need the full `max_iter` iterations otherwise.
///
/// * Main cardioid: `q(q + (x − ¼)) ≤ ¼y²`, where `q = (x − ¼)² + y²`.
/// * Period-2 bulb: disc of radius ¼ centred at −1.
pub fn in_main_cardioid_or_bulb(x: f64, y: f64) -> bool {
    let xm = x - 0.25;
    let y2 = y * y;
    let q = xm * xm + y2;
    if q * (q + xm) <= 0.25 * y2 {
        return true;
    }
    let xp = x + 1.0;
    xp * xp + y2 <= 0.0625
}
