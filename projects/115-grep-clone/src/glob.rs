//! Shell-style globs: `*`, `?`, `[a-z]`, `[!a-z]` and backslash escapes.

use std::path::Path;

#[derive(Debug, Clone, PartialEq)]
enum Token {
    Char(char),
    AnyChar,
    Star,
    Class {
        ranges: Vec<(char, char)>,
        negated: bool,
    },
}

#[derive(Debug, Clone, PartialEq)]
pub struct Glob {
    tokens: Vec<Token>,
    /// A glob containing '/' is compared with the whole path, otherwise with
    /// the file name only.
    whole_path: bool,
}

impl Glob {
    pub fn new(pattern: &str) -> Glob {
        let chars: Vec<char> = pattern.chars().collect();
        let mut tokens = Vec::new();
        let mut i = 0;
        while i < chars.len() {
            let token = match chars[i] {
                '*' => Token::Star,
                '?' => Token::AnyChar,
                '\\' if i + 1 < chars.len() => {
                    i += 1;
                    Token::Char(chars[i])
                }
                '[' => match parse_class(&chars, i) {
                    Some((class, last)) => {
                        i = last;
                        class
                    }
                    None => Token::Char('['), // unclosed: an ordinary bracket
                },
                c => Token::Char(c),
            };
            tokens.push(token);
            i += 1;
        }
        Glob {
            tokens,
            whole_path: pattern.contains('/'),
        }
    }

    pub fn matches_path(&self, path: &Path) -> bool {
        if self.whole_path {
            return self.matches(&path.to_string_lossy());
        }
        path.file_name()
            .is_some_and(|name| self.matches(&name.to_string_lossy()))
    }

    /// Greedy matching that remembers only the latest `*`. Retrying an earlier
    /// star could never help, so this takes O(pattern * text) at worst.
    pub fn matches(&self, text: &str) -> bool {
        let text: Vec<char> = text.chars().collect();
        let (mut t, mut p) = (0, 0);
        let mut retry: Option<(usize, usize)> = None; // (token after star, text)
        while t < text.len() {
            match self.tokens.get(p) {
                Some(Token::Star) => {
                    p += 1;
                    retry = Some((p, t));
                }
                Some(token) if token.accepts(text[t]) => {
                    p += 1;
                    t += 1;
                }
                _ => match &mut retry {
                    // Let the star swallow one more character and try again.
                    Some((after_star, resume)) => {
                        *resume += 1;
                        (p, t) = (*after_star, *resume);
                    }
                    None => return false,
                },
            }
        }
        self.tokens[p..].iter().all(|token| *token == Token::Star)
    }
}

impl Token {
    fn accepts(&self, c: char) -> bool {
        match self {
            Token::Char(expected) => *expected == c,
            Token::AnyChar => true,
            Token::Star => false,
            Token::Class { ranges, negated } => {
                ranges.iter().any(|&(lo, hi)| (lo..=hi).contains(&c)) != *negated
            }
        }
    }
}

/// Parse the class opening at `open`; returns it with the index of its `]`.
fn parse_class(chars: &[char], open: usize) -> Option<(Token, usize)> {
    let mut i = open + 1;
    let negated = matches!(chars.get(i), Some('!' | '^'));
    if negated {
        i += 1;
    }
    let first = i;
    let mut ranges = Vec::new();
    loop {
        let low = *chars.get(i)?;
        if low == ']' && i > first {
            return Some((Token::Class { ranges, negated }, i));
        }
        match (chars.get(i + 1), chars.get(i + 2)) {
            (Some('-'), Some(&high)) if high != ']' => {
                ranges.push((low, high));
                i += 3;
            }
            _ => {
                ranges.push((low, low));
                i += 1;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matching() {
        for (glob, text, expected) in [
            ("*.rs", "main.rs", true),
            ("*.rs", "main.rs.bak", false),
            ("*.rs", ".rs", true),
            ("a*b*c", "a-b-b-c", true),
            ("a*b*c", "a-c-b", false),
            ("?at", "cat", true),
            ("?at", "at", false),
            ("[a-c]x", "bx", true),
            ("[!a-c]x", "bx", false),
            ("[]x]", "]", true),
            ("[a-]", "-", true),
            ("[oops", "[oops", true),
            (r"\*", "*", true),
            (r"\*", "x", false),
            ("", "", true),
            ("**", "", true),
        ] {
            assert_eq!(Glob::new(glob).matches(text), expected, "{glob} vs {text}");
        }
    }

    #[test]
    fn slash_selects_whole_path_matching() {
        let path = Path::new("src/regex/vm.rs");
        assert!(Glob::new("vm.*").matches_path(path));
        assert!(!Glob::new("regex*").matches_path(path));
        assert!(Glob::new("src/*.rs").matches_path(path));
        assert!(!Glob::new("lib/*.rs").matches_path(path));
    }

    #[test]
    fn many_stars_stay_fast() {
        let glob = Glob::new(&format!("{}b", "a*".repeat(50)));
        assert!(!glob.matches(&"a".repeat(5000)));
    }
}
