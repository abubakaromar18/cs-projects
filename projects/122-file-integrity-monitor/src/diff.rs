//! Compare two snapshots and classify every difference.
//!
//! Both snapshots are `BTreeMap`s sorted by path, so the comparison is a single
//! linear merge-join — O(n + m) instead of a lookup per entry. A second pass
//! pairs up "removed" and "added" entries with identical content hashes and
//! reports them as moves/renames instead of two unrelated events.

use crate::baseline::{Baseline, Entry, Kind};
use std::collections::HashMap;
use std::fmt;

/// Which attributes of a file changed.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Field {
    /// The object changed type (e.g. a file was replaced by a symlink).
    Kind,
    Content,
    Permissions,
    /// Only the timestamp moved — usually benign (e.g. `touch`), so it is not
    /// treated as a violation on its own.
    Mtime,
}

impl Field {
    pub fn name(self) -> &'static str {
        match self {
            Field::Kind => "type",
            Field::Content => "content",
            Field::Permissions => "permissions",
            Field::Mtime => "mtime",
        }
    }
}

/// A single detected difference.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Change {
    Added(Entry),
    Removed(Entry),
    Modified {
        old: Entry,
        new: Entry,
        fields: Vec<Field>,
    },
    Moved {
        from: Entry,
        to: Entry,
    },
}

/// How alarming a change is; drives exit codes and output ordering.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Severity {
    Info,
    Warning,
    Critical,
}

impl Severity {
    pub fn label(self) -> &'static str {
        match self {
            Severity::Info => "INFO",
            Severity::Warning => "WARN",
            Severity::Critical => "CRIT",
        }
    }
}

impl Change {
    /// The path the change is reported under (the new path for moves).
    pub fn path(&self) -> &str {
        match self {
            Change::Added(e) | Change::Removed(e) => &e.path,
            Change::Modified { new, .. } => &new.path,
            Change::Moved { to, .. } => &to.path,
        }
    }

    pub fn tag(&self) -> &'static str {
        match self {
            Change::Added(_) => "added",
            Change::Removed(_) => "removed",
            Change::Modified { .. } => "modified",
            Change::Moved { .. } => "moved",
        }
    }

    /// Severity heuristic. Content/type changes and deletions are critical;
    /// a permission change that *adds* setuid/setgid or world-write is also
    /// critical, since that is a classic privilege-escalation foothold.
    pub fn severity(&self) -> Severity {
        match self {
            Change::Removed(_) => Severity::Critical,
            Change::Added(e) if is_dangerous_mode(0, e.mode) => Severity::Critical,
            Change::Added(_) | Change::Moved { .. } => Severity::Warning,
            Change::Modified { old, new, fields } => {
                if fields.contains(&Field::Content) || fields.contains(&Field::Kind) {
                    Severity::Critical
                } else if fields.contains(&Field::Permissions) {
                    if is_dangerous_mode(old.mode, new.mode) {
                        Severity::Critical
                    } else {
                        Severity::Warning
                    }
                } else {
                    Severity::Info
                }
            }
        }
    }

    /// Is this change something the operator must look at?
    pub fn is_violation(&self) -> bool {
        self.severity() >= Severity::Warning
    }
}

/// True if `new` gains setuid (0o4000), setgid (0o2000) or world-write (0o002)
/// compared with `old`.
pub fn is_dangerous_mode(old: u32, new: u32) -> bool {
    let gained = new & !old;
    gained & (0o4000 | 0o2000 | 0o002) != 0
}

