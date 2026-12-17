//! Hand-written parser for GNU-style command lines.
//!
//! Supports clustered short options (`-rin`), attached or separate values
//! (`-A2`, `-A 2`, `--after-context=2`), options after operands, and `--`.

use std::ffi::OsString;
use std::path::PathBuf;

use crate::glob::Glob;
use crate::regex::Flags;

pub const HELP: &str = "\
Usage: grepr [OPTION]... PATTERN [FILE]...
   or: grepr [OPTION]... -e PATTERN... [FILE]...
Print lines that match a regular expression. With no FILE, read standard
input, or search the current directory if -r is given. FILE '-' is standard input.

Matching:
  -e, --regexp=PATTERN        pattern to search for; may be repeated
  -F, --fixed-strings         treat patterns as plain strings
  -i, --ignore-case           ignore case distinctions
  -w, --word-regexp           match only whole words
  -x, --line-regexp           match only whole lines
  -v, --invert-match          select the lines that do not match

Output:
  -n, --line-number           print line numbers
  -H, --with-filename         always print file names
  -h, --no-filename           never print file names
  -o, --only-matching         print only the matched parts of lines
  -c, --count                 print a count of selected lines per file
  -l, --files-with-matches    print only names of files with selected lines
  -L, --files-without-match   print only names of files without any
  -m, --max-count=NUM         stop after NUM selected lines per file
  -q, --quiet                 print nothing; exit at the first match
  -s, --no-messages           suppress messages about unreadable files
      --color[=WHEN]          highlight: 'auto' (default), 'always', 'never'
      --line-buffered         flush after every line

Context:
  -A, --after-context=NUM     print NUM lines after each match
  -B, --before-context=NUM    print NUM lines before each match
  -C, --context=NUM           print NUM lines on both sides

File selection:
  -r, --recursive             search directories recursively
      --include=GLOB          search only files matching GLOB
      --exclude=GLOB          skip files matching GLOB
      --exclude-dir=GLOB      do not descend into directories matching GLOB
      --no-hidden             with -r, skip names starting with '.'
  -a, --text                  treat binary files as text

      --help                  show this help
  -V, --version               show the version

Exit status: 0 if a line was selected, 1 if not, 2 if an error occurred.
";

#[derive(Debug)]
pub enum Command {
    Help,
    Version,
    Search(Box<Options>),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum ColorChoice {
    #[default]
    Auto,
    Always,
    Never,
}

/// What to print for each file.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Mode {
    #[default]
    Lines,
    OnlyMatching,
    Count,
    FilesWithMatches,
    FilesWithoutMatch,
    Quiet,
}

#[derive(Debug, Default)]
pub struct Options {
    pub patterns: Vec<String>,
    pub flags: Flags,
    pub invert: bool,
    pub mode: Mode,
    pub line_numbers: bool,
    /// `None` decides from the operands.
    pub with_filename: Option<bool>,
    pub max_count: Option<u64>,
    pub before: Option<usize>,
    pub after: Option<usize>,
    pub recursive: bool,
    pub include: Vec<Glob>,
    pub exclude: Vec<Glob>,
    pub exclude_dir: Vec<Glob>,
    pub no_hidden: bool,
    pub text: bool,
    pub no_messages: bool,
    pub color: ColorChoice,
    pub line_buffered: bool,
    pub paths: Vec<PathBuf>,
}

/// Long option, its short equivalent (if any), and whether it takes a value.
/// `--color` is special: its value is optional and must be attached.
const LONG_OPTIONS: &[(&str, char, bool)] = &[
    ("regexp", 'e', true),
    ("fixed-strings", 'F', false),
    ("extended-regexp", 'E', false),
    ("ignore-case", 'i', false),
    ("word-regexp", 'w', false),
    ("line-regexp", 'x', false),
    ("invert-match", 'v', false),
    ("line-number", 'n', false),
    ("with-filename", 'H', false),
    ("no-filename", 'h', false),
    ("only-matching", 'o', false),
    ("count", 'c', false),
    ("files-with-matches", 'l', false),
    ("files-without-match", 'L', false),
    ("max-count", 'm', true),
    ("quiet", 'q', false),
    ("silent", 'q', false),
    ("no-messages", 's', false),
    ("after-context", 'A', true),
    ("before-context", 'B', true),
    ("context", 'C', true),
    ("recursive", 'r', false),
    ("text", 'a', false),
    ("version", 'V', false),
];

