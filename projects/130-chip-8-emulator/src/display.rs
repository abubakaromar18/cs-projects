//! The 64×32 monochrome framebuffer.
//!
//! CHIP-8 draws exclusively by XOR-ing 8-pixel-wide sprites onto the screen.
//! Drawing the same sprite twice erases it, and any pixel turned *off* by a
//! draw is reported as a collision — which is how nearly every CHIP-8 game
//! detects hits.

pub const WIDTH: usize = 64;
pub const HEIGHT: usize = 32;

#[derive(Clone, PartialEq, Eq)]
pub struct Display {
    pixels: [bool; WIDTH * HEIGHT],
    dirty: bool,
}

impl Default for Display {
    fn default() -> Self {
        Self::new()
    }
}

impl std::fmt::Debug for Display {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "Display {{ lit: {} }}\n{}",
            self.lit_count(),
            self.render_ascii('#', '.')
        )
    }
}

impl Display {
    pub fn new() -> Self {
        Display {
            pixels: [false; WIDTH * HEIGHT],
            dirty: true,
        }
    }

    /// Turn every pixel off.
    pub fn clear(&mut self) {
        self.pixels = [false; WIDTH * HEIGHT];
        self.dirty = true;
    }

    /// Is the pixel at (x, y) lit? Out-of-range coordinates read as off.
    pub fn get(&self, x: usize, y: usize) -> bool {
        x < WIDTH && y < HEIGHT && self.pixels[y * WIDTH + x]
    }

    /// Number of lit pixels — handy in tests.
    pub fn lit_count(&self) -> usize {
        self.pixels.iter().filter(|&&p| p).count()
    }

    /// XOR a sprite onto the screen with its top-left corner at (x, y).
    ///
    /// The *starting* coordinate always wraps (x mod 64, y mod 32). Pixels that
    /// then fall past the right or bottom edge are clipped, or wrapped when
    /// `wrap` is set. Returns `true` if any lit pixel was turned off.
    pub fn draw_sprite(&mut self, x: u8, y: u8, sprite: &[u8], wrap: bool) -> bool {
        let x0 = usize::from(x) % WIDTH;
        let y0 = usize::from(y) % HEIGHT;
        let mut collision = false;

        for (row, &bits) in sprite.iter().enumerate() {
            let mut py = y0 + row;
            if py >= HEIGHT {
                if !wrap {
                    break;
                }
                py %= HEIGHT;
            }
            for col in 0..8 {
                if bits & (0x80 >> col) == 0 {
                    continue;
                }
                let mut px = x0 + col;
                if px >= WIDTH {
                    if !wrap {
                        break;
                    }
                    px %= WIDTH;
                }
                let cell = &mut self.pixels[py * WIDTH + px];
                collision |= *cell;
                *cell ^= true;
            }
        }
        self.dirty = true;
        collision
    }

    /// Returns whether the screen changed since the last call, and resets the flag.
    /// Front ends use this to skip redrawing identical frames.
    pub fn take_dirty(&mut self) -> bool {
        std::mem::replace(&mut self.dirty, false)
    }

    /// One text line per pixel row, using `on`/`off` characters.
    pub fn render_ascii(&self, on: char, off: char) -> String {
        let mut out = String::with_capacity((WIDTH + 1) * HEIGHT);
        for y in 0..HEIGHT {
            for x in 0..WIDTH {
                out.push(if self.get(x, y) { on } else { off });
            }
            out.push('\n');
        }
        out
    }

    /// Pack two pixel rows into each text row with Unicode half blocks
    /// (`▀ ▄ █`), so the full screen fits in 64×16 terminal cells while keeping
    /// pixels roughly square.
    pub fn render_half_blocks(&self) -> Vec<String> {
        (0..HEIGHT / 2)
            .map(|row| {
                (0..WIDTH)
                    .map(|x| match (self.get(x, row * 2), self.get(x, row * 2 + 1)) {
                        (true, true) => '█',
                        (true, false) => '▀',
                        (false, true) => '▄',
                        (false, false) => ' ',
                    })
                    .collect()
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn xor_drawing_erases_and_reports_collision() {
        let mut d = Display::new();
        assert!(!d.draw_sprite(0, 0, &[0xFF], false));
        assert_eq!(d.lit_count(), 8);
        assert!(d.draw_sprite(0, 0, &[0xFF], false));
        assert_eq!(d.lit_count(), 0);
    }

    #[test]
    fn partial_overlap_toggles_only_shared_pixels() {
        let mut d = Display::new();
        d.draw_sprite(0, 0, &[0b1111_0000], false);
        assert!(d.draw_sprite(2, 0, &[0b1111_0000], false));
        // pixels 0,1 and 4,5 remain, 2,3 were toggled off.
        let row: Vec<bool> = (0..8).map(|x| d.get(x, 0)).collect();
        assert_eq!(row, [true, true, false, false, true, true, false, false]);
    }

    #[test]
    fn sprites_clip_at_edges_by_default() {
        let mut d = Display::new();
        d.draw_sprite(60, 30, &[0xFF, 0xFF, 0xFF], false);
        assert_eq!(d.lit_count(), 4 * 2);
        assert!(!d.get(0, 0));
    }

    #[test]
    fn sprites_wrap_when_requested() {
        let mut d = Display::new();
        d.draw_sprite(60, 31, &[0xFF, 0xFF], true);
        assert_eq!(d.lit_count(), 16);
        assert!(d.get(63, 31) && d.get(0, 31) && d.get(3, 0));
    }

    #[test]
    fn start_coordinate_always_wraps() {
        let mut d = Display::new();
        d.draw_sprite(64 + 1, 32 + 2, &[0x80], false);
        assert!(d.get(1, 2));
    }

    #[test]
    fn half_block_rendering() {
        let mut d = Display::new();
        d.draw_sprite(0, 0, &[0b1100_0000, 0b1010_0000], false);
        let lines = d.render_half_blocks();
        assert_eq!(lines.len(), 16);
        assert!(lines[0].starts_with("█▀▄ "));
    }

    #[test]
    fn dirty_flag_tracks_changes() {
        let mut d = Display::new();
        assert!(d.take_dirty());
        assert!(!d.take_dirty());
        d.draw_sprite(0, 0, &[1], false);
        assert!(d.take_dirty());
    }
}
