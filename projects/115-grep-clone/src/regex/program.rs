//! Thompson's construction: compile an [`Ast`] into NFA instructions.

use super::ast::{Assertion, Ast, Class};

/// Upper bound on program size; nested intervals multiply, so `((a{999}){999})`
/// would otherwise expand to a million states.
const MAX_INSTRUCTIONS: usize = 100_000;

/// One NFA state. `Char`, `Any` and `Set` consume a character and fall through
/// to the next instruction; the others are epsilon transitions.
#[derive(Debug, Clone)]
pub enum Inst {
    Char(char),
    Any,
    Set(CharSet),
    Assert(Assertion),
    Split(usize, usize),
    Jump(usize),
    Match,
}

impl Inst {
    /// Whether this instruction consumes `c`.
    #[inline]
    pub fn accepts(&self, c: char) -> bool {
        match self {
            Inst::Char(expected) => *expected == c,
            Inst::Any => true,
            Inst::Set(set) => set.contains(c),
            _ => false,
        }
    }
}

/// A class with its ASCII part flattened into a bitmap, so that the common
/// case is one shift and mask.
#[derive(Debug, Clone)]
pub struct CharSet {
    ascii: u128,
    class: Class,
    ignore_case: bool,
}

impl CharSet {
    fn new(class: Class, ignore_case: bool) -> CharSet {
        let mut set = CharSet {
            ascii: 0,
            class,
            ignore_case,
        };
        for byte in 0..128u8 {
            if set.contains_slow(byte as char) {
                set.ascii |= 1 << byte;
            }
        }
        set
    }

    #[inline]
    fn contains(&self, c: char) -> bool {
        if c.is_ascii() {
            self.ascii >> (c as u32) & 1 == 1
        } else {
            self.contains_slow(c)
        }
    }

    fn contains_slow(&self, c: char) -> bool {
        if !self.ignore_case {
            return self.class.contains(c);
        }
        // Fold before negating: `[^a]` with -i must reject both 'a' and 'A'.
        let member = case_variants(c)
            .into_iter()
            .any(|v| self.class.items.iter().any(|item| item.contains(v)));
        member != self.class.negated
    }
}

/// `c` with its simple lower- and upper-case forms. Mappings that expand to
/// several characters (such as 'ß' to "SS") are ignored.
fn case_variants(c: char) -> [char; 3] {
    fn single(mut mapped: impl Iterator<Item = char>, original: char) -> char {
        match (mapped.next(), mapped.next()) {
            (Some(only), None) => only,
            _ => original,
        }
    }
    [c, single(c.to_lowercase(), c), single(c.to_uppercase(), c)]
}

#[derive(Debug, Clone)]
pub struct Program {
    pub insts: Vec<Inst>,
    /// Bytes that can begin a match, or `None` if the empty string matches.
    /// Lets the matcher skip ahead while no thread is alive.
    pub first_bytes: Option<Box<[bool; 256]>>,
}

/// The pattern expands to more than [`MAX_INSTRUCTIONS`] states.
#[derive(Debug, PartialEq, Eq)]
pub struct TooLarge;

impl Program {
    pub fn compile(ast: &Ast, ignore_case: bool) -> Result<Program, TooLarge> {
        let mut compiler = Compiler {
            insts: Vec::new(),
            ignore_case,
        };
        compiler.emit(ast)?;
        compiler.push(Inst::Match)?;
        let first_bytes = first_bytes(&compiler.insts);
        Ok(Program {
            insts: compiler.insts,
            first_bytes,
        })
    }
}

struct Compiler {
    insts: Vec<Inst>,
    ignore_case: bool,
}

impl Compiler {
    fn push(&mut self, inst: Inst) -> Result<usize, TooLarge> {
        if self.insts.len() >= MAX_INSTRUCTIONS {
            return Err(TooLarge);
        }
        self.insts.push(inst);
        Ok(self.insts.len() - 1)
    }