/// Parse the arguments following the program name.
pub fn parse(args: impl IntoIterator<Item = OsString>) -> Result<Command, String> {
    let mut args = args.into_iter();
    let mut options = Options::default();
    let mut operands: Vec<OsString> = Vec::new();

    while let Some(arg) = args.next() {
        let bytes = arg.as_encoded_bytes();
        if bytes == b"--" {
            operands.extend(args.by_ref());
        } else if bytes == b"-" || !bytes.starts_with(b"-") {
            operands.push(arg);
        } else {
            let text = into_text(arg)?;
            let mut next = || args.next().map(into_text).transpose();
            let early = match text.strip_prefix("--") {
                Some(long) => parse_long(&mut options, long, &mut next)?,
                None => parse_cluster(&mut options, &text[1..], &mut next)?,
            };
            if let Some(command) = early {
                return Ok(command);
            }
        }
    }

    let mut operands = operands.into_iter();
    if options.patterns.is_empty() {
        let pattern = operands.next().ok_or("no pattern given")?;
        add_patterns(&mut options, &into_text(pattern)?);
    }
    options.paths = operands.map(PathBuf::from).collect();
    Ok(Command::Search(Box::new(options)))
}

type NextValue<'a> = dyn FnMut() -> Result<Option<String>, String> + 'a;

fn parse_long(
    options: &mut Options,
    text: &str,
    next: &mut NextValue,
) -> Result<Option<Command>, String> {
    let (name, attached) = match text.split_once('=') {
        Some((name, value)) => (name, Some(value.to_string())),
        None => (text, None),
    };
    let takes_no_value = || format!("option '--{name}' does not take a value");

    if let Some(&(_, short, takes_value)) = LONG_OPTIONS.iter().find(|(long, ..)| *long == name) {
        if !takes_value {
            return match attached {
                Some(_) => Err(takes_no_value()),
                None => apply_flag(options, short),
            };
        }
        let value = required_value(attached, next, &format!("--{name}"))?;
        return apply_value(options, short, &value).map(|()| None);
    }

    match name {
        "include" | "exclude" | "exclude-dir" => {
            let value = required_value(attached, next, &format!("--{name}"))?;
            let globs = match name {
                "include" => &mut options.include,
                "exclude" => &mut options.exclude,
                _ => &mut options.exclude_dir,
            };
            globs.push(Glob::new(value.trim_end_matches('/')));
        }
        "color" | "colour" => {
            options.color = match attached.as_deref() {
                None | Some("auto") => ColorChoice::Auto,
                Some("always") => ColorChoice::Always,
                Some("never") => ColorChoice::Never,
                Some(other) => return Err(format!("invalid argument '{other}' for '--{name}'")),
            }
        }
        "help" | "no-hidden" | "line-buffered" if attached.is_some() => {
            return Err(takes_no_value())
        }
        "help" => return Ok(Some(Command::Help)),
        "no-hidden" => options.no_hidden = true,
        "line-buffered" => options.line_buffered = true,
        _ => return Err(format!("unknown option '--{name}'")),
    }
    Ok(None)
}

/// Parse short options sharing one dash. An option that takes a value uses the
/// rest of the cluster if there is any, else the next argument.
fn parse_cluster(
    options: &mut Options,
    cluster: &str,
    next: &mut NextValue,
) -> Result<Option<Command>, String> {
    // The historical shorthand: -3 means -C 3.
    if cluster.bytes().all(|b| b.is_ascii_digit()) {
        apply_value(options, 'C', cluster)?;
        return Ok(None);
    }
    for (i, c) in cluster.char_indices() {
        if LONG_OPTIONS.iter().any(|&(_, s, value)| s == c && value) {
            let rest = &cluster[i + c.len_utf8()..];
            let attached = (!rest.is_empty()).then(|| rest.to_string());
            let value = required_value(attached, next, &format!("-{c}"))?;
            apply_value(options, c, &value)?;
            return Ok(None);
        }
        if let Some(command) = apply_flag(options, c)? {
            return Ok(Some(command));
        }
    }
    Ok(None)
}

fn required_value(
    attached: Option<String>,
    next: &mut NextValue,
    option: &str,
) -> Result<String, String> {
    match attached {
        Some(value) => Ok(value),
        None => next()?.ok_or_else(|| format!("option '{option}' requires a value")),
    }
}

fn apply_flag(options: &mut Options, flag: char) -> Result<Option<Command>, String> {
    match flag {
        'F' => options.flags.fixed = true,
        'E' => options.flags.fixed = false, // the default syntax, accepted for habit's sake
        'i' => options.flags.ignore_case = true,
        'w' => options.flags.word = true,
        'x' => options.flags.line = true,
        'v' => options.invert = true,
        'n' => options.line_numbers = true,
        'H' => options.with_filename = Some(true),
        'h' => options.with_filename = Some(false),
        'o' => raise_mode(options, Mode::OnlyMatching),
        'c' => raise_mode(options, Mode::Count),
        'l' => raise_mode(options, Mode::FilesWithMatches),
        'L' => raise_mode(options, Mode::FilesWithoutMatch),
        'q' => raise_mode(options, Mode::Quiet),
        's' => options.no_messages = true,
        'r' => options.recursive = true,
        'a' => options.text = true,
        'V' => return Ok(Some(Command::Version)),
        _ => return Err(format!("unknown option '-{flag}'")),
    }
    Ok(None)
}

