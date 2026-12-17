//! The per-file line loop: selecting lines, keeping context, counting.

use std::collections::VecDeque;
use std::io::{self, BufRead, Write};

use crate::cli::{Mode, Options};
use crate::printer::{LineKind, Printer};
use crate::regex::Regex;

/// Failure while searching one file. Read errors concern only that file;
/// write errors mean that output is broken and the run should stop.
#[derive(Debug)]
pub enum Error {
    Read(io::Error),
    Write(io::Error),
}

/// What was learned about one input.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Outcome {
    /// Whether any line was selected.
    pub selected: bool,
    /// Whether output was withheld because the input is binary.
    pub binary_match: bool,
}

/// Searches any number of inputs with one set of options.
pub struct Searcher<'a> {
    regex: Regex,
    options: &'a Options,
    before: usize,
    after: usize,
    /// Whether `--` separates groups, which depends on a context option being
    /// *given*: `-A0` enables it too.
    separate_groups: bool,
    /// Whether any group has been printed yet, in any file.
    printed_any: bool,
    /// Recent unprinted lines, oldest first, at most `before` of them.
    history: VecDeque<Vec<u8>>,
}

impl<'a> Searcher<'a> {
    pub fn new(regex: Regex, options: &'a Options) -> Searcher<'a> {
        let has_context = options.mode == Mode::Lines;
        let context = |lines: Option<usize>| lines.filter(|_| has_context).unwrap_or(0);
        Searcher {
            regex,
            options,
            before: context(options.before),
            after: context(options.after),
            separate_groups: has_context && (options.before.is_some() || options.after.is_some()),
            printed_any: false,
            history: VecDeque::new(),
        }
    }

    /// Search `input`, and print according to the mode.
    pub fn search<R: BufRead, W: Write>(
        &mut self,
        mut input: R,
        name: &[u8],
        printer: &mut Printer<W>,
    ) -> Result<Outcome, Error> {
        let options = self.options;
        let limit = options.max_count.unwrap_or(u64::MAX);
        // A NUL in the first block marks the input as binary.
        let binary = !options.text && input.fill_buf().map_err(Error::Read)?.contains(&0);

        self.history.clear();
        let mut selected = 0u64;
        let mut binary_match = false;
        let mut number = 0u64;
        let mut after_left = 0;
        let mut last_printed: Option<u64> = None;
        let mut line = Vec::new();

        // Once the limit is reached, go on only for trailing context.
        while selected < limit || after_left > 0 {
            line.clear();
            if input.read_until(b'\n', &mut line).map_err(Error::Read)? == 0 {
                break;
            }
            if line.last() == Some(&b'\n') {
                line.pop();
            }
            number += 1;

            let is_selected = selected < limit && self.regex.is_match(&line) != options.invert;
            if is_selected {
                selected += 1;
                match options.mode {
                    Mode::Count => continue,
                    // One selected line settles the question for these.
                    Mode::Quiet | Mode::FilesWithMatches | Mode::FilesWithoutMatch => break,
                    Mode::Lines | Mode::OnlyMatching if binary => {
                        binary_match = true;
                        break;
                    }
                    Mode::OnlyMatching => {
                        // Inverted lines contain no match to print.
                        if !options.invert {
                            for (start, end) in self.regex.find_all(&line) {
                                printer
                                    .only_match(name, number, &line[start..end])
                                    .map_err(Error::Write)?;
                            }
                        }
                    }
                    Mode::Lines => {
                        self.print_group_start(name, number, last_printed, printer)
                            .map_err(Error::Write)?;
                        self.print_line(name, number, LineKind::Selected, &line, printer)
                            .map_err(Error::Write)?;
                        last_printed = Some(number);
                        after_left = self.after;
                    }
                }
            } else if after_left > 0 {
                after_left -= 1;
                self.print_line(name, number, LineKind::Context, &line, printer)
                    .map_err(Error::Write)?;
                last_printed = Some(number);
            } else if self.before > 0 {
                self.remember(&mut line);
            }
        }

        match options.mode {
            Mode::Count => printer.count(name, selected),
            Mode::FilesWithMatches if selected > 0 => printer.file_name(name),
            Mode::FilesWithoutMatch if selected == 0 => printer.file_name(name),
            _ => Ok(()),
        }
        .map_err(Error::Write)?;
        Ok(Outcome {
            selected: selected > 0,
            binary_match,
        })
    }

    /// Keep `line` as possible leading context, recycling the oldest buffer.
    fn remember(&mut self, line: &mut Vec<u8>) {
        let recycled = if self.history.len() == self.before {
            self.history.pop_front().unwrap_or_default()
        } else {
            Vec::new()
        };
        self.history.push_back(std::mem::replace(line, recycled));
    }

    /// Before selected line `number`: the group separator, if there is a gap
    /// since the last printed line, and then the leading context.
    fn print_group_start<W: Write>(
        &mut self,
        name: &[u8],
        number: u64,
        last_printed: Option<u64>,
        printer: &mut Printer<W>,
    ) -> io::Result<()> {
        let first = number - self.history.len() as u64;
        let contiguous = last_printed.is_some_and(|last| last + 1 == first);
        if self.separate_groups && self.printed_any && !contiguous {
            printer.group_separator()?;
        }
        self.printed_any = true;
        let history = std::mem::take(&mut self.history);
        for (line, number) in history.iter().zip(first..) {
            self.print_line(name, number, LineKind::Context, line, printer)?;
        }
        Ok(())
    }

    fn print_line<W: Write>(
        &mut self,
        name: &[u8],
        number: u64,
        kind: LineKind,
        line: &[u8],
        printer: &mut Printer<W>,
    ) -> io::Result<()> {
        // With -v it is the context lines that contain matches.
        let has_matches = (kind == LineKind::Selected) != self.options.invert;
        let spans = if printer.color() && has_matches {
            self.regex.find_all(line)
        } else {
            Vec::new()
        };
        printer.line(name, number, kind, line, &spans)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::printer::Style;

    const TEXT: &str = "one\ntwo\nthree\nfour\nfive\nsix\nseven\neight";

    fn search(pattern: &str, options: Options, text: &str) -> (String, Outcome) {
        let mut out = Vec::new();
        let style = Style {
            line_numbers: true,
            ..Style::default()
        };
        let regex = Regex::new(pattern).unwrap();
        let mut printer = Printer::new(&mut out, style);
        let found = Searcher::new(regex, &options)
            .search(text.as_bytes(), b"f", &mut printer)
            .unwrap();
        (String::from_utf8(out).unwrap(), found)
    }

    #[test]
    fn prints_selected_lines_and_supplies_final_newline() {
        let (out, found) = search("^e|^o", Options::default(), TEXT);
        assert_eq!(out, "1:one\n8:eight\n");
        assert!(found.selected);
    }

    #[test]
    fn overlapping_context_is_merged_and_gaps_are_marked() {
        let options = Options {
            before: Some(1),
            after: Some(1),
            ..Options::default()
        };
        let (out, _) = search("two|four|eight", options, TEXT);
        assert_eq!(
            out,
            "1-one\n2:two\n3-three\n4:four\n5-five\n--\n7-seven\n8:eight\n"
        );
    }

    #[test]
    fn adjacent_groups_have_no_separator() {
        let options = Options {
            before: Some(1),
            after: Some(1),
            ..Options::default()
        };
        let (out, _) = search("one|four", options, TEXT);
        assert_eq!(out, "1:one\n2-two\n3-three\n4:four\n5-five\n");
    }

    #[test]
    fn limit_still_prints_trailing_context() {
        let options = Options {
            max_count: Some(1),
            after: Some(2),
            ..Options::default()
        };
        assert_eq!(search("t", options, TEXT).0, "2:two\n3-three\n4-four\n");
    }

    #[test]
    fn count_ignores_context_and_honours_invert() {
        let options = Options {
            mode: Mode::Count,
            invert: true,
            after: Some(3),
            ..Options::default()
        };
        assert_eq!(search("e", options, TEXT).0, "3\n");
    }

    #[test]
    fn binary_input_is_reported_not_printed() {
        let (out, found) = search("b", Options::default(), "a\0\nb\nb\n");
        assert_eq!(out, "");
        assert!(found.selected && found.binary_match);
    }
}
