//! Walk a directory tree and build a [`Baseline`] snapshot of it.
//!
//! Design choices:
//! * Symlinks are **not** followed (we use `symlink_metadata`). Following them
//!   would let a link escape the monitored root or create cycles; instead the
//!   link itself is recorded and its *target string* is hashed, so retargeting
//!   a link is detected.
//! * Unreadable entries are collected as warnings rather than aborting the scan —
//!   one permission-denied file should not blind the whole monitor.
//! * An optional "quick" mode reuses a previous hash when size and mtime are
//!   unchanged (the rsync heuristic). It is much faster but trusts mtime, which
//!   an attacker can forge with `touch -d`, so full hashing is the default.

use crate::baseline::{Baseline, Entry, Kind};
use crate::glob::IgnoreSet;
use crate::sha256;
use std::collections::BTreeMap;
use std::fs::{self, File, Metadata};
use std::io;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

/// Options controlling a scan.
#[derive(Debug, Default)]
pub struct ScanOptions<'a> {
    pub ignore: IgnoreSet,
    /// Absolute paths to skip regardless of ignore rules (e.g. the baseline file).
    pub exclude: Vec<PathBuf>,
    /// If set, reuse hashes from this snapshot when size+mtime match.
    pub reuse_from: Option<&'a Baseline>,
}

/// A scan result plus non-fatal problems encountered along the way.
#[derive(Debug)]
pub struct ScanResult {
    pub snapshot: Baseline,
    pub warnings: Vec<String>,
    /// How many files were actually read and hashed (vs reused in quick mode).
    pub hashed: usize,
}

/// Scan `root` recursively.
pub fn scan(root: &Path, opts: &ScanOptions) -> io::Result<ScanResult> {
    let root = fs::canonicalize(root)?;
    if !fs::metadata(&root)?.is_dir() {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "root is not a directory",
        ));
    }
    let exclude: Vec<PathBuf> = opts.exclude.iter().map(|p| absolutize(p)).collect();

    let mut result = ScanResult {
        snapshot: Baseline {
            root: root.clone(),
            created: now_secs(),
            ignore: Vec::new(),
            entries: BTreeMap::new(),
        },
        warnings: Vec::new(),
        hashed: 0,
    };

    // Iterative DFS with an explicit stack: no recursion-depth limits on deep trees.
    let mut stack = vec![root.clone()];
    while let Some(dir) = stack.pop() {
        let reader = match fs::read_dir(&dir) {
            Ok(r) => r,
            Err(e) => {
                result.warnings.push(format!("{}: {e}", dir.display()));
                continue;
            }
        };
        for item in reader {
            let item = match item {
                Ok(i) => i,
                Err(e) => {
                    result.warnings.push(format!("{}: {e}", dir.display()));
                    continue;
                }
            };
            let abs = item.path();
            if exclude.iter().any(|x| x == &abs) {
                continue;
            }
            let rel = relative(&root, &abs);
            if opts.ignore.is_ignored(&rel) {
                continue;
            }
            let meta = match fs::symlink_metadata(&abs) {
                Ok(m) => m,
                Err(e) => {
                    result.warnings.push(format!("{rel}: {e}"));
                    continue;
                }
            };
            let ft = meta.file_type();
            if ft.is_dir() {
                stack.push(abs);
            } else if ft.is_file() || ft.is_symlink() {
                match make_entry(&abs, rel.clone(), &meta, opts.reuse_from) {
                    Ok((entry, did_hash)) => {
                        result.hashed += did_hash as usize;
                        result.snapshot.entries.insert(rel, entry);
                    }
                    Err(e) => result.warnings.push(format!("{rel}: {e}")),
                }
            }
            // Sockets, FIFOs and device nodes are skipped: reading a FIFO would block.
        }
    }
    Ok(result)
}

/// Build an [`Entry`]; returns whether the content was actually hashed.
fn make_entry(
    abs: &Path,
    rel: String,
    meta: &Metadata,
    reuse: Option<&Baseline>,
) -> io::Result<(Entry, bool)> {
    let kind = if meta.file_type().is_symlink() {
        Kind::Symlink
    } else {
        Kind::File
    };
    let mut entry = Entry {
        path: rel,
        kind,
        mode: mode_bits(meta),
        size: meta.len(),
        mtime: mtime_secs(meta),
        hash: [0; 32],
    };

    if let Some(prev) = reuse.and_then(|b| b.entries.get(&entry.path)) {
        if prev.kind == entry.kind && prev.size == entry.size && prev.mtime == entry.mtime {
            entry.hash = prev.hash;
            return Ok((entry, false));
        }
    }

    entry.hash = match kind {
        Kind::File => sha256::digest_reader(File::open(abs)?)?,
        Kind::Symlink => sha256::digest(fs::read_link(abs)?.to_string_lossy().as_bytes()),
    };
    Ok((entry, true))
}

/// Canonical absolute form of a path that may not exist yet: canonicalise the
/// parent directory and re-attach the file name.
fn absolutize(p: &Path) -> PathBuf {
    if let Ok(c) = fs::canonicalize(p) {
        return c;
    }
    let parent = match p.parent() {
        Some(d) if !d.as_os_str().is_empty() => d,
        _ => Path::new("."),
    };
    match (fs::canonicalize(parent), p.file_name()) {
        (Ok(d), Some(name)) => d.join(name),
        _ => p.to_path_buf(),
    }
}

/// `root`-relative path with `/` separators on every platform.
fn relative(root: &Path, abs: &Path) -> String {
    let rel = abs.strip_prefix(root).unwrap_or(abs);
    rel.components()
        .map(|c| c.as_os_str().to_string_lossy())
        .collect::<Vec<_>>()
        .join("/")
}

#[cfg(unix)]
fn mode_bits(meta: &Metadata) -> u32 {
    use std::os::unix::fs::PermissionsExt;
    // Keep permission + setuid/setgid/sticky bits; drop the file-type bits.
    meta.permissions().mode() & 0o7777
}

#[cfg(not(unix))]
fn mode_bits(meta: &Metadata) -> u32 {
    if meta.permissions().readonly() {
        0o444
    } else {
        0o644
    }
}

fn mtime_secs(meta: &Metadata) -> i64 {
    match meta.modified() {
        Ok(t) => match t.duration_since(UNIX_EPOCH) {
            Ok(d) => d.as_secs() as i64,
            Err(e) => -(e.duration().as_secs() as i64),
        },
        Err(_) => 0,
    }
}

pub fn now_secs() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0)
}
