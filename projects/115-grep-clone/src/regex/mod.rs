//! A small regular expression engine with guaranteed linear-time matching.
//!
//! pattern -> [`parser`] -> [`ast`] -> [`program`] (Thompson NFA) -> [`vm`]

pub mod ast;
pub mod literal;
pub mod parser;
pub mod program;
pub mod vm;

pub use parser::Error;

use ast::{Assertion, Ast};
use literal::Finder;
use program::Program;

/// How patterns are interpreted and where they may match.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct Flags {
    pub ignore_case: bool,
    /// Treat patterns as plain strings.
    pub fixed: bool,
    /// Matches must not touch other word characters.
    pub word: bool,
    /// Matches must span the whole line.
    pub line: bool,
}

/// A compiled set of patterns. Searching takes `&mut self` because the scratch
/// memory lives inside; clone it to search from several threads.
#[derive(Debug, Clone)]
pub struct Regex {
    program: Program,
    cache: vm::Cache,
    prefilter: Option<Finder>,
}

impl Regex {
    /// Compile with default flags.
    pub fn new(pattern: &str) -> Result<Regex, Error> {
        Regex::with_flags(&[pattern], Flags::default())
    }

    /// Compile patterns into one automaton that matches where any of them does.
    pub fn with_flags<S: AsRef<str>>(patterns: &[S], flags: Flags) -> Result<Regex, Error> {
        let mut branches = Vec::with_capacity(patterns.len());
        for pattern in patterns {
            let pattern = pattern.as_ref();
            branches.push(if flags.fixed {
                Ast::literal(pattern)
            } else {
                parser::parse(pattern)?
            });
        }
        let mut ast = match branches.len() {
            1 => branches.remove(0),
            _ => Ast::Alternate(branches),
        };

        // The literal scan is case-sensitive, so -i has to go without it.
        let prefilter = match flags.ignore_case {
            true => None,
            false => literal::required(&ast).map(|s| Finder::new(s.as_bytes())),
        };

        if flags.line {
            ast = surround(ast, Assertion::LineStart, Assertion::LineEnd);
        } else if flags.word {
            ast = surround(ast, Assertion::NoWordBefore, Assertion::NoWordAfter);
        }

        let program = Program::compile(&ast, flags.ignore_case).map_err(|_| Error {
            message: "pattern expands to too many states".to_string(),
            pattern: patterns
                .iter()
                .map(|p| p.as_ref())
                .collect::<Vec<_>>()
                .join("|"),
            position: 0,
        })?;
        Ok(Regex {
            cache: vm::Cache::new(&program),
            program,
            prefilter,
        })
    }

    /// Whether `line` (without its terminator) contains a match.
    pub fn is_match(&mut self, line: &[u8]) -> bool {
        self.passes_prefilter(line)
            && vm::find(&self.program, &mut self.cache, line, 0, true).is_some()
    }

    /// The leftmost-longest match starting at or after byte offset `from`.
    /// Anchors and word boundaries still see the text before `from`.
    pub fn find_at(&mut self, line: &[u8], from: usize) -> Option<(usize, usize)> {
        if !self.passes_prefilter(&line[from..]) {
            return None;
        }
        vm::find(&self.program, &mut self.cache, line, from, false)
    }

    /// All non-overlapping, non-empty matches, left to right.
    pub fn find_all(&mut self, line: &[u8]) -> Vec<(usize, usize)> {
        let mut spans = Vec::new();
        let mut from = 0;
        while from <= line.len() {
            match self.find_at(line, from) {
                None => break,
                Some((start, end)) if start == end => {
                    // Step over one character so that the scan makes progress.
                    from = end + vm::decode(line, end).1.max(1);
                }
                Some((start, end)) => {
                    spans.push((start, end));
                    from = end;
                }
            }
        }
        spans
    }

    fn passes_prefilter(&self, text: &[u8]) -> bool {
        self.prefilter
            .as_ref()
            .is_none_or(|finder| finder.find(text).is_some())
    }
}

