//! Minimal glob matching for ignore rules.
//!
//! Supported syntax:
//! * `?`  – any single character except `/`
//! * `*`  – any run of characters except `/`
//! * `**` – any run of characters, including `/`
//!
//! Rule semantics (a simplified `.gitignore`):
//! * A pattern **without** `/` is matched against every path component, so
//!   `*.log` ignores log files anywhere and `target` ignores a whole directory.
//! * A pattern **with** `/` is matched against the full relative path
//!   (using `/` separators), e.g. `config/*.bak` or `logs/**`.

/// Returns true if `text` matches the glob `pattern` in full.
pub fn matches(pattern: &str, text: &str) -> bool {
    match_bytes(pattern.as_bytes(), text.as_bytes())
}

/// Recursive matcher with backtracking on `*`/`**`. Patterns are short, so
/// the worst-case exponential behaviour is irrelevant in practice.
fn match_bytes(p: &[u8], t: &[u8]) -> bool {
    match p.first() {
        None => t.is_empty(),
        Some(b'*') => {
            let double = p.get(1) == Some(&b'*');
            let rest = if double { &p[2..] } else { &p[1..] };
            // `**/` may also match zero directories: "a/**/b" matches "a/b".
            if double && rest.first() == Some(&b'/') && match_bytes(&rest[1..], t) {
                return true;
            }
            // Try every possible split point for the star.
            for i in 0..=t.len() {
                if match_bytes(rest, &t[i..]) {
                    return true;
                }
                if i < t.len() && !double && t[i] == b'/' {
                    break; // single star cannot cross a directory boundary
                }
            }
            false
        }
        Some(b'?') => !t.is_empty() && t[0] != b'/' && match_bytes(&p[1..], &t[1..]),
        Some(&c) => t.first() == Some(&c) && match_bytes(&p[1..], &t[1..]),
    }
}

/// A compiled set of ignore patterns.
#[derive(Debug, Clone, Default)]
pub struct IgnoreSet {
    patterns: Vec<String>,
}

impl IgnoreSet {
    pub fn new<I, S>(patterns: I) -> Self
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        IgnoreSet {
            patterns: patterns
                .into_iter()
                .map(Into::into)
                .map(|p: String| p.trim().trim_end_matches('/').to_string())
                .filter(|p| !p.is_empty() && !p.starts_with('#'))
                .collect(),
        }
    }

    /// Parse an ignore file's contents: one pattern per line, `#` comments.
    pub fn parse(contents: &str) -> Self {
        Self::new(contents.lines())
    }

    pub fn is_empty(&self) -> bool {
        self.patterns.is_empty()
    }

    /// Should the relative path `rel` (with `/` separators) be skipped?
    pub fn is_ignored(&self, rel: &str) -> bool {
        self.patterns.iter().any(|pat| {
            if pat.contains('/') {
                matches(pat, rel)
            } else {
                rel.split('/').any(|component| matches(pat, component))
            }
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn literals_and_question_mark() {
        assert!(matches("abc", "abc"));
        assert!(!matches("abc", "abcd"));
        assert!(matches("a?c", "abc"));
        assert!(!matches("a?c", "a/c"));
    }

    #[test]
    fn single_star_stays_in_component() {
        assert!(matches("*.log", "app.log"));
        assert!(matches("*", ""));
        assert!(!matches("*.log", "dir/app.log"));
        assert!(matches("src/*.rs", "src/main.rs"));
        assert!(!matches("src/*.rs", "src/a/main.rs"));
    }

    #[test]
    fn double_star_crosses_directories() {
        assert!(matches("logs/**", "logs/a/b/c.txt"));
        assert!(matches("**/*.tmp", "x/y/z.tmp"));
        assert!(matches("**/*.tmp", "z.tmp"));
        assert!(matches("a/**/b", "a/b"));
        assert!(matches("a/**/b", "a/x/y/b"));
    }

    #[test]
    fn ignore_set_component_vs_path_rules() {
        let set = IgnoreSet::parse("# comment\n*.log\ntarget/\nconfig/*.bak\n\n");
        assert!(set.is_ignored("debug.log"));
        assert!(set.is_ignored("deep/nested/debug.log"));
        assert!(set.is_ignored("target"));
        assert!(set.is_ignored("target/release/app"));
        assert!(set.is_ignored("config/app.bak"));
        assert!(!set.is_ignored("other/app.bak"));
        assert!(!set.is_ignored("src/main.rs"));
    }
}
