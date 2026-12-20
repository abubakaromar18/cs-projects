//! `fim` — a dependency-free file integrity monitor.
//!
//! Pipeline: [`scan`] walks a directory into a [`baseline::Baseline`]
//! snapshot (hashing contents with the from-scratch [`sha256`] module), the
//! snapshot is serialised and sealed with HMAC-SHA256, and later scans are
//! compared to it by [`diff::compare`], which classifies every change by
//! severity. [`app`] wires this into the `fim` command-line tool.

pub mod app;
pub mod baseline;
pub mod diff;
pub mod glob;
pub mod scan;
pub mod sha256;
