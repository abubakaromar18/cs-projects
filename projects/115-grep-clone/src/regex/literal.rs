//! Literal prefilter: find a string every match must contain, and look for it
//! with Boyer-Moore-Horspool before running the much slower NFA.

use super::ast::Ast;

/// The longest literal string that must occur in any match of `ast`.
pub fn required(ast: &Ast) -> Option<String> {
    let mut best = String::new();
    collect(ast, &mut best);
    (!best.is_empty()).then_some(best)
}

fn collect(ast: &Ast, best: &mut String) {
    let mut consider = |candidate: &str| {
        if candidate.len() > best.len() {
            *best = candidate.to_string();
        }
    };
    match ast {
        Ast::Literal(c) => consider(c.encode_utf8(&mut [0; 4])),
        Ast::Concat(parts) => {
            let mut run = String::new();
            for part in parts {
                match part {
                    Ast::Literal(c) => run.push(*c),
                    // Zero-width, so the neighbouring literals stay adjacent.
                    Ast::Assert(_) | Ast::Empty => {}
                    other => {
                        consider(&std::mem::take(&mut run));
                        let mut inner = String::new();
                        collect(other, &mut inner);
                        consider(&inner);
                    }
                }
            }
            consider(&run);
        }
        Ast::Repeat { node, min, .. } if *min > 0 => collect(node, best),
        // An alternation has no single required literal.
        _ => {}
    }
}

/// Boyer-Moore-Horspool substring search.
#[derive(Debug, Clone)]
pub struct Finder {
    needle: Vec<u8>,
    /// How far the window may move when its last byte is `b`.
    shift: Box<[usize; 256]>,
}

impl Finder {
    /// `needle` must not be empty.
    pub fn new(needle: &[u8]) -> Finder {
        assert!(!needle.is_empty());
        let mut shift = Box::new([needle.len(); 256]);
        for (i, &b) in needle[..needle.len() - 1].iter().enumerate() {
            shift[b as usize] = needle.len() - 1 - i;
        }
        Finder {
            needle: needle.to_vec(),
            shift,
        }
    }

    pub fn find(&self, haystack: &[u8]) -> Option<usize> {
        let len = self.needle.len();
        let mut at = 0;
        while let Some(window) = haystack.get(at..at + len) {
            if window == self.needle {
                return Some(at);
            }
            at += self.shift[window[len - 1] as usize];
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::super::parser::parse;
    use super::*;

    #[test]
    fn required_literals() {
        for (pattern, expected) in [
            ("hello", Some("hello")),
            ("fn [a-z]+_test", Some("_test")),
            (r"\bmain\b", Some("main")),
            ("x(inner)+y", Some("inner")),
            ("x(inner)*y", Some("x")),
            ("ab?c", Some("a")),
            ("foo|bar", None),
            ("pre(foo|bar)", Some("pre")),
            (".*", None),
        ] {
            let found = required(&parse(pattern).unwrap());
            assert_eq!(found.as_deref(), expected, "{pattern}");
        }
    }

    #[test]
    fn horspool_agrees_with_std() {
        let haystack = "abracadabra abacus banana";
        for len in 1..6 {
            for start in 0..haystack.len() - len {
                let needle = &haystack[start..start + len];
                let found = Finder::new(needle.as_bytes()).find(haystack.as_bytes());
                assert_eq!(found, haystack.find(needle), "{needle}");
            }
        }
        assert_eq!(Finder::new(b"xyz").find(b"ab"), None);
        assert_eq!(Finder::new(b"aab").find(b"aaaab"), Some(2));
    }
}
