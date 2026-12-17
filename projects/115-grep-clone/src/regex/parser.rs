//! Recursive-descent parser for extended regular expressions.
//!
//! ```text
//! alternation := concat ('|' concat)*
//! concat      := repeat*
//! repeat      := atom ('*' | '+' | '?' | '{' bounds '}')*
//! atom        := char | '.' | '^' | '$' | class | escape | '(' alternation ')'
//! ```

use std::fmt;

use super::ast::{Assertion, Ast, Class, ClassItem, ClassName};

/// Largest count accepted in `{m,n}`.
const MAX_REPEAT: u32 = 1000;
/// Nesting limit, so that hostile patterns cannot overflow the stack.
const MAX_DEPTH: usize = 200;

/// A syntax error and the character offset it refers to.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Error {
    pub message: String,
    pub pattern: String,
    pub position: usize,
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "invalid pattern: {}\n  {}\n  {:>width$}",
            self.message,
            self.pattern,
            '^',
            width = self.position + 1
        )
    }
}

impl std::error::Error for Error {}

pub fn parse(pattern: &str) -> Result<Ast, Error> {
    let mut parser = Parser {
        pattern,
        chars: pattern.chars().collect(),
        pos: 0,
        depth: 0,
    };
    let ast = parser.alternation()?;
    // `alternation` only stops early at a ')' that no group is waiting for.
    if parser.pos < parser.chars.len() {
        return Err(parser.error_at(parser.pos, "unmatched ')'"));
    }
    Ok(ast)
}

struct Parser<'p> {
    pattern: &'p str,
    chars: Vec<char>,
    pos: usize,
    depth: usize,
}

