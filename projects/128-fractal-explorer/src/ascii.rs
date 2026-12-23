//! Terminal preview: map escape counts to a character ramp.

use crate::fractal::{Escape, Fractal};
use crate::render::render_iterations;
use crate::viewport::Viewport;

/// From "far outside" to "almost inside". Inside points are drawn as '@'.
const RAMP: &[u8] = b" .:-=+*#%";

/// Render the view as text, `cols` × `rows` characters.
///
/// Terminal cells are roughly twice as tall as they are wide, so the
/// viewport is sampled with a horizontal pixel count of `cols` but the
/// imaginary span is preserved by using `rows * 2` virtual rows and taking
/// every other one.
pub fn render_ascii(fractal: &Fractal, view: &Viewport, cols: usize, rows: usize, threads: usize) -> String {
    let v = view.with_size(cols, rows * 2);
    let (iters, _) = render_iterations(fractal, &v, threads);
    let mut s = String::with_capacity((cols + 1) * rows);
    for r in 0..rows {
        let y = r * 2;
        for x in 0..cols {
            s.push(char_for(iters[y * cols + x], fractal.max_iter));
        }
        s.push('\n');
    }
    s
}

fn char_for(e: Escape, max_iter: u32) -> char {
    match e {
        Escape::Inside => '@',
        Escape::Escaped(nu) => {
            // A fractional power spreads the (mostly small) escape counts over the ramp.
            let t = (nu / max_iter as f64).powf(0.35).clamp(0.0, 0.999);
            RAMP[(t * RAMP.len() as f64) as usize] as char
        }
    }
}