impl fmt::Display for Change {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let sev = self.severity().label();
        match self {
            Change::Added(e) => write!(
                f,
                "[{sev}] added     {} ({}, {} bytes)",
                e.path,
                e.kind.name(),
                e.size
            ),
            Change::Removed(e) => write!(f, "[{sev}] removed   {}", e.path),
            Change::Moved { from, to } => {
                write!(f, "[{sev}] moved     {} -> {}", from.path, to.path)
            }
            Change::Modified { old, new, fields } => {
                write!(f, "[{sev}] modified  {} [", new.path)?;
                for (i, fld) in fields.iter().enumerate() {
                    if i > 0 {
                        write!(f, ", ")?;
                    }
                    match fld {
                        Field::Permissions => {
                            write!(f, "permissions {:o} -> {:o}", old.mode, new.mode)?
                        }
                        Field::Content => write!(f, "content {} -> {} bytes", old.size, new.size)?,
                        Field::Kind => {
                            write!(f, "type {} -> {}", old.kind.name(), new.kind.name())?
                        }
                        Field::Mtime => write!(f, "mtime")?,
                    }
                }
                write!(f, "]")
            }
        }
    }
}

/// Fields that differ between two entries at the same path.
fn changed_fields(old: &Entry, new: &Entry) -> Vec<Field> {
    let mut fields = Vec::new();
    if old.kind != new.kind {
        fields.push(Field::Kind);
    }
    if old.hash != new.hash || old.size != new.size {
        fields.push(Field::Content);
    }
    // Symlink permission bits are meaningless on Linux; don't report them.
    if old.mode != new.mode && !(old.kind == Kind::Symlink && new.kind == Kind::Symlink) {
        fields.push(Field::Permissions);
    }
    if old.mtime != new.mtime {
        fields.push(Field::Mtime);
    }
    fields
}

/// Compute all changes from `old` to `new`, sorted by path.
pub fn compare(old: &Baseline, new: &Baseline) -> Vec<Change> {
    let mut added = Vec::new();
    let mut removed = Vec::new();
    let mut changes = Vec::new();

    // Merge-join two sorted iterators.
    let mut a = old.entries.values().peekable();
    let mut b = new.entries.values().peekable();
    loop {
        match (a.peek(), b.peek()) {
            (None, None) => break,
            (Some(_), None) => removed.push(a.next().unwrap().clone()),
            (None, Some(_)) => added.push(b.next().unwrap().clone()),
            (Some(x), Some(y)) => match x.path.cmp(&y.path) {
                std::cmp::Ordering::Less => removed.push(a.next().unwrap().clone()),
                std::cmp::Ordering::Greater => added.push(b.next().unwrap().clone()),
                std::cmp::Ordering::Equal => {
                    let (x, y) = (a.next().unwrap(), b.next().unwrap());
                    let fields = changed_fields(x, y);
                    if !fields.is_empty() {
                        changes.push(Change::Modified {
                            old: x.clone(),
                            new: y.clone(),
                            fields,
                        });
                    }
                }
            },
        }
    }

    // Rename detection: match removed/added pairs by (kind, hash). Each
    // removed entry is used at most once; ties are resolved in path order.
    let mut by_hash: HashMap<(Kind, [u8; 32]), Vec<Entry>> = HashMap::new();
    for r in removed {
        by_hash.entry((r.kind, r.hash)).or_default().push(r);
    }
    for v in by_hash.values_mut() {
        v.reverse(); // so pop() yields the lowest path first
    }
    for add in added {
        match by_hash.get_mut(&(add.kind, add.hash)).and_then(Vec::pop) {
            Some(from) => changes.push(Change::Moved { from, to: add }),
            None => changes.push(Change::Added(add)),
        }
    }
    for leftovers in by_hash.into_values() {
        changes.extend(leftovers.into_iter().map(Change::Removed));
    }

    changes.sort_by(|x, y| x.path().cmp(y.path()));
    changes
}

/// Aggregate counts for a summary line.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct Summary {
    pub added: usize,
    pub removed: usize,
    pub modified: usize,
    pub moved: usize,
    pub violations: usize,
    pub critical: usize,
}

