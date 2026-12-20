//! Command-line front end: argument parsing and the four commands.
//!
//! Everything writes to caller-supplied `Write` handles and returns an exit
//! code instead of calling `process::exit`, so the whole CLI is unit-testable.
//!
//! Exit codes (stable, script-friendly):
//! * 0 – no violations
//! * 1 – integrity violations detected
//! * 2 – usage or I/O error
//! * 3 – the baseline itself failed verification (possible tampering)

use crate::baseline::{Baseline, BaselineError, SealStatus};
use crate::diff::{self, Change, Severity};
use crate::glob::IgnoreSet;
use crate::scan::{self, ScanOptions};
use crate::sha256;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::thread;
use std::time::Duration;

pub const EXIT_OK: i32 = 0;
pub const EXIT_VIOLATIONS: i32 = 1;
pub const EXIT_ERROR: i32 = 2;
pub const EXIT_TAMPERED: i32 = 3;

pub const DEFAULT_BASELINE: &str = "fim.baseline";
pub const IGNORE_FILE: &str = ".fimignore";

const USAGE: &str = "\
fim — file integrity monitor

USAGE:
    fim init   [ROOT] [-b FILE] [--ignore PATTERN]... [--force]
    fim check  [ROOT] [-b FILE] [--quick] [--json] [--all]
    fim update [ROOT] [-b FILE]
    fim watch  [ROOT] [-b FILE] [--interval SECS] [--count N] [--quick]
    fim hash   FILE...

OPTIONS:
    -b, --baseline FILE   Baseline path (default: fim.baseline)
    -k, --key-file FILE   HMAC key file for sealing the baseline
                          (or set FIM_KEY; without a key the seal is a plain checksum)
        --ignore PATTERN  Glob to exclude (repeatable; also read from ROOT/.fimignore)
        --force           Overwrite an existing baseline on init
        --quick           Skip re-hashing files whose size and mtime are unchanged
        --json            Machine-readable report
        --all             Also show informational (mtime-only) changes
        --interval SECS   Polling interval for watch (default: 5)
        --count N         Stop watch after N polls (default: run forever)

EXIT CODES: 0 clean, 1 violations, 2 error, 3 baseline failed verification
";

/// Parsed command line.
#[derive(Debug, Default, PartialEq)]
pub struct Args {
    pub command: String,
    pub positional: Vec<String>,
    pub baseline: Option<PathBuf>,
    pub key_file: Option<PathBuf>,
    pub ignore: Vec<String>,
    pub force: bool,
    pub quick: bool,
    pub json: bool,
    pub all: bool,
    pub interval: u64,
    pub count: Option<u64>,
}

pub fn parse_args<I: IntoIterator<Item = String>>(argv: I) -> Result<Args, String> {
    let mut it = argv.into_iter();
    let command = it.next().ok_or("missing command")?;
    let mut a = Args {
        command,
        interval: 5,
        ..Default::default()
    };
    while let Some(arg) = it.next() {
        let mut value = |name: &str| it.next().ok_or_else(|| format!("{name} needs a value"));
        match arg.as_str() {
            "-b" | "--baseline" => a.baseline = Some(value(&arg)?.into()),
            "-k" | "--key-file" => a.key_file = Some(value(&arg)?.into()),
            "--ignore" => a.ignore.push(value(&arg)?),
            "--interval" => a.interval = value(&arg)?.parse().map_err(|_| "bad --interval")?,
            "--count" => a.count = Some(value(&arg)?.parse().map_err(|_| "bad --count")?),
            "--force" => a.force = true,
            "--quick" => a.quick = true,
            "--json" => a.json = true,
            "--all" => a.all = true,
            "-h" | "--help" => a.command = "help".into(),
            s if s.starts_with('-') && s.len() > 1 => return Err(format!("unknown option {s}")),
            _ => a.positional.push(arg),
        }
    }
    Ok(a)
}

