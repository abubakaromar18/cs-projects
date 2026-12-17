//! Runs a search over all operands and determines the exit status.

use std::fs::{self, File, Metadata};
use std::io::{self, BufReader, BufWriter, IsTerminal, Write};
use std::path::{Path, PathBuf};

use crate::cli::{ColorChoice, Mode, Options};
use crate::printer::{Printer, Style};
use crate::regex::Regex;
use crate::search::{Error, Searcher};
use crate::walk::{Filter, Walk};

const BUFFER_SIZE: usize = 64 * 1024;

/// Run the search. `Err` is returned only if writing output failed.
pub fn run(options: &Options) -> io::Result<u8> {
    let regex = match Regex::with_flags(&options.patterns, options.flags) {
        Ok(regex) => regex,
        Err(error) => {
            eprintln!("grepr: {error}");
            return Ok(2);
        }
    };
    if options.max_count == Some(0) {
        return Ok(1); // nothing can ever be selected
    }

    let stdout = io::stdout();
    let terminal = stdout.is_terminal();
    let style = Style {
        color: use_color(options.color, terminal),
        with_filename: false, // decided per operand
        line_numbers: options.line_numbers,
        flush_lines: terminal || options.line_buffered,
    };
    let mut run = Run {
        options,
        filter: Filter::from_options(options),
        searcher: Searcher::new(regex, options),
        printer: Printer::new(BufWriter::with_capacity(BUFFER_SIZE, stdout.lock()), style),
        output: fs::metadata("/dev/stdout").ok().filter(Metadata::is_file),
        selected: false,
        failed: false,
    };
    run.operands()?;
    run.printer.flush()?;

    // -q promises success on a match even if something else went wrong.
    Ok(match (run.selected, run.failed) {
        (true, true) if options.mode == Mode::Quiet => 0,
        (_, true) => 2,
        (true, false) => 0,
        (false, false) => 1,
    })
}

fn use_color(choice: ColorChoice, terminal: bool) -> bool {
    let env = |name| std::env::var_os(name).filter(|value| !value.is_empty());
    match choice {
        ColorChoice::Always => true,
        ColorChoice::Never => false,
        ColorChoice::Auto => {
            terminal && env("NO_COLOR").is_none() && env("TERM").is_some_and(|t| t != "dumb")
        }
    }
}

struct Run<'a, W: Write> {
    options: &'a Options,
    filter: Filter<'a>,
    searcher: Searcher<'a>,
    printer: Printer<W>,
    /// The file standard output is redirected to, if any.
    output: Option<Metadata>,
    selected: bool,
    failed: bool,
}

impl<W: Write> Run<'_, W> {
    fn operands(&mut self) -> io::Result<()> {
        let options = self.options;
        let defaults;
        let paths = if !options.paths.is_empty() {
            &options.paths
        } else if options.recursive {
            defaults = vec![PathBuf::new()]; // the current directory, unprefixed
            &defaults
        } else {
            defaults = vec![PathBuf::from("-")];
            &defaults
        };

        for path in paths {
            if self.finished() {
                break;
            }
            let is_dir = path.as_os_str().is_empty() || path.is_dir();
            let with_filename = options
                .with_filename
                .unwrap_or(paths.len() > 1 || (options.recursive && is_dir));
            self.printer.set_with_filename(with_filename);

            if path.as_os_str() == "-" {
                let stdin = BufReader::with_capacity(BUFFER_SIZE, io::stdin().lock());
                self.input(stdin, "(standard input)".as_ref())?;
            } else if !is_dir {
                if self.filter.allows_file(path) {
                    self.file(path)?;
                }
            } else if !options.recursive {
                self.warn(path, "is a directory (use -r to search it)");
            } else if self.filter.allows_dir(path) {
                for entry in Walk::new(path, self.filter) {
                    match entry {
                        Ok(file) => self.file(&file)?,
                        Err((dir, error)) => self.fail(&dir, &error),
                    }
                    if self.finished() {
                        break;
                    }
                }
            }
        }
        Ok(())
    }

    /// With -q the first selected line answers everything.
    fn finished(&self) -> bool {
        self.options.mode == Mode::Quiet && self.selected
    }

    fn file(&mut self, path: &Path) -> io::Result<()> {
        let opened = File::open(path).and_then(|file| Ok((file.metadata()?, file)));
        let (metadata, file) = match opened {
            Ok(pair) => pair,
            Err(error) => {
                self.fail(path, &error);
                return Ok(());
            }
        };
        // `grepr -r x . > out` would otherwise feed on its own output forever.
        if self
            .output
            .as_ref()
            .is_some_and(|out| same_file(out, &metadata))
            && matches!(self.options.mode, Mode::Lines | Mode::OnlyMatching)
        {
            self.warn(path, "input file is also the output");
            return Ok(());
        }
        self.input(BufReader::with_capacity(BUFFER_SIZE, file), path)
    }

    fn input(&mut self, input: impl io::BufRead, path: &Path) -> io::Result<()> {
        let name = path.as_os_str().as_encoded_bytes();
        match self.searcher.search(input, name, &mut self.printer) {
            Ok(outcome) => {
                self.selected |= outcome.selected;
                if outcome.binary_match {
                    // Keep the notice in order with the matches before it.
                    self.printer.flush()?;
                    eprintln!("grepr: {}: binary file matches", path.display());
                }
            }
            Err(Error::Read(error)) => self.fail(path, &error),
            Err(Error::Write(error)) => return Err(error),
        }
        Ok(())
    }

    fn fail(&mut self, path: &Path, error: &io::Error) {
        let reason = match error.kind() {
            io::ErrorKind::NotFound => "no such file or directory".to_string(),
            io::ErrorKind::PermissionDenied => "permission denied".to_string(),
            _ => error.to_string(),
        };
        self.warn(path, &reason);
    }

    /// Report a problem with one input and carry on with the others.
    fn warn(&mut self, path: &Path, reason: &str) {
        self.failed = true;
        if !self.options.no_messages {
            eprintln!("grepr: {}: {reason}", path.display());
        }
    }
}

#[cfg(unix)]
fn same_file(a: &Metadata, b: &Metadata) -> bool {
    use std::os::unix::fs::MetadataExt;
    (a.dev(), a.ino()) == (b.dev(), b.ino())
}

#[cfg(not(unix))]
fn same_file(_: &Metadata, _: &Metadata) -> bool {
    false
}