pub fn summarize(changes: &[Change]) -> Summary {
    let mut s = Summary::default();
    for c in changes {
        match c {
            Change::Added(_) => s.added += 1,
            Change::Removed(_) => s.removed += 1,
            Change::Modified { .. } => s.modified += 1,
            Change::Moved { .. } => s.moved += 1,
        }
        if c.is_violation() {
            s.violations += 1;
        }
        if c.severity() == Severity::Critical {
            s.critical += 1;
        }
    }
    s
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sha256::digest;

    fn entry(path: &str, content: &str, mode: u32, mtime: i64) -> Entry {
        Entry {
            path: path.into(),
            kind: Kind::File,
            mode,
            size: content.len() as u64,
            mtime,
            hash: digest(content.as_bytes()),
        }
    }

    fn snap(entries: Vec<Entry>) -> Baseline {
        let mut b = Baseline::default();
        for e in entries {
            b.entries.insert(e.path.clone(), e);
        }
        b
    }

    #[test]
    fn identical_snapshots_have_no_changes() {
        let a = snap(vec![entry("a", "1", 0o644, 1), entry("b", "2", 0o644, 1)]);
        assert!(compare(&a, &a.clone()).is_empty());
    }

    #[test]
    fn detects_add_remove_modify() {
        let old = snap(vec![
            entry("keep", "k", 0o644, 1),
            entry("gone", "g", 0o644, 1),
            entry("edit", "v1", 0o644, 1),
        ]);
        let new = snap(vec![
            entry("keep", "k", 0o644, 1),
            entry("edit", "v2", 0o644, 2),
            entry("new", "n", 0o644, 1),
        ]);
        let changes = compare(&old, &new);
        let tags: Vec<_> = changes.iter().map(|c| (c.tag(), c.path())).collect();
        assert_eq!(
            tags,
            vec![("modified", "edit"), ("removed", "gone"), ("added", "new")]
        );
        match &changes[0] {
            Change::Modified { fields, .. } => {
                assert_eq!(fields, &vec![Field::Content, Field::Mtime])
            }
            other => panic!("unexpected {other:?}"),
        }
        assert_eq!(changes[0].severity(), Severity::Critical);
    }

    #[test]
    fn detects_rename() {
        let old = snap(vec![entry("old/name.txt", "payload", 0o644, 1)]);
        let new = snap(vec![entry("new/name.txt", "payload", 0o644, 1)]);
        let changes = compare(&old, &new);
        assert_eq!(changes.len(), 1);
        assert!(
            matches!(&changes[0], Change::Moved { from, to } if from.path == "old/name.txt" && to.path == "new/name.txt")
        );
    }

    #[test]
    fn duplicate_content_renames_pair_one_to_one() {
        let old = snap(vec![
            entry("a", "same", 0o644, 1),
            entry("b", "same", 0o644, 1),
        ]);
        let new = snap(vec![entry("c", "same", 0o644, 1)]);
        let s = summarize(&compare(&old, &new));
        assert_eq!((s.moved, s.removed, s.added), (1, 1, 0));
    }

    #[test]
    fn mtime_only_is_info() {
        let old = snap(vec![entry("a", "x", 0o644, 1)]);
        let new = snap(vec![entry("a", "x", 0o644, 99)]);
        let changes = compare(&old, &new);
        assert_eq!(changes[0].severity(), Severity::Info);
        assert!(!changes[0].is_violation());
        assert_eq!(summarize(&changes).violations, 0);
    }

    #[test]
    fn setuid_escalation_is_critical() {
        let old = snap(vec![entry("bin/tool", "elf", 0o755, 1)]);
        let new = snap(vec![entry("bin/tool", "elf", 0o4755, 1)]);
        assert_eq!(compare(&old, &new)[0].severity(), Severity::Critical);

        let tightened = snap(vec![entry("bin/tool", "elf", 0o700, 1)]);
        assert_eq!(compare(&old, &tightened)[0].severity(), Severity::Warning);
    }

    #[test]
    fn dangerous_mode_rules() {
        assert!(is_dangerous_mode(0o644, 0o646)); // world-writable
        assert!(is_dangerous_mode(0o755, 0o2755)); // setgid
        assert!(!is_dangerous_mode(0o4755, 0o4755)); // unchanged
        assert!(!is_dangerous_mode(0o4755, 0o755)); // removed setuid is fine
    }
}
