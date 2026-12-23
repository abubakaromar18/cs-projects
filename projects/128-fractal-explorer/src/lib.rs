//! Fractal Explorer: escape-time fractals rendered in parallel.
//!
//! The crate is split into small, independently testable layers:
//!
//! * [`viewport`] – maps pixel coordinates to points of the complex plane and
//!   implements zooming (including "zoom about the cursor").
//! * [`fractal`]  – the escape-time iteration itself (Mandelbrot, Julia,
//!   Burning Ship) with smooth (continuous) iteration counts.
//! * [`palette`]  – turns iteration counts into RGB colours.
//! * [`render`]   – the multithreaded renderer: worker threads pull rows from a
//!   shared atomic counter (dynamic load balancing).
//! * [`image`]    – an RGB buffer plus PPM and dependency-free PNG encoders.
//! * [`ascii`]    – a terminal preview so the explorer works without a GUI.

pub mod ascii;
pub mod fractal;
pub mod image;
pub mod palette;
pub mod render;
pub mod viewport;

pub use fractal::{Fractal, Kind};
pub use image::Image;
pub use palette::Palette;
pub use render::{render, render_iterations, render_serial, RenderStats};
pub use viewport::Viewport;
