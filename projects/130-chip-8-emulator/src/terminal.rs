//! Terminal front end: raw-mode input and ANSI rendering, with no external crates.
//!
//! Raw mode is switched on with `stty` (Unix terminals) and restored by
//! `Drop`, so the terminal is put back even when the emulator stops on an error.

use std::io::{self, Read, Write};
use std::process::{Command, Stdio};
use std::sync::mpsc::{self, Receiver};
use std::thread;

use chip8::display::WIDTH;
use chip8::Chip8;

/// RAII guard: raw, no-echo terminal with a hidden cursor while alive.
pub struct RawMode {
    saved: String,
}

impl RawMode {
    pub fn enable() -> io::Result<Self> {
        let out = Command::new("stty")
            .arg("-g")
            .stdin(Stdio::inherit())
            .output()?;
        if !out.status.success() {
            return Err(io::Error::other(
                "stdin is not a terminal (try `chip8 headless`)",
            ));
        }
        let saved = String::from_utf8_lossy(&out.stdout).trim().to_string();
        let status = Command::new("stty")
            .args(["raw", "-echo"])
            .stdin(Stdio::inherit())
            .status()?;
        if !status.success() {
            return Err(io::Error::other(
                "could not switch the terminal to raw mode",
            ));
        }
        print!("\x1b[?25l\x1b[2J");
        io::stdout().flush()?;
        Ok(RawMode { saved })
    }
}

impl Drop for RawMode {
    fn drop(&mut self) {
        let _ = Command::new("stty")
            .arg(&self.saved)
            .stdin(Stdio::inherit())
            .status();
        print!("\x1b[?25h\x1b[0m\r\n");
        let _ = io::stdout().flush();
    }
}

/// Read stdin byte-by-byte on a background thread so the emulation loop never blocks.
pub fn spawn_input_thread() -> Receiver<u8> {
    let (tx, rx) = mpsc::channel();
    thread::spawn(move || {
        let mut stdin = io::stdin();
        let mut buf = [0u8; 1];
        while let Ok(1) = stdin.read(&mut buf) {
            if tx.send(buf[0]).is_err() {
                break;
            }
        }
    });
    rx
}

/// Build one full frame: bordered screen plus a status line. `\r\n` because
/// raw mode disables output newline translation.
pub fn frame(emu: &Chip8, status: &str) -> String {
    let mut out = String::from("\x1b[H");
    let bar = "─".repeat(WIDTH);
    out += &format!("┌{bar}┐\r\n");
    for line in emu.display.render_half_blocks() {
        out += &format!("│{line}│\r\n");
    }
    out += &format!("└{bar}┘\r\n");
    out += &format!(
        " PC {:03X}  I {:03X}  DT {:3}  ST {:3}  {}\x1b[K\r\n",
        emu.pc(),
        emu.i(),
        emu.delay_timer(),
        emu.sound_timer(),
        status
    );
    out += " keys: 1234/QWER/ASDF/ZXCV   P pause   Esc quit\x1b[K\r\n";
    out
}