/// Entry point used by `main`. `env_key` is the value of `FIM_KEY`, if any.
pub fn run(
    argv: Vec<String>,
    env_key: Option<String>,
    out: &mut dyn Write,
    err: &mut dyn Write,
) -> i32 {
    let args = match parse_args(argv) {
        Ok(a) => a,
        Err(e) => {
            let _ = writeln!(err, "error: {e}\n\n{USAGE}");
            return EXIT_ERROR;
        }
    };
    let result = match args.command.as_str() {
        "init" => cmd_init(&args, env_key, out),
        "check" => cmd_check(&args, env_key, out, err),
        "update" => cmd_update(&args, env_key, out),
        "watch" => cmd_watch(&args, env_key, out, err),
        "hash" => cmd_hash(&args, out),
        "help" => {
            let _ = write!(out, "{USAGE}");
            Ok(EXIT_OK)
        }
        other => Err(CliError::Usage(format!("unknown command {other:?}"))),
    };
    match result {
        Ok(code) => code,
        Err(CliError::Usage(m)) => {
            let _ = writeln!(err, "error: {m}\n\n{USAGE}");
            EXIT_ERROR
        }
        Err(CliError::Io(m)) => {
            let _ = writeln!(err, "error: {m}");
            EXIT_ERROR
        }
        Err(CliError::Baseline(e)) => {
            let _ = writeln!(err, "ALERT: {e}");
            EXIT_TAMPERED
        }
    }
}

#[derive(Debug)]
enum CliError {
    Usage(String),
    Io(String),
    Baseline(BaselineError),
}

impl From<io::Error> for CliError {
    fn from(e: io::Error) -> Self {
        CliError::Io(e.to_string())
    }
}

fn io_ctx(path: &Path) -> impl FnOnce(io::Error) -> CliError + '_ {
    move |e| CliError::Io(format!("{}: {e}", path.display()))
}

fn baseline_path(a: &Args) -> PathBuf {
    a.baseline
        .clone()
        .unwrap_or_else(|| PathBuf::from(DEFAULT_BASELINE))
}

/// Resolve the HMAC key: `--key-file` wins over `FIM_KEY`.
fn load_key(a: &Args, env_key: Option<String>) -> Result<Option<Vec<u8>>, CliError> {
    if let Some(p) = &a.key_file {
        let bytes = fs::read(p).map_err(io_ctx(p))?;
        // Trim a trailing newline so `echo secret > key` behaves as expected.
        let trimmed = bytes.strip_suffix(b"\n").unwrap_or(&bytes).to_vec();
        if trimmed.is_empty() {
            return Err(CliError::Io(format!("{}: key file is empty", p.display())));
        }
        return Ok(Some(trimmed));
    }
    Ok(env_key.filter(|k| !k.is_empty()).map(String::into_bytes))
}

fn exclusions(a: &Args) -> Vec<PathBuf> {
    let mut v = vec![baseline_path(a)];
    // Writing a temp file next to the baseline must not show up as a change.
    v.push(tmp_path(&baseline_path(a)));
    if let Some(k) = &a.key_file {
        v.push(k.clone());
    }
    v
}

fn tmp_path(p: &Path) -> PathBuf {
    let mut s = p.as_os_str().to_owned();
    s.push(".tmp");
    PathBuf::from(s)
}

/// Write atomically: temp file + rename, so a crash never leaves a half-written
/// (and therefore unverifiable) baseline.
fn write_baseline(path: &Path, b: &Baseline, key: Option<&[u8]>) -> Result<(), CliError> {
    let tmp = tmp_path(path);
    fs::write(&tmp, b.to_text(key)).map_err(io_ctx(&tmp))?;
    fs::rename(&tmp, path).map_err(io_ctx(path))?;
    Ok(())
}

fn read_baseline(path: &Path, key: Option<&[u8]>) -> Result<(Baseline, SealStatus), CliError> {
    let text = fs::read_to_string(path).map_err(io_ctx(path))?;
    Baseline::from_text(&text, key).map_err(CliError::Baseline)
}

