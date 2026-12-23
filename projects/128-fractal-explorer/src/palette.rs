//! Colouring of escape-time results.

use crate::fractal::Escape;

/// Available colour schemes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Palette {
    /// Cosine gradient (Inigo Quilez' technique) – smooth and cyclic.
    Rainbow,
    /// Black → red → yellow → white.
    Fire,
    /// Linear grey ramp; useful for debugging and tests.
    Gray,
}

impl Palette {
    pub fn parse(name: &str) -> Option<Palette> {
        match name.to_ascii_lowercase().as_str() {
            "rainbow" => Some(Palette::Rainbow),
            "fire" => Some(Palette::Fire),
            "gray" | "grey" => Some(Palette::Gray),
            _ => None,
        }
    }

    /// Colour for an escape result. Inside points are black.
    ///
    /// `max_iter` normalises the count; the cyclic palettes additionally use a
    /// log scale so detail stays visible as `max_iter` grows during deep zooms.
    pub fn color(&self, e: Escape, max_iter: u32) -> [u8; 3] {
        let nu = match e {
            Escape::Inside => return [0, 0, 0],
            Escape::Escaped(nu) => nu,
        };
        match self {
            Palette::Gray => {
                let t = (nu / max_iter as f64).clamp(0.0, 1.0);
                let v = to_u8(t.sqrt());
                [v, v, v]
            }
            Palette::Fire => {
                let t = ((nu + 1.0).ln() / (max_iter as f64 + 1.0).ln()).clamp(0.0, 1.0);
                // Three overlapping linear ramps give the classic fire look.
                [to_u8(t * 3.0), to_u8(t * 3.0 - 1.0), to_u8(t * 3.0 - 2.0)]
            }
            Palette::Rainbow => {
                // color(t) = a + b·cos(2π(c·t + d)), per channel.
                // Phase 0.5 starts the gradient dark, so the far exterior stays subdued.
                let t = 0.5 + (nu + 1.0).ln() * 0.35;
                let ch = |d: f64| to_u8(0.5 + 0.5 * (std::f64::consts::TAU * (t + d)).cos());
                [ch(0.0), ch(0.10), ch(0.20)]
            }
        }
    }
}

#[inline]
fn to_u8(v: f64) -> u8 {
    (v.clamp(0.0, 1.0) * 255.0).round() as u8
}
