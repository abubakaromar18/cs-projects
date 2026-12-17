//! The syntax tree produced by the parser and consumed by the compiler.

/// A parsed regular expression. Groups leave no node behind: nesting in the
/// tree already expresses them, and grep never needs capture positions.
#[derive(Debug, Clone, PartialEq)]
pub enum Ast {
    Empty,
    Literal(char),
    /// `.`: any valid character.
    Any,
    Class(Class),
    Assert(Assertion),
    Concat(Vec<Ast>),
    Alternate(Vec<Ast>),
    Repeat {
        node: Box<Ast>,
        min: u32,
        /// `None` means unbounded.
        max: Option<u32>,
    },
}

impl Ast {
    /// An AST matching `text` verbatim (used by `-F`).
    pub fn literal(text: &str) -> Ast {
        Ast::Concat(text.chars().map(Ast::Literal).collect())
    }
}

/// Zero-width conditions on the characters around a position.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Assertion {
    LineStart,
    LineEnd,
    WordBoundary,
    NotWordBoundary,
    WordStart,
    WordEnd,
    /// The previous character is not a word character (left half of `-w`).
    NoWordBefore,
    /// The next character is not a word character (right half of `-w`).
    NoWordAfter,
}

impl Assertion {
    /// Evaluate given whether the neighbours are word characters. Line edges
    /// are passed separately because "no neighbour" also counts as non-word.
    pub fn holds(self, at_start: bool, at_end: bool, before: bool, after: bool) -> bool {
        match self {
            Assertion::LineStart => at_start,
            Assertion::LineEnd => at_end,
            Assertion::WordBoundary => before != after,
            Assertion::NotWordBoundary => before == after,
            Assertion::WordStart => !before && after,
            Assertion::WordEnd => before && !after,
            Assertion::NoWordBefore => !before,
            Assertion::NoWordAfter => !after,
        }
    }
}

/// A bracket expression or shorthand such as `\d`.
#[derive(Debug, Clone, PartialEq)]
pub struct Class {
    pub items: Vec<ClassItem>,
    pub negated: bool,
}

impl Class {
    pub fn contains(&self, c: char) -> bool {
        self.items.iter().any(|item| item.contains(c)) != self.negated
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum ClassItem {
    /// Inclusive range; a single character is a range of one.
    Range(char, char),
    Named {
        name: ClassName,
        negated: bool,
    },
}

impl ClassItem {
    pub fn contains(&self, c: char) -> bool {
        match *self {
            ClassItem::Range(lo, hi) => (lo..=hi).contains(&c),
            ClassItem::Named { name, negated } => name.contains(c) != negated,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ClassName {
    Alpha,
    Digit,
    Alnum,
    Upper,
    Lower,
    Space,
    Blank,
    Punct,
    Print,
    Graph,
    Cntrl,
    Xdigit,
    /// `\w`: alphanumerics and underscore.
    Word,
}

impl ClassName {
    /// Look up the name used inside `[[:name:]]`.
    pub fn from_posix(name: &str) -> Option<ClassName> {
        Some(match name {
            "alpha" => ClassName::Alpha,
            "digit" => ClassName::Digit,
            "alnum" => ClassName::Alnum,
            "upper" => ClassName::Upper,
            "lower" => ClassName::Lower,
            "space" => ClassName::Space,
            "blank" => ClassName::Blank,
            "punct" => ClassName::Punct,
            "print" => ClassName::Print,
            "graph" => ClassName::Graph,
            "cntrl" => ClassName::Cntrl,
            "xdigit" => ClassName::Xdigit,
            _ => return None,
        })
    }

    pub fn contains(self, c: char) -> bool {
        match self {
            ClassName::Alpha => c.is_alphabetic(),
            ClassName::Digit => c.is_ascii_digit(),
            ClassName::Alnum => c.is_alphanumeric(),
            ClassName::Upper => c.is_uppercase(),
            ClassName::Lower => c.is_lowercase(),
            ClassName::Space => c.is_whitespace(),
            ClassName::Blank => c == ' ' || c == '\t',
            ClassName::Punct => c.is_ascii_punctuation(),
            ClassName::Print => !c.is_control(),
            ClassName::Graph => !c.is_control() && !c.is_whitespace(),
            ClassName::Cntrl => c.is_control(),
            ClassName::Xdigit => c.is_ascii_hexdigit(),
            ClassName::Word => is_word_char(c),
        }
    }
}

pub fn is_word_char(c: char) -> bool {
    c == '_' || c.is_alphanumeric()
}