/// Root to scan: explicit argument, else the root recorded in the baseline.
fn resolve_root(a: &Args, recorded: &Path) -> PathBuf {
    a.positional
        .first()
        .map(PathBuf::from)
        .unwrap_or_else(|| recorded.to_path_buf())
}

fn cmd_init(a: &Args, env_key: Option<String>, out: &mut dyn Write) -> Result<i32, CliError> {
    let root = PathBuf::from(a.positional.first().map(String::as_str).unwrap_or("."));
    let bpath = baseline_path(a);
    if bpath.exists() && !a.force {
        return Err(CliError::Usage(format!(
            "{} already exists (use --force to overwrite, or `fim update`)",
            bpath.display()
        )));
    }
    let key = load_key(a, env_key)?;

    let mut patterns = a.ignore.clone();
    let ignore_file = root.join(IGNORE_FILE);
    if let Ok(contents) = fs::read_to_string(&ignore_file) {
        patterns.extend(
            contents
                .lines()
                .map(str::trim)
                .filter(|l| !l.is_empty() && !l.starts_with('#'))
                .map(String::from),
        );
    }

    let opts = ScanOptions {
        ignore: IgnoreSet::new(patterns.clone()),
        exclude: exclusions(a),
        reuse_from: None,
    };
    let res = scan::scan(&root, &opts).map_err(io_ctx(&root))?;
    let mut snapshot = res.snapshot;
    snapshot.ignore = patterns;
    write_baseline(&bpath, &snapshot, key.as_deref())?;

    for w in &res.warnings {
        writeln!(out, "warning: {w}")?;
    }
    writeln!(
        out,
        "baseline written to {}: {} entries under {} ({})",
        bpath.display(),
        snapshot.entries.len(),
        snapshot.root.display(),
        if key.is_some() {
            "HMAC-sealed"
        } else {
            "checksum only — set FIM_KEY for tamper evidence"
        }
    )?;
    Ok(EXIT_OK)
}

/// Load baseline + scan the tree. Shared by check/update/watch.
fn load_and_scan(
    a: &Args,
    key: Option<&[u8]>,
) -> Result<(Baseline, SealStatus, scan::ScanResult), CliError> {
    let bpath = baseline_path(a);
    let (base, status) = read_baseline(&bpath, key)?;
    let root = resolve_root(a, &base.root);
    let opts = ScanOptions {
        ignore: IgnoreSet::new(base.ignore.clone()),
        exclude: exclusions(a),
        reuse_from: if a.quick { Some(&base) } else { None },
    };
    let res = scan::scan(&root, &opts).map_err(io_ctx(&root))?;
    Ok((base, status, res))
}

fn cmd_check(
    a: &Args,
    env_key: Option<String>,
    out: &mut dyn Write,
    err: &mut dyn Write,
) -> Result<i32, CliError> {
    let key = load_key(a, env_key)?;
    let (base, status, res) = load_and_scan(a, key.as_deref())?;
    let changes = diff::compare(&base, &res.snapshot);
    let summary = diff::summarize(&changes);

    if a.json {
        write_json(out, &base, status, &changes, &res.warnings)?;
    } else {
        for w in &res.warnings {
            writeln!(err, "warning: {w}")?;
        }
        if status == SealStatus::ChecksumOnly {
            writeln!(
                err,
                "note: baseline is not HMAC-sealed; an attacker could rewrite it undetected"
            )?;
        }
        for c in changes.iter().filter(|c| a.all || c.is_violation()) {
            writeln!(out, "{c}")?;
        }
        writeln!(
            out,
            "{} files checked ({} hashed): {} added, {} removed, {} modified, {} moved — {}",
            res.snapshot.entries.len(),
            res.hashed,
            summary.added,
            summary.removed,
            summary.modified,
            summary.moved,
            if summary.violations == 0 {
                "OK".to_string()
            } else {
                format!(
                    "{} violation(s), {} critical",
                    summary.violations, summary.critical
                )
            }
        )?;
    }
    Ok(if summary.violations == 0 {
        EXIT_OK
    } else {
        EXIT_VIOLATIONS
    })
}

