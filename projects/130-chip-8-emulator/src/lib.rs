//! # chip8 — a complete CHIP-8 interpreter
//!
//! The crate is split along the same lines as the real machine:
//!
//! * [`instruction`] — decoding and encoding of the 35 opcodes into a typed enum
//! * [`cpu`] — the [`Chip8`] machine: memory, registers, stack, timers, execution
//! * [`display`] — the 64×32 monochrome XOR framebuffer
//! * [`keypad`] — the 16-key hexadecimal keypad and keyboard mapping
//! * [`quirks`] — behaviour differences between historical interpreters
//! * [`asm`] / [`disasm`] — a two-pass assembler and a disassembler
//! * [`demo`] — a small built-in game, written in CHIP-8 assembly
//!
//! The binary (`src/main.rs`) adds a terminal front end on top of the library.

pub mod asm;
pub mod cpu;
pub mod demo;
pub mod disasm;
pub mod display;
pub mod font;
pub mod instruction;
pub mod keypad;
pub mod quirks;

pub use cpu::{Chip8, EmuError};
pub use instruction::Instruction;
pub use quirks::Quirks;
