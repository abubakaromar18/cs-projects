//! Mapping between the pixel grid and the complex plane.

/// A rectangular window onto the complex plane.
///
/// The viewport is defined by its centre and the *height* of the visible
/// region in the imaginary direction. The width follows from the image aspect
/// ratio, so pixels are always square and the picture is never stretched.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Viewport {
    pub center_re: f64,
    pub center_im: f64,
    /// Height of the view in complex units (smaller = deeper zoom).
    pub span: f64,
    pub width: usize,
    pub height: usize,
}

impl Viewport {
    /// The classic full view of the Mandelbrot set.
    pub fn mandelbrot_default(width: usize, height: usize) -> Self {
        Self::new(-0.5, 0.0, 2.5, width, height)
    }

    pub fn new(center_re: f64, center_im: f64, span: f64, width: usize, height: usize) -> Self {
        assert!(width > 0 && height > 0, "image dimensions must be positive");
        assert!(span > 0.0 && span.is_finite(), "span must be positive and finite");
        Self { center_re, center_im, span, width, height }
    }

    /// Size of one pixel in complex units.
    pub fn pixel_size(&self) -> f64 {
        self.span / self.height as f64
    }

    /// Width of the view in complex units.
    pub fn span_re(&self) -> f64 {
        self.pixel_size() * self.width as f64
    }

    /// Complex coordinate of the *centre* of pixel (x, y).
    ///
    /// Row 0 is the top of the image, so the imaginary axis is flipped:
    /// increasing `y` moves down, i.e. towards negative imaginary values.
    pub fn pixel_to_complex(&self, x: usize, y: usize) -> (f64, f64) {
        let ps = self.pixel_size();
        let re = self.center_re + (x as f64 + 0.5 - self.width as f64 / 2.0) * ps;
        let im = self.center_im - (y as f64 + 0.5 - self.height as f64 / 2.0) * ps;
        (re, im)
    }

    /// Inverse of [`pixel_to_complex`](Self::pixel_to_complex): the (possibly
    /// fractional, possibly out-of-range) pixel position of a complex point.
    pub fn complex_to_pixel(&self, re: f64, im: f64) -> (f64, f64) {
        let ps = self.pixel_size();
        let x = (re - self.center_re) / ps + self.width as f64 / 2.0 - 0.5;
        let y = -(im - self.center_im) / ps + self.height as f64 / 2.0 - 0.5;
        (x, y)
    }

    /// Zoom by `factor` (> 1 zooms in) keeping the centre fixed.
    pub fn zoom(&self, factor: f64) -> Self {
        assert!(factor > 0.0, "zoom factor must be positive");
        Self { span: self.span / factor, ..*self }
    }

    /// Zoom by `factor` keeping the complex point under pixel (px, py) fixed on
    /// screen – the behaviour of "scroll to zoom at the cursor" in map apps.
    ///
    /// Derivation: a point p stays put if `p - c_new = (p - c_old) / factor`,
    /// hence `c_new = p - (p - c_old) / factor`.
    pub fn zoom_at(&self, px: f64, py: f64, factor: f64) -> Self {
        assert!(factor > 0.0, "zoom factor must be positive");
        let ps = self.pixel_size();
        let p_re = self.center_re + (px + 0.5 - self.width as f64 / 2.0) * ps;
        let p_im = self.center_im - (py + 0.5 - self.height as f64 / 2.0) * ps;
        Self {
            center_re: p_re - (p_re - self.center_re) / factor,
            center_im: p_im - (p_im - self.center_im) / factor,
            span: self.span / factor,
            ..*self
        }
    }

    /// Move the view by a number of pixels.
    pub fn pan_pixels(&self, dx: f64, dy: f64) -> Self {
        let ps = self.pixel_size();
        Self {
            center_re: self.center_re + dx * ps,
            center_im: self.center_im - dy * ps,
            ..*self
        }
    }

    /// Same view in the plane, different output resolution.
    pub fn with_size(&self, width: usize, height: usize) -> Self {
        Self::new(self.center_re, self.center_im, self.span, width, height)
    }

    /// Magnification relative to the default 2.5-unit-tall view.
    pub fn magnification(&self) -> f64 {
        2.5 / self.span
    }

    /// `f64` has a 52-bit mantissa (~2.2e-16 relative precision). Once a pixel
    /// is smaller than a few ULPs of the coordinates, neighbouring pixels map
    /// to the same complex number and the image becomes blocky.
    pub fn near_precision_limit(&self) -> bool {
        let magnitude = self.center_re.abs().max(self.center_im.abs()).max(1.0);
        self.pixel_size() < magnitude * f64::EPSILON * 64.0
    }
}
