//! The baseline: a sealed snapshot of every monitored file's metadata and
//! content hash.
//!
//! On-disk format (UTF-8 text, one record per line, sorted by path):
//!
//! ```text
//! # fim-baseline v1
//! # root: /etc
//! # created: 1766236800
//! # ignore: *.swp
//! f  644  1532  1766230000  9f86d0...  nginx/nginx.conf
//! l  777  11  1766230001  2c26b4...  localtime
//! # seal: hmac-sha256:7d1a...
//! ```
//!
//! (Columns are TAB-separated in the real file.)
//!
//! Columns: kind (`f` file, `l` symlink), octal permission bits, size,
//! mtime (Unix seconds), SHA-256 (of contents, or of the link target for
//! symlinks), path. The path is last and percent-escapes `%`, TAB, CR and LF
//! so any filename round-trips.
//!
//! The final `seal` line authenticates every byte before it. With a key it
//! is an HMAC (tamper-evident against anyone without the key); without one it
//! is a plain SHA-256 that only detects accidental corruption.

use crate::sha256;
use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::path::PathBuf;

const MAGIC: &str = "# fim-baseline v1";
const SEAL_PREFIX: &str = "# seal: ";

/// What kind of filesystem object an entry describes.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Kind {
    File,
    Symlink,
}

impl Kind {
    fn code(self) -> char {
        match self {
            Kind::File => 'f',
            Kind::Symlink => 'l',
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            Kind::File => "file",
            Kind::Symlink => "symlink",
        }
    }
}

/// One monitored filesystem object.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Entry {
    /// Path relative to the monitored root, always with `/` separators.
    pub path: String,
    pub kind: Kind,
    /// Permission bits (e.g. 0o644). Zero on platforms without Unix modes.
    pub mode: u32,
    pub size: u64,
    /// Modification time in whole seconds since the Unix epoch.
    pub mtime: i64,
    pub hash: [u8; 32],
}

/// A full snapshot, keyed by relative path for ordered, O(log n) lookups.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Baseline {
    pub root: PathBuf,
    pub created: i64,
    pub ignore: Vec<String>,
    pub entries: BTreeMap<String, Entry>,
}

/// Result of verifying a baseline file's seal.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SealStatus {
    /// HMAC verified with the supplied key.
    Authenticated,
    /// Plain checksum verified (no key in use) — integrity, not authenticity.
    ChecksumOnly,
}

#[derive(Debug)]
pub enum BaselineError {
    Format {
        line: usize,
        msg: String,
    },
    MissingSeal,
    /// The seal did not verify: the baseline was edited, corrupted, or the key is wrong.
    BadSeal,
    /// Baseline was sealed with a key but none was supplied (or vice versa).
    KeyMismatch(&'static str),
}

impl std::fmt::Display for BaselineError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            BaselineError::Format { line, msg } => write!(f, "baseline line {line}: {msg}"),
            BaselineError::MissingSeal => write!(f, "baseline has no seal line (truncated?)"),
            BaselineError::BadSeal => {
                write!(
                    f,
                    "baseline seal does not verify: file was modified or the key is wrong"
                )
            }
            BaselineError::KeyMismatch(msg) => write!(f, "{msg}"),
        }
    }
}

impl std::error::Error for BaselineError {}

impl Baseline {
    /// Serialise and seal. `key` selects HMAC (Some) or plain SHA-256 (None).
    pub fn to_text(&self, key: Option<&[u8]>) -> String {
        let mut body = String::new();
        body.push_str(MAGIC);
        body.push('\n');
        let _ = writeln!(body, "# root: {}", escape(&self.root.to_string_lossy()));
        let _ = writeln!(body, "# created: {}", self.created);
        for pat in &self.ignore {
            let _ = writeln!(body, "# ignore: {}", escape(pat));
        }
        for e in self.entries.values() {
            let _ = writeln!(
                body,
                "{}\t{:o}\t{}\t{}\t{}\t{}",
                e.kind.code(),
                e.mode,
                e.size,
                e.mtime,
                sha256::to_hex(&e.hash),
                escape(&e.path)
            );
        }
        let seal = seal(body.as_bytes(), key);
        body.push_str(SEAL_PREFIX);
        body.push_str(&seal);
        body.push('\n');
        body
    }

