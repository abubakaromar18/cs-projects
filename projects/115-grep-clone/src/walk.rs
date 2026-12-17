//! Lazy, depth-first directory traversal in a deterministic (sorted) order.

use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use crate::cli::Options;
use crate::glob::Glob;

/// Name-based filters applied during traversal.
#[derive(Debug, Clone, Copy)]
pub struct Filter<'a> {
    pub include: &'a [Glob],
    pub exclude: &'a [Glob],
    pub exclude_dir: &'a [Glob],
    pub no_hidden: bool,
}

impl<'a> Filter<'a> {
    pub fn from_options(options: &'a Options) -> Filter<'a> {
        Filter {
            include: &options.include,
            exclude: &options.exclude,
            exclude_dir: &options.exclude_dir,
            no_hidden: options.no_hidden,
        }
    }

    /// Whether a file should be searched. Exclusion beats inclusion.
    pub fn allows_file(&self, path: &Path) -> bool {
        let any = |globs: &[Glob]| globs.iter().any(|glob| glob.matches_path(path));
        !any(self.exclude) && (self.include.is_empty() || any(self.include))
    }

    pub fn allows_dir(&self, path: &Path) -> bool {
        !self.exclude_dir.iter().any(|glob| glob.matches_path(path))
    }

    fn allows_name(&self, name: &std::ffi::OsStr) -> bool {
        !(self.no_hidden && name.as_encoded_bytes().starts_with(b"."))
    }
}

/// Iterator over the regular files below a directory. Symbolic links are not
/// followed (so there can be no cycles), and devices, sockets and pipes are
/// skipped because reading them could block forever.
pub struct Walk<'a> {
    filter: Filter<'a>,
    /// Entries still to visit, next one last. An explicit stack keeps memory
    /// proportional to the siblings along one path, not to the whole tree.
    pending: Vec<(PathBuf, bool)>,
}

impl<'a> Walk<'a> {
    /// `root` is always descended into; filters apply to what is inside it.
    /// An empty `root` means the current directory, with paths left bare.
    pub fn new(root: &Path, filter: Filter<'a>) -> Walk<'a> {
        Walk {
            filter,
            pending: vec![(root.to_path_buf(), true)],
        }
    }

    fn expand(&mut self, dir: &Path) -> io::Result<()> {
        let readable = if dir.as_os_str().is_empty() {
            Path::new(".")
        } else {
            dir
        };
        let mut entries = Vec::new();
        for entry in fs::read_dir(readable)? {
            let entry = entry?;
            let name = entry.file_name();
            let kind = entry.file_type()?;
            let path = dir.join(&name);
            let wanted = self.filter.allows_name(&name)
                && if kind.is_dir() {
                    self.filter.allows_dir(&path)
                } else {
                    kind.is_file() && self.filter.allows_file(&path)
                };
            if wanted {
                entries.push((path, kind.is_dir()));
            }
        }
        entries.sort_unstable_by(|a, b| b.cmp(a)); // reversed: popped from the end
        self.pending.append(&mut entries);
        Ok(())
    }
}

impl Iterator for Walk<'_> {
    type Item = Result<PathBuf, (PathBuf, io::Error)>;

    fn next(&mut self) -> Option<Self::Item> {
        while let Some((path, is_dir)) = self.pending.pop() {
            if !is_dir {
                return Some(Ok(path));
            }
            if let Err(error) = self.expand(&path) {
                return Some(Err((path, error)));
            }
        }
        None
    }
}