/// When several output modes are given, the terser one wins regardless of
/// order; between -l and -L the last one counts.
fn raise_mode(options: &mut Options, mode: Mode) {
    let rank = |mode| match mode {
        Mode::Lines => 0,
        Mode::OnlyMatching => 1,
        Mode::Count => 2,
        Mode::FilesWithMatches | Mode::FilesWithoutMatch => 3,
        Mode::Quiet => 4,
    };
    if rank(mode) >= rank(options.mode) {
        options.mode = mode;
    }
}

fn apply_value(options: &mut Options, option: char, value: &str) -> Result<(), String> {
    let number = |what: &str| {
        value
            .parse::<usize>()
            .map_err(|_| format!("invalid {what} '{value}'"))
    };
    match option {
        'e' => add_patterns(options, value),
        'm' => options.max_count = Some(number("max count")? as u64),
        'A' => options.after = Some(number("context length")?),
        'B' => options.before = Some(number("context length")?),
        // -A and -B take precedence over -C wherever they appear.
        'C' => {
            let lines = number("context length")?;
            options.after = options.after.or(Some(lines));
            options.before = options.before.or(Some(lines));
        }
        _ => unreachable!("option table lists -{option} as taking a value"),
    }
    Ok(())
}

/// A newline separates alternatives, so `-e "$(cat words)"` works.
fn add_patterns(options: &mut Options, value: &str) {
    options
        .patterns
        .extend(value.split('\n').map(str::to_string));
}

fn into_text(arg: OsString) -> Result<String, String> {
    arg.into_string()
        .map_err(|raw| format!("argument is not valid UTF-8: {}", raw.to_string_lossy()))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(args: &[&str]) -> Result<Command, String> {
        parse(args.iter().map(OsString::from))
    }

    fn options(args: &[&str]) -> Options {
        match run(args) {
            Ok(Command::Search(options)) => *options,
            other => panic!("{args:?}: {other:?}"),
        }
    }

    #[test]
    fn operands_and_interleaved_options() {
        let o = options(&["foo", "a.txt", "-n", "b.txt"]);
        assert_eq!(o.patterns, ["foo"]);
        assert_eq!(o.paths, [PathBuf::from("a.txt"), PathBuf::from("b.txt")]);
        assert!(o.line_numbers);
    }

    #[test]
    fn explicit_patterns_make_every_operand_a_path() {
        let o = options(&["-e", "a", "--regexp=b", "file"]);
        assert_eq!(o.patterns, ["a", "b"]);
        assert_eq!(o.paths, [PathBuf::from("file")]);
    }

    #[test]
    fn double_dash_ends_options() {
        let o = options(&["--", "-v", "-n"]);
        assert_eq!(o.patterns, ["-v"]);
        assert_eq!(o.paths, [PathBuf::from("-n")]);
        assert!(!o.invert && !o.line_numbers);
    }

    #[test]
    fn values_can_be_attached_or_separate() {
        for args in [
            &["-nA2", "x"][..],
            &["-nA", "2", "x"],
            &["-n", "--after-context=2", "x"],
            &["-n", "--after-context", "2", "x"],
        ] {
            let o = options(args);
            assert_eq!((o.after, o.before), (Some(2), None), "{args:?}");
            assert!(o.line_numbers);
        }
    }

    #[test]
    fn specific_context_beats_general() {
        for args in [["-A1", "-C5", "x"], ["-C5", "-A1", "x"]] {
            let o = options(&args);
            assert_eq!((o.after, o.before), (Some(1), Some(5)));
        }
        assert_eq!(options(&["-3", "x"]).before, Some(3));
    }

    #[test]
    fn terser_mode_wins() {
        assert_eq!(options(&["-cl", "x"]).mode, Mode::FilesWithMatches);
        assert_eq!(options(&["-lc", "x"]).mode, Mode::FilesWithMatches);
        assert_eq!(options(&["-qo", "x"]).mode, Mode::Quiet);
        assert_eq!(options(&["-lL", "x"]).mode, Mode::FilesWithoutMatch);
    }

    #[test]
    fn errors() {
        for (args, expected) in [
            (&[][..], "no pattern"),
            (&["-Z", "x"], "unknown option '-Z'"),
            (&["--wat", "x"], "unknown option '--wat'"),
            (&["-A"], "requires a value"),
            (&["-A", "two", "x"], "invalid context length 'two'"),
            (&["--count=3", "x"], "does not take a value"),
            (&["--color=sometimes", "x"], "invalid argument"),
        ] {
            let error = run(args).expect_err("should fail");
            assert!(error.contains(expected), "{args:?}: {error}");
        }
    }

    #[test]
    fn help_and_version_short_circuit() {
        assert!(matches!(run(&["--help"]), Ok(Command::Help)));
        assert!(matches!(run(&["-V"]), Ok(Command::Version)));
    }
}