    /// Parse and verify a baseline. Verification happens *before* any record
    /// is trusted, so a tampered file is rejected as a whole.
    pub fn from_text(text: &str, key: Option<&[u8]>) -> Result<(Self, SealStatus), BaselineError> {
        // Split off the seal line: everything before it is the sealed body.
        let trimmed = text.strip_suffix('\n').unwrap_or(text);
        let seal_pos = trimmed
            .rfind(SEAL_PREFIX)
            .ok_or(BaselineError::MissingSeal)?;
        if seal_pos != 0 && trimmed.as_bytes()[seal_pos - 1] != b'\n' {
            return Err(BaselineError::MissingSeal);
        }
        let body = &trimmed[..seal_pos];
        let stored = &trimmed[seal_pos + SEAL_PREFIX.len()..];

        let status = match (stored.split_once(':'), key) {
            (Some(("hmac-sha256", _)), None) => {
                return Err(BaselineError::KeyMismatch(
                    "baseline is HMAC-sealed; supply the key (FIM_KEY or --key-file)",
                ))
            }
            (Some(("sha256", _)), Some(_)) => {
                return Err(BaselineError::KeyMismatch(
                    "baseline was sealed without a key, but a key was supplied; \
                     re-create it with the key to get tamper evidence",
                ))
            }
            (Some(("hmac-sha256", _)), Some(_)) => SealStatus::Authenticated,
            (Some(("sha256", _)), None) => SealStatus::ChecksumOnly,
            _ => return Err(BaselineError::BadSeal),
        };
        let expected = seal(body.as_bytes(), key);
        if !sha256::constant_time_eq(expected.as_bytes(), stored.as_bytes()) {
            return Err(BaselineError::BadSeal);
        }

        let mut lines = body.lines().enumerate().map(|(i, l)| (i + 1, l));
        match lines.next() {
            Some((_, MAGIC)) => {}
            _ => return Err(fmt_err(1, "not a fim baseline (bad magic line)")),
        }

        let mut b = Baseline::default();
        for (n, line) in lines {
            if let Some(rest) = line.strip_prefix("# root: ") {
                b.root = PathBuf::from(unescape(rest).map_err(|m| fmt_err(n, m))?);
            } else if let Some(rest) = line.strip_prefix("# created: ") {
                b.created = rest
                    .parse()
                    .map_err(|_| fmt_err(n, "bad created timestamp"))?;
            } else if let Some(rest) = line.strip_prefix("# ignore: ") {
                b.ignore.push(unescape(rest).map_err(|m| fmt_err(n, m))?);
            } else if line.starts_with('#') || line.is_empty() {
                continue;
            } else {
                let e = parse_record(line).map_err(|m| fmt_err(n, m))?;
                b.entries.insert(e.path.clone(), e);
            }
        }
        Ok((b, status))
    }
}

fn fmt_err(line: usize, msg: impl Into<String>) -> BaselineError {
    BaselineError::Format {
        line,
        msg: msg.into(),
    }
}

fn seal(body: &[u8], key: Option<&[u8]>) -> String {
    match key {
        Some(k) => format!("hmac-sha256:{}", sha256::to_hex(&sha256::hmac(k, body))),
        None => format!("sha256:{}", sha256::to_hex(&sha256::digest(body))),
    }
}

fn parse_record(line: &str) -> Result<Entry, String> {
    let cols: Vec<&str> = line.splitn(6, '\t').collect();
    if cols.len() != 6 {
        return Err(format!(
            "expected 6 tab-separated columns, got {}",
            cols.len()
        ));
    }
    let kind = match cols[0] {
        "f" => Kind::File,
        "l" => Kind::Symlink,
        other => return Err(format!("unknown kind {other:?}")),
    };
    let mode = u32::from_str_radix(cols[1], 8).map_err(|_| "bad mode")?;
    let size = cols[2].parse().map_err(|_| "bad size")?;
    let mtime = cols[3].parse().map_err(|_| "bad mtime")?;
    let hash = parse_hex32(cols[4]).ok_or("bad sha256")?;
    let path = unescape(cols[5])?;
    Ok(Entry {
        path,
        kind,
        mode,
        size,
        mtime,
        hash,
    })
}