fn cmd_update(a: &Args, env_key: Option<String>, out: &mut dyn Write) -> Result<i32, CliError> {
    let key = load_key(a, env_key)?;
    // Verifying the old seal first means `update` can't be used to launder a
    // baseline that was already tampered with.
    let (base, _, res) = load_and_scan(a, key.as_deref())?;
    let changes = diff::compare(&base, &res.snapshot);
    let mut snapshot = res.snapshot;
    snapshot.ignore = base.ignore;
    write_baseline(&baseline_path(a), &snapshot, key.as_deref())?;
    writeln!(
        out,
        "baseline updated: {} entries, {} change(s) accepted",
        snapshot.entries.len(),
        changes.len()
    )?;
    Ok(EXIT_OK)
}

fn cmd_watch(
    a: &Args,
    env_key: Option<String>,
    out: &mut dyn Write,
    err: &mut dyn Write,
) -> Result<i32, CliError> {
    let key = load_key(a, env_key)?;
    let bpath = baseline_path(a);
    let (base, _) = read_baseline(&bpath, key.as_deref())?;
    let root = resolve_root(a, &base.root);
    let ignore = IgnoreSet::new(base.ignore.clone());
    writeln!(
        out,
        "{} watching {} every {}s",
        timestamp(scan::now_secs()),
        base.root.display(),
        a.interval
    )?;
    out.flush()?;

    // Each poll is compared against the *previous* poll, so every event is
    // reported exactly once instead of being repeated on every cycle.
    let mut previous = base;
    let mut polls = 0u64;
    let mut any_violation = false;
    loop {
        let opts = ScanOptions {
            ignore: ignore.clone(),
            exclude: exclusions(a),
            reuse_from: if a.quick { Some(&previous) } else { None },
        };
        let res = scan::scan(&root, &opts).map_err(io_ctx(&root))?;
        for w in &res.warnings {
            writeln!(err, "warning: {w}")?;
        }
        let now = timestamp(scan::now_secs());
        for c in diff::compare(&previous, &res.snapshot)
            .iter()
            .filter(|c| c.is_violation())
        {
            any_violation = true;
            writeln!(out, "{now} ALERT {c}")?;
        }
        out.flush()?;
        previous = res.snapshot;

        polls += 1;
        if a.count.is_some_and(|n| polls >= n) {
            break;
        }
        thread::sleep(Duration::from_secs(a.interval));
    }
    Ok(if any_violation {
        EXIT_VIOLATIONS
    } else {
        EXIT_OK
    })
}

/// `sha256sum`-compatible output, handy for spot checks.
fn cmd_hash(a: &Args, out: &mut dyn Write) -> Result<i32, CliError> {
    if a.positional.is_empty() {
        return Err(CliError::Usage("hash needs at least one file".into()));
    }
    for p in &a.positional {
        let path = Path::new(p);
        let digest = sha256::digest_reader(fs::File::open(path).map_err(io_ctx(path))?)
            .map_err(io_ctx(path))?;
        writeln!(out, "{}  {p}", sha256::to_hex(&digest))?;
    }
    Ok(EXIT_OK)
}

// ---------------------------------------------------------------- output ---