fn surround(ast: Ast, before: Assertion, after: Assertion) -> Ast {
    Ast::Concat(vec![Ast::Assert(before), ast, Ast::Assert(after)])
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;

    fn find(pattern: &str, text: &str) -> Option<String> {
        let mut regex = Regex::new(pattern).unwrap();
        let (start, end) = regex.find_at(text.as_bytes(), 0)?;
        Some(text[start..end].to_string())
    }

    #[test]
    fn matching_is_leftmost_longest() {
        assert_eq!(find("a|ab|abc", "xabcd").as_deref(), Some("abc"));
        assert_eq!(find("(a|ab)(c|bcd)", "abcd").as_deref(), Some("abcd"));
        // A shorter match that ends first must lose to one further left.
        assert_eq!(find("abcde|cd", "abcde").as_deref(), Some("abcde"));
        assert_eq!(find("abcdX|cd", "abcde").as_deref(), Some("cd"));
        assert_eq!(find("b*", "abb").as_deref(), Some(""));
    }

    #[test]
    fn syntax_in_action() {
        for (pattern, text, expected) in [
            ("a.c", "xabcx", Some("abc")),
            ("a{2,3}", "caaaat", Some("aaa")),
            ("^ab$", "ab", Some("ab")),
            ("^b", "ab", None),
            (r"\bcat\b", "concat cat", Some("cat")),
            (r"\Bcat", "cat concat", Some("cat")),
            (r"\<in\>", "inner in", Some("in")),
            (r"\d+\.\d+", "v12.50!", Some("12.50")),
            ("[^,]+", ",,ab,c", Some("ab")),
            ("[[:upper:]][[:lower:]]+", "my Name", Some("Name")),
            (r"a\.b", "axb a.b", Some("a.b")),
            ("(foo|bar)+", "xfoobarfoo", Some("foobarfoo")),
            ("naïve.", "naïveté", Some("naïvet")),
            ("()", "x", Some("")),
            ("(a*)*b", "aab", Some("aab")),
            ("(a*)+$", "baa", Some("aa")),
            // Regression: skipping ahead must not remember the failed `\<`.
            (r"b?\<ab", "b-ab", Some("ab")),
            (r"[ab]?\<ab", "ba-ab", Some("ab")),
        ] {
            assert_eq!(find(pattern, text).as_deref(), expected, "{pattern}");
        }
    }

    #[test]
    fn find_all_skips_empty_matches_and_keeps_context() {
        let mut regex = Regex::new("b*").unwrap();
        assert_eq!(regex.find_all(b"abbcb"), [(1, 3), (4, 5)]);
        let mut anchored = Regex::new("^a").unwrap();
        assert_eq!(anchored.find_all(b"aaa"), [(0, 1)]);
        let mut unicode = Regex::new("x*").unwrap();
        assert_eq!(unicode.find_all("é€x".as_bytes()), [(5, 6)]);
    }

    #[test]
    fn flags() {
        let build = |p: &str, flags| Regex::with_flags(&[p], flags).unwrap();
        let ignore_case = Flags {
            ignore_case: true,
            ..Flags::default()
        };
        assert!(build("straSSe", ignore_case).is_match(b"STRASSE"));
        assert!(build("é[a-c]", ignore_case).is_match("ÉB".as_bytes()));
        assert!(!build("[^a]", ignore_case).is_match(b"aA"));

        let word = Flags {
            word: true,
            ..Flags::default()
        };
        assert!(!build("cat", word).is_match(b"concat cats"));
        assert!(build("cat", word).is_match(b"concat cat."));
        // Must fall back to the shorter alternative at the same start.
        assert_eq!(build("a|a-b", word).find_at(b"a-bc", 0), Some((0, 1)));

        let line = Flags {
            line: true,
            ..Flags::default()
        };
        assert!(build("a|ab", line).is_match(b"ab"));
        assert!(!build("a|ab", line).is_match(b"abc"));

        let fixed = Flags {
            fixed: true,
            ..Flags::default()
        };
        assert!(build("a.*(", fixed).is_match(b"xa.*(x"));
        assert!(!build("a.b", fixed).is_match(b"axb"));
    }

    #[test]
    fn invalid_utf8_is_skipped_but_does_not_stop_the_search() {
        let mut regex = Regex::new("a.c").unwrap();
        assert!(!regex.is_match(b"a\xffc"));
        assert!(regex.is_match(b"\xff\xfeabc"));
    }

    #[test]
    fn pathological_pattern_is_linear() {
        // Exponential for a backtracking engine: (a?){n}a{n} against a^n.
        let mut regex = Regex::new("(a?){100}a{100}").unwrap();
        assert!(regex.is_match(&[b'a'; 100]));
        let mut nested = Regex::new("(a*)*(a|aa)+$").unwrap();
        let mut text = vec![b'a'; 5000];
        text.push(b'!');
        assert!(!nested.is_match(&text));
    }

    #[test]
    fn oversized_programs_are_rejected() {
        let error = Regex::new("((a{1000}){1000}){1000}").unwrap_err();
        assert!(error.message.contains("too many states"));
    }

    // --- Randomised comparison with an obviously correct reference ---------

    /// Every position at which a match of `ast` starting at `at` can end,
    /// computed directly from the definition of each operator.
    fn ends(ast: &Ast, text: &[u8], at: usize) -> BTreeSet<usize> {
        let from_all = |node: &Ast, starts: &BTreeSet<usize>| -> BTreeSet<usize> {
            starts.iter().flat_map(|&s| ends(node, text, s)).collect()
        };
        match ast {
            Ast::Empty => BTreeSet::from([at]),
            Ast::Literal(_) | Ast::Any | Ast::Class(_) => {
                let accepted = text.get(at).is_some_and(|&b| match ast {
                    Ast::Literal(c) => *c == b as char,
                    Ast::Class(class) => class.contains(b as char),
                    _ => true,
                });
                accepted.then_some(at + 1).into_iter().collect()
            }
            Ast::Assert(assertion) => {
                let word = |i: Option<usize>| {
                    i.and_then(|i| text.get(i))
                        .is_some_and(|&b| ast::is_word_char(b as char))
                };
                let (before, after) = (word(at.checked_sub(1)), word(Some(at)));
                let ok = assertion.holds(at == 0, at == text.len(), before, after);
                ok.then_some(at).into_iter().collect()
            }
            Ast::Concat(parts) => parts
                .iter()
                .fold(BTreeSet::from([at]), |starts, p| from_all(p, &starts)),
            Ast::Alternate(branches) => branches.iter().flat_map(|b| ends(b, text, at)).collect(),
            Ast::Repeat { node, min, max } => {
                let mut frontier = BTreeSet::from([at]);
                for _ in 0..*min {
                    frontier = from_all(node, &frontier);
                }
                // Past `text.len()` extra rounds nothing new can be reached.
                let extra = max.map_or(text.len() + 1, |m| (m - min) as usize);
                let mut all = frontier.clone();
                for _ in 0..extra {
                    frontier = from_all(node, &frontier);
                    all.extend(&frontier);
                }
                all
            }
        }
    }

    /// xorshift64: enough randomness for tests, and reproducible.
    struct Rng(u64);

    impl Rng {
        fn below(&mut self, n: u64) -> u64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            self.0 % n
        }
    }

    fn random_pattern(rng: &mut Rng, depth: u32) -> String {
        if depth == 0 || rng.below(4) == 0 {
            let atoms = [
                "a", "b", "-", ".", "[ab]", "[^a]", "^", "$", r"\b", r"\B", r"\<", r"\>", "()",
                r"\w",
            ];
            return atoms[rng.below(atoms.len() as u64) as usize].to_string();
        }
        let a = random_pattern(rng, depth - 1);
        match rng.below(4) {
            0 => format!("({a}|{})", random_pattern(rng, depth - 1)),
            1 => {
                let ops = ["*", "+", "?", "{2}", "{1,3}", "{2,}"];
                format!("({a}){}", ops[rng.below(6) as usize])
            }
            _ => format!("{a}{}", random_pattern(rng, depth - 1)),
        }
    }

    #[test]
    fn agrees_with_the_reference_on_random_patterns() {
        let mut rng = Rng(0x9e37_79b9_7f4a_7c15);
        for _ in 0..4000 {
            let pattern = random_pattern(&mut rng, 4);
            let ast = parser::parse(&pattern).unwrap();
            let mut regex = Regex::new(&pattern).unwrap();
            for _ in 0..8 {
                let length = rng.below(8);
                let text: Vec<u8> = (0..length)
                    .map(|_| b"ab- "[rng.below(4) as usize])
                    .collect();
                let from = rng.below(length + 1) as usize;
                let expected = (from..=text.len())
                    .find_map(|start| ends(&ast, &text, start).last().map(|&end| (start, end)));
                let shown = String::from_utf8_lossy(&text);
                assert_eq!(
                    regex.find_at(&text, from),
                    expected,
                    "pattern {pattern:?} on {shown:?} from {from}"
                );
                let matches = (0..=text.len()).any(|s| !ends(&ast, &text, s).is_empty());
                assert_eq!(regex.is_match(&text), matches, "{pattern:?} on {shown:?}");
            }
        }
    }
}