fn parse_hex32(s: &str) -> Option<[u8; 32]> {
    if s.len() != 64 {
        return None;
    }
    let mut out = [0u8; 32];
    for (i, byte) in out.iter_mut().enumerate() {
        *byte = u8::from_str_radix(s.get(i * 2..i * 2 + 2)?, 16).ok()?;
    }
    Some(out)
}

/// Percent-escape the few characters that would break the line format.
pub fn escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '%' => out.push_str("%25"),
            '\t' => out.push_str("%09"),
            '\n' => out.push_str("%0A"),
            '\r' => out.push_str("%0D"),
            c => out.push(c),
        }
    }
    out
}

pub fn unescape(s: &str) -> Result<String, String> {
    let mut out = String::with_capacity(s.len());
    let mut chars = s.chars();
    while let Some(c) = chars.next() {
        if c == '%' {
            let code: String = chars.by_ref().take(2).collect();
            match code.as_str() {
                "25" => out.push('%'),
                "09" => out.push('\t'),
                "0A" => out.push('\n'),
                "0D" => out.push('\r'),
                _ => return Err(format!("bad escape %{code}")),
            }
        } else {
            out.push(c);
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample() -> Baseline {
        let mut b = Baseline {
            root: PathBuf::from("/srv/app"),
            created: 1_766_236_800,
            ignore: vec!["*.log".into()],
            entries: BTreeMap::new(),
        };
        for (path, kind) in [
            ("a.txt", Kind::File),
            ("dir/we\tird%name", Kind::File),
            ("link", Kind::Symlink),
        ] {
            b.entries.insert(
                path.into(),
                Entry {
                    path: path.into(),
                    kind,
                    mode: 0o644,
                    size: 42,
                    mtime: 1_766_000_000,
                    hash: sha256::digest(path.as_bytes()),
                },
            );
        }
        b
    }

    #[test]
    fn roundtrip_without_key() {
        let b = sample();
        let text = b.to_text(None);
        let (parsed, status) = Baseline::from_text(&text, None).unwrap();
        assert_eq!(parsed, b);
        assert_eq!(status, SealStatus::ChecksumOnly);
    }

    #[test]
    fn roundtrip_with_key() {
        let b = sample();
        let text = b.to_text(Some(b"secret"));
        let (parsed, status) = Baseline::from_text(&text, Some(b"secret")).unwrap();
        assert_eq!(parsed, b);
        assert_eq!(status, SealStatus::Authenticated);
    }

    #[test]
    fn wrong_key_rejected() {
        let text = sample().to_text(Some(b"secret"));
        assert!(matches!(
            Baseline::from_text(&text, Some(b"guess")),
            Err(BaselineError::BadSeal)
        ));
        assert!(matches!(
            Baseline::from_text(&text, None),
            Err(BaselineError::KeyMismatch(_))
        ));
    }

    #[test]
    fn tampered_record_rejected() {
        let text = sample().to_text(Some(b"secret"));
        // An attacker swaps in the hash of their trojaned file.
        let forged = text.replacen("\t42\t", "\t43\t", 1);
        assert_ne!(forged, text);
        assert!(matches!(
            Baseline::from_text(&forged, Some(b"secret")),
            Err(BaselineError::BadSeal)
        ));
    }

    #[test]
    fn truncated_file_rejected() {
        let text = sample().to_text(None);
        let cut = &text[..text.len() / 2];
        assert!(matches!(
            Baseline::from_text(cut, None),
            Err(BaselineError::MissingSeal)
        ));
    }

    #[test]
    fn escape_roundtrip() {
        for s in ["plain", "100%", "tab\there", "new\nline", "%09 literal"] {
            assert_eq!(unescape(&escape(s)).unwrap(), s);
        }
    }
}