impl Parser<'_> {
    fn peek(&self) -> Option<char> {
        self.chars.get(self.pos).copied()
    }

    fn eat(&mut self, expected: char) -> bool {
        let found = self.peek() == Some(expected);
        if found {
            self.pos += 1;
        }
        found
    }

    fn eat_str(&mut self, expected: &str) -> bool {
        let found = expected
            .chars()
            .enumerate()
            .all(|(i, c)| self.chars.get(self.pos + i) == Some(&c));
        if found {
            self.pos += expected.chars().count();
        }
        found
    }

    fn error_at(&self, position: usize, message: impl Into<String>) -> Error {
        Error {
            message: message.into(),
            pattern: self.pattern.to_string(),
            position,
        }
    }

    fn alternation(&mut self) -> Result<Ast, Error> {
        let mut branches = vec![self.concat()?];
        while self.eat('|') {
            branches.push(self.concat()?);
        }
        Ok(match branches.len() {
            1 => branches.remove(0),
            _ => Ast::Alternate(branches),
        })
    }

    fn concat(&mut self) -> Result<Ast, Error> {
        let mut parts = Vec::new();
        while !matches!(self.peek(), None | Some('|' | ')')) {
            parts.push(self.repeat()?);
        }
        Ok(match parts.len() {
            0 => Ast::Empty,
            1 => parts.remove(0),
            _ => Ast::Concat(parts),
        })
    }

    fn repeat(&mut self) -> Result<Ast, Error> {
        let mut node = self.atom()?;
        let mut stacked = 0;
        loop {
            let start = self.pos;
            let (min, max) = match self.peek() {
                Some('*') => (0, None),
                Some('+') => (1, None),
                Some('?') => (0, Some(1)),
                Some('{') => match self.bounds()? {
                    Some(bounds) => bounds,
                    None => return Ok(node), // a literal brace, parsed as the next atom
                },
                _ => return Ok(node),
            };
            if self.pos == start {
                self.pos += 1; // single-character operator; `bounds` advances itself
            }
            stacked += 1;
            if stacked > MAX_DEPTH {
                return Err(self.error_at(start, "too many stacked repetitions"));
            }
            node = Ast::Repeat {
                node: Box::new(node),
                min,
                max,
            };
        }
    }

    /// Parse `{m}`, `{m,}`, `{,n}` or `{m,n}`. Returns `None` without consuming
    /// anything if the brace does not start an interval, as in `{foo}`.
    fn bounds(&mut self) -> Result<Option<(u32, Option<u32>)>, Error> {
        let start = self.pos;
        self.pos += 1;
        let min = self.number();
        let comma = self.eat(',');
        let max = if comma { self.number() } else { min };
        if !self.eat('}') || (min.is_none() && max.is_none()) {
            self.pos = start;
            return Ok(None);
        }
        let low = min.unwrap_or(0);
        if low.max(max.unwrap_or(0)) > MAX_REPEAT {
            let message = format!("repetition count exceeds {MAX_REPEAT}");
            return Err(self.error_at(start, message));
        }
        if max.is_some_and(|high| high < low) {
            return Err(self.error_at(start, "repetition range is reversed"));
        }
        Ok(Some((low, max)))
    }

    /// A run of digits, saturating so that huge values are rejected later.
    fn number(&mut self) -> Option<u32> {
        let mut value: Option<u32> = None;
        while let Some(digit) = self.peek().and_then(|c| c.to_digit(10)) {
            value = Some(value.unwrap_or(0).saturating_mul(10).saturating_add(digit));
            self.pos += 1;
        }
        value
    }

    fn atom(&mut self) -> Result<Ast, Error> {
        let start = self.pos;
        let c = self.chars[start]; // `concat` checked that a character is left
        self.pos += 1;
        Ok(match c {
            '.' => Ast::Any,
            '^' => Ast::Assert(Assertion::LineStart),
            '$' => Ast::Assert(Assertion::LineEnd),
            '(' => return self.group(start),
            '[' => Ast::Class(self.bracket(start)?),
            '\\' => return self.escape(start),
            '*' | '+' | '?' => {
                return Err(self.error_at(start, format!("nothing for '{c}' to repeat")))
            }
            _ => Ast::Literal(c),
        })
    }

    fn group(&mut self, start: usize) -> Result<Ast, Error> {
        if self.peek() == Some('?') && !self.eat_str("?:") {
            return Err(self.error_at(start, "only (?:...) groups are supported"));
        }
        self.depth += 1;
        if self.depth > MAX_DEPTH {
            return Err(self.error_at(start, "groups are nested too deeply"));
        }
        let inner = self.alternation()?;
        self.depth -= 1;
        if !self.eat(')') {
            return Err(self.error_at(start, "unclosed group"));
        }
        Ok(inner)
    }

    fn escape(&mut self, start: usize) -> Result<Ast, Error> {
        let Some(c) = self.peek() else {
            return Err(self.error_at(start, "trailing backslash"));
        };
        self.pos += 1;
        Ok(match c {
            'b' => Ast::Assert(Assertion::WordBoundary),
            'B' => Ast::Assert(Assertion::NotWordBoundary),
            '<' => Ast::Assert(Assertion::WordStart),
            '>' => Ast::Assert(Assertion::WordEnd),
            '1'..='9' => {
                return Err(self.error_at(
                    start,
                    "backreferences are not supported (they rule out linear-time matching)",
                ))
            }
            _ => match shorthand(c) {
                Some(item) => Ast::Class(Class {
                    items: vec![item],
                    negated: false,
                }),
                None => Ast::Literal(self.escaped_char(start, c)?),
            },
        })
    }

    /// An escape denoting one character. Unknown letters are rejected so that
    /// typos do not silently match something else.
    fn escaped_char(&self, start: usize, c: char) -> Result<char, Error> {
        match c {
            't' => Ok('\t'),
            'r' => Ok('\r'),
            'n' => Ok('\n'),
            _ if c.is_ascii_alphanumeric() => {
                Err(self.error_at(start, format!("unknown escape '\\{c}'")))
            }
            _ => Ok(c),
        }
    }

    /// Parse the rest of a bracket expression; `start` is the offset of `[`.
    fn bracket(&mut self, start: usize) -> Result<Class, Error> {
        let negated = self.eat('^');
        let mut items = Vec::new();
        let first = self.pos;
        loop {
            let item_start = self.pos;
            // A ']' in first position is an ordinary member: `[]abc]`.
            if self.pos > first && self.eat(']') {
                return Ok(Class { items, negated });
            }
            let low = match self.bracket_member(start)? {
                ClassItem::Range(c, _) => c,
                named => {
                    items.push(named);
                    continue;
                }
            };
            // A '-' forms a range unless it is the last member: `[a-]`.
            let is_range = self.peek() == Some('-')
                && !matches!(self.chars.get(self.pos + 1), None | Some(']'));
            if !is_range {
                items.push(ClassItem::Range(low, low));
                continue;
            }
            self.pos += 1;
            match self.bracket_member(start)? {
                ClassItem::Range(high, _) if low <= high => items.push(ClassItem::Range(low, high)),
                ClassItem::Range(..) => {
                    return Err(self.error_at(item_start, "character range is reversed"))
                }
                ClassItem::Named { .. } => {
                    return Err(self.error_at(item_start, "a class cannot end a range"))
                }
            }
        }
    }

    /// One member: a character, an escape, or `[:name:]`.
    fn bracket_member(&mut self, start: usize) -> Result<ClassItem, Error> {
        let here = self.pos;
        let Some(c) = self.peek() else {
            return Err(self.error_at(start, "unclosed '['"));
        };
        if self.eat_str("[:") {
            let mut name = String::new();
            while let Some(letter) = self.peek().filter(char::is_ascii_alphabetic) {
                name.push(letter);
                self.pos += 1;
            }
            if !self.eat_str(":]") {
                return Err(self.error_at(here, "unclosed '[:'"));
            }
            return match ClassName::from_posix(&name) {
                Some(name) => Ok(ClassItem::Named {
                    name,
                    negated: false,
                }),
                None => Err(self.error_at(here, format!("unknown class '[:{name}:]'"))),
            };
        }
        self.pos += 1;
        if c != '\\' {
            return Ok(ClassItem::Range(c, c));
        }
        let Some(escaped) = self.peek() else {
            return Err(self.error_at(start, "unclosed '['"));
        };
        self.pos += 1;
        match shorthand(escaped) {
            Some(item) => Ok(item),
            None => self
                .escaped_char(here, escaped)
                .map(|c| ClassItem::Range(c, c)),
        }
    }
}

