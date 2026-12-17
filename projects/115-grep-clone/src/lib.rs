//! `grepr`: a grep clone built from scratch, including its regex engine.
//!
//! * [`regex`]: parser, Thompson NFA compiler and linear-time matcher
//! * [`cli`]: command-line parsing
//! * [`walk`] and [`glob`]: recursive directory traversal and name filters
//! * [`search`]: the line loop (selection, context, counting, limits)
//! * [`printer`]: output formatting and colors
//! * [`app`]: ties the above together and computes the exit status

pub mod app;
pub mod cli;
pub mod glob;
pub mod printer;
pub mod regex;
pub mod search;
pub mod walk;
