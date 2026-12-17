//! Output formatting: prefixes, separators and highlighting.

use std::io::{self, Write};

// The same SGR sequences as GNU grep's defaults. "\x1b[K" keeps a background
// color from bleeding when a line wraps at the bottom of the screen.
const MATCH: &str = "01;31";
const FILENAME: &str = "35";
const LINE_NUMBER: &str = "32";
const SEPARATOR: &str = "36";

/// Whether a line was selected or is only shown as context.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LineKind {
    Selected,
    Context,
}

impl LineKind {
    fn separator(self) -> &'static str {
        match self {
            LineKind::Selected => ":",
            LineKind::Context => "-",
        }
    }
}

#[derive(Debug, Clone, Copy, Default)]
pub struct Style {
    pub color: bool,
    pub with_filename: bool,
    pub line_numbers: bool,
    pub flush_lines: bool,
}

pub struct Printer<W: Write> {
    out: W,
    style: Style,
}

impl<W: Write> Printer<W> {
    pub fn new(out: W, style: Style) -> Printer<W> {
        Printer { out, style }
    }

    pub fn set_with_filename(&mut self, on: bool) {
        self.style.with_filename = on;
    }

    pub fn color(&self) -> bool {
        self.style.color
    }

    pub fn flush(&mut self) -> io::Result<()> {
        self.out.flush()
    }

    /// Print a line, highlighting `spans` if color is on. A missing final
    /// newline in the input is supplied.
    pub fn line(
        &mut self,
        name: &[u8],
        number: u64,
        kind: LineKind,
        text: &[u8],
        spans: &[(usize, usize)],
    ) -> io::Result<()> {
        self.prefix(name, number, kind)?;
        let mut printed = 0;
        if self.style.color {
            for &(start, end) in spans {
                self.out.write_all(&text[printed..start])?;
                self.paint(MATCH, &text[start..end])?;
                printed = end;
            }
        }
        self.out.write_all(&text[printed..])?;
        self.end_line()
    }

    /// Print one match on a line of its own (`-o`).
    pub fn only_match(&mut self, name: &[u8], number: u64, text: &[u8]) -> io::Result<()> {
        self.line(name, number, LineKind::Selected, text, &[(0, text.len())])
    }

    /// Print the `--` between groups of context.
    pub fn group_separator(&mut self) -> io::Result<()> {
        self.paint(SEPARATOR, b"--")?;
        self.end_line()
    }

    pub fn count(&mut self, name: &[u8], count: u64) -> io::Result<()> {
        if self.style.with_filename {
            self.paint(FILENAME, name)?;
            self.paint(SEPARATOR, b":")?;
        }
        write!(self.out, "{count}")?;
        self.end_line()
    }

    pub fn file_name(&mut self, name: &[u8]) -> io::Result<()> {
        self.paint(FILENAME, name)?;
        self.end_line()
    }

    fn prefix(&mut self, name: &[u8], number: u64, kind: LineKind) -> io::Result<()> {
        let separator = kind.separator().as_bytes();
        if self.style.with_filename {
            self.paint(FILENAME, name)?;
            self.paint(SEPARATOR, separator)?;
        }
        if self.style.line_numbers {
            self.paint(LINE_NUMBER, number.to_string().as_bytes())?;
            self.paint(SEPARATOR, separator)?;
        }
        Ok(())
    }

    fn paint(&mut self, color: &str, text: &[u8]) -> io::Result<()> {
        if !self.style.color {
            return self.out.write_all(text);
        }
        write!(self.out, "\x1b[{color}m\x1b[K")?;
        self.out.write_all(text)?;
        self.out.write_all(b"\x1b[m\x1b[K")
    }

    fn end_line(&mut self) -> io::Result<()> {
        self.out.write_all(b"\n")?;
        if self.style.flush_lines {
            self.out.flush()?;
        }
        Ok(())
    }
}