/// `\d`, `\w`, `\s` and their upper-case complements.
fn shorthand(c: char) -> Option<ClassItem> {
    let name = match c.to_ascii_lowercase() {
        'd' => ClassName::Digit,
        'w' => ClassName::Word,
        's' => ClassName::Space,
        _ => return None,
    };
    Some(ClassItem::Named {
        name,
        negated: c.is_ascii_uppercase(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lit(c: char) -> Ast {
        Ast::Literal(c)
    }

    fn error(pattern: &str) -> (String, usize) {
        let e = parse(pattern).expect_err(pattern);
        (e.message, e.position)
    }

    #[test]
    fn precedence_is_repeat_then_concat_then_alternate() {
        let star = Ast::Repeat {
            node: Box::new(lit('b')),
            min: 0,
            max: None,
        };
        assert_eq!(
            parse("ab*|c").unwrap(),
            Ast::Alternate(vec![Ast::Concat(vec![lit('a'), star]), lit('c')])
        );
    }

    #[test]
    fn intervals() {
        for (pattern, bounds) in [
            ("a{2}", (2, Some(2))),
            ("a{2,}", (2, None)),
            ("a{,3}", (0, Some(3))),
            ("a{2,3}", (2, Some(3))),
        ] {
            match parse(pattern).unwrap() {
                Ast::Repeat { min, max, .. } => assert_eq!((min, max), bounds, "{pattern}"),
                other => panic!("{pattern}: {other:?}"),
            }
        }
    }

    #[test]
    fn braces_that_are_not_intervals_are_literal() {
        for pattern in ["a{", "a{}", "a{,}", "a{x}", "{foo}"] {
            let expected = Ast::literal(pattern);
            assert_eq!(parse(pattern).unwrap(), expected, "{pattern}");
        }
    }

    #[test]
    fn bracket_edge_cases() {
        let class = |pattern: &str| match parse(pattern).unwrap() {
            Ast::Class(class) => class,
            other => panic!("{other:?}"),
        };
        assert!(class("[]a]").contains(']'));
        assert!(!class("[^]a]").contains(']'));
        assert!(class("[a-]").contains('-'));
        assert!(class("[-a]").contains('-'));
        assert!(class("[[:digit:]_]").contains('7'));
        assert!(class(r"[\d\]]").contains(']'));
        assert!(class(r"[\D]").contains('x'));
        assert!(class("[a^]").contains('^'));
    }

    #[test]
    fn errors_point_at_the_problem() {
        assert_eq!(error("ab(c"), ("unclosed group".into(), 2));
        assert_eq!(error("ab)c"), ("unmatched ')'".into(), 2));
        assert_eq!(error("x[a"), ("unclosed '['".into(), 1));
        assert_eq!(error("x[z-a]").1, 2);
        assert_eq!(error("a|*").1, 2);
        assert_eq!(error("a{3,2}").1, 1);
        assert_eq!(error("a{99999999999}").1, 1);
        assert_eq!(error(r"a\").1, 1);
        assert_eq!(error(r"(a)\1").1, 3);
        assert_eq!(error("[[:nope:]]").1, 1);
        assert_eq!(error("(?=a)").1, 0);
    }

    #[test]
    fn deep_nesting_is_an_error_not_a_crash() {
        assert!(parse(&"(".repeat(100_000)).is_err());
        assert!(parse(&format!("a{}", "*".repeat(100_000))).is_err());
    }
}