fn json_str(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 2);
    o.push('"');
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            '\r' => o.push_str("\\r"),
            '\t' => o.push_str("\\t"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

fn change_json(c: &Change) -> String {
    let sev = match c.severity() {
        Severity::Info => "info",
        Severity::Warning => "warning",
        Severity::Critical => "critical",
    };
    let mut s = format!(
        "{{\"type\":\"{}\",\"severity\":\"{sev}\",\"path\":{}",
        c.tag(),
        json_str(c.path())
    );
    match c {
        Change::Modified { old, new, fields } => {
            let f: Vec<String> = fields.iter().map(|f| json_str(f.name())).collect();
            s.push_str(&format!(
                ",\"fields\":[{}],\"old_sha256\":\"{}\",\"new_sha256\":\"{}\",\"old_mode\":\"{:o}\",\"new_mode\":\"{:o}\"",
                f.join(","),
                sha256::to_hex(&old.hash),
                sha256::to_hex(&new.hash),
                old.mode,
                new.mode
            ));
        }
        Change::Moved { from, .. } => s.push_str(&format!(",\"from\":{}", json_str(&from.path))),
        Change::Added(e) | Change::Removed(e) => {
            s.push_str(&format!(",\"sha256\":\"{}\"", sha256::to_hex(&e.hash)))
        }
    }
    s.push('}');
    s
}

fn write_json(
    out: &mut dyn Write,
    base: &Baseline,
    status: SealStatus,
    changes: &[Change],
    warnings: &[String],
) -> io::Result<()> {
    let s = diff::summarize(changes);
    let seal = match status {
        SealStatus::Authenticated => "hmac",
        SealStatus::ChecksumOnly => "checksum",
    };
    let items: Vec<String> = changes.iter().map(change_json).collect();
    let warns: Vec<String> = warnings.iter().map(|w| json_str(w)).collect();
    writeln!(
        out,
        "{{\"root\":{},\"seal\":\"{seal}\",\"summary\":{{\"added\":{},\"removed\":{},\"modified\":{},\"moved\":{},\"violations\":{},\"critical\":{}}},\"changes\":[{}],\"warnings\":[{}]}}",
        json_str(&base.root.to_string_lossy()),
        s.added, s.removed, s.modified, s.moved, s.violations, s.critical,
        items.join(","),
        warns.join(",")
    )
}

/// Format Unix seconds as an ISO-8601 UTC timestamp without external crates,
/// using Howard Hinnant's days-to-civil algorithm.
pub fn timestamp(secs: i64) -> String {
    let days = secs.div_euclid(86_400);
    let rem = secs.rem_euclid(86_400);
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!(
        "{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z",
        rem / 3600,
        rem % 3600 / 60,
        rem % 60
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn argv(s: &str) -> Vec<String> {
        s.split_whitespace().map(String::from).collect()
    }

    #[test]
    fn parses_flags_and_positionals() {
        let a = parse_args(argv(
            "check /etc -b /var/fim.db --quick --json --ignore *.swp --ignore cache",
        ))
        .unwrap();
        assert_eq!(a.command, "check");
        assert_eq!(a.positional, vec!["/etc"]);
        assert_eq!(a.baseline, Some(PathBuf::from("/var/fim.db")));
        assert!(a.quick && a.json && !a.all);
        assert_eq!(a.ignore, vec!["*.swp", "cache"]);
    }

    #[test]
    fn rejects_unknown_option_and_missing_value() {
        assert!(parse_args(argv("check --nope")).is_err());
        assert!(parse_args(argv("check -b")).is_err());
        assert!(parse_args(argv("watch --interval abc")).is_err());
    }

    #[test]
    fn timestamp_formatting() {
        assert_eq!(timestamp(0), "1970-01-01T00:00:00Z");
        assert_eq!(timestamp(951_782_400), "2000-02-29T00:00:00Z");
        assert_eq!(timestamp(1_766_236_800), "2025-12-20T13:20:00Z");
    }

    #[test]
    fn json_escaping() {
        assert_eq!(json_str("a\"b\\c\n\u{1}"), "\"a\\\"b\\\\c\\n\\u0001\"");
    }

    #[test]
    fn unknown_command_is_usage_error() {
        let (mut o, mut e) = (Vec::new(), Vec::new());
        assert_eq!(run(argv("frobnicate"), None, &mut o, &mut e), EXIT_ERROR);
        assert!(String::from_utf8(e).unwrap().contains("unknown command"));
    }
}