    fn emit(&mut self, ast: &Ast) -> Result<(), TooLarge> {
        match ast {
            Ast::Empty => {}
            Ast::Literal(c) => {
                let variants = case_variants(*c);
                if self.ignore_case && variants.iter().any(|v| v != c) {
                    let class = Class {
                        items: variants
                            .iter()
                            .map(|&v| super::ast::ClassItem::Range(v, v))
                            .collect(),
                        negated: false,
                    };
                    self.push(Inst::Set(CharSet::new(class, true)))?;
                } else {
                    self.push(Inst::Char(*c))?;
                }
            }
            Ast::Any => {
                self.push(Inst::Any)?;
            }
            Ast::Class(class) => {
                self.push(Inst::Set(CharSet::new(class.clone(), self.ignore_case)))?;
            }
            Ast::Assert(assertion) => {
                self.push(Inst::Assert(*assertion))?;
            }
            Ast::Concat(parts) => {
                for part in parts {
                    self.emit(part)?;
                }
            }
            Ast::Alternate(branches) => self.emit_alternate(branches)?,
            Ast::Repeat { node, min, max } => self.emit_repeat(node, *min, *max)?,
        }
        Ok(())
    }

    /// `split L1, L2; L1: branch; jump END; L2: ...; END:`
    fn emit_alternate(&mut self, branches: &[Ast]) -> Result<(), TooLarge> {
        let Some((last, rest)) = branches.split_last() else {
            return Ok(());
        };
        let mut jumps = Vec::new();
        for branch in rest {
            let split = self.push(Inst::Split(0, 0))?;
            self.emit(branch)?;
            jumps.push(self.push(Inst::Jump(0))?);
            self.insts[split] = Inst::Split(split + 1, self.insts.len());
        }
        self.emit(last)?;
        let end = self.insts.len();
        for jump in jumps {
            self.insts[jump] = Inst::Jump(end);
        }
        Ok(())
    }

    /// Counted repetition is expanded: `x{2,4}` becomes `xx(x(x)?)?`.
    fn emit_repeat(&mut self, node: &Ast, min: u32, max: Option<u32>) -> Result<(), TooLarge> {
        for _ in 0..min {
            self.emit(node)?;
        }
        match max {
            // L1: split L2, END; L2: node; jump L1; END:
            None => {
                let split = self.push(Inst::Split(0, 0))?;
                self.emit(node)?;
                self.push(Inst::Jump(split))?;
                self.insts[split] = Inst::Split(split + 1, self.insts.len());
            }
            Some(max) => {
                let mut splits = Vec::new();
                for _ in min..max {
                    splits.push(self.push(Inst::Split(0, 0))?);
                    self.emit(node)?;
                }
                let end = self.insts.len();
                for split in splits {
                    self.insts[split] = Inst::Split(split + 1, end);
                }
            }
        }
        Ok(())
    }
}

/// Walk the epsilon closure of the start state, optimistically assuming every
/// assertion holds, and collect the bytes its consuming states accept.
fn first_bytes(insts: &[Inst]) -> Option<Box<[bool; 256]>> {
    let mut bytes = Box::new([false; 256]);
    // Non-ASCII leads are always possible; the matcher decides exactly.
    bytes[128..].fill(true);
    let mut seen = vec![false; insts.len()];
    let mut stack = vec![0];
    while let Some(pc) = stack.pop() {
        if std::mem::replace(&mut seen[pc], true) {
            continue;
        }
        match &insts[pc] {
            Inst::Match => return None,
            Inst::Split(a, b) => stack.extend([*a, *b]),
            Inst::Jump(target) => stack.push(*target),
            Inst::Assert(_) => stack.push(pc + 1),
            consuming => {
                for byte in 0..128u8 {
                    bytes[byte as usize] |= consuming.accepts(byte as char);
                }
            }
        }
    }
    Some(bytes)
}
