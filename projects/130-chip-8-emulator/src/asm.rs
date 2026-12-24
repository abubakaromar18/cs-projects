//! A two-pass CHIP-8 assembler.
//!
//! Syntax follows Cowgod's mnemonics, the same text that [`Instruction`]'s
//! `Display` prints:
//!
//! ```text
//! ; comments start with a semicolon
//! start:  LD   V0, 0x0A       ; numbers: 10, 0x0A, #0A, $0A, 0b1010, %1010, -1
//!         LD   I, sprite      ; labels may be used wherever an address or byte goes
//!         DRW  V1, V2, 5
//!         JP   start
//! sprite: DB   0xF0, 0x90, 0xF0
//!         DW   0x1234         ; 16-bit big-endian words
//! ```
//!
//! **Pass 1** walks the source, records each label's address and works out
//! how many bytes every line occupies. **Pass 2** resolves operands (now that
//! forward references are known) and encodes. `SHR Vx` / `SHL Vx` without a
//! second register assemble as `SHR Vx, Vx`, which behaves the same under
//! every shift quirk.
//!
//! Reserved operand names (`I`, `[I]`, `DT`, `ST`, `K`, `F`, `B`, `V0`–`VF`)
//! cannot be used as labels.

use std::collections::HashMap;
use std::fmt;

use crate::cpu::{MAX_ROM_SIZE, PROGRAM_START};
use crate::instruction::Instruction;

/// An assembly error with its 1-based source line.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AsmError {
    pub line: usize,
    pub message: String,
}

impl fmt::Display for AsmError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "line {}: {}", self.line, self.message)
    }
}

impl std::error::Error for AsmError {}

/// The assembled bytes plus the symbol table (label → address).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Program {
    pub bytes: Vec<u8>,
    pub labels: HashMap<String, u16>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Operand {
    V(u8),
    I,
    IndirectI,
    Dt,
    St,
    K,
    F,
    B,
    /// A number or label, resolved in pass 2.
    Value(String),
}

struct Statement {
    line: usize,
    mnemonic: String,
    operands: Vec<Operand>,
}

/// Assemble source text into a program that loads at 0x200.
pub fn assemble(source: &str) -> Result<Program, AsmError> {
    // ---- pass 1: labels and sizes ----
    let mut labels = HashMap::new();
    let mut statements = Vec::new();
    let mut addr = u32::from(PROGRAM_START);

    for (idx, raw) in source.lines().enumerate() {
        let line = idx + 1;
        let err = |message: String| AsmError { line, message };
        let mut text = raw.split(';').next().unwrap_or("").trim();

        // Any number of `label:` prefixes.
        while let Some(colon) = text.find(':') {
            let name = text[..colon].trim();
            if !is_identifier(name) {
                return Err(err(format!("invalid label name '{name}'")));
            }
            if is_reserved(name) {
                return Err(err(format!("'{name}' is reserved and cannot be a label")));
            }
            if labels.insert(name.to_string(), addr as u16).is_some() {
                return Err(err(format!("duplicate label '{name}'")));
            }
            text = text[colon + 1..].trim();
        }
        if text.is_empty() {
            continue;
        }

        let (mnemonic, rest) = match text.find(char::is_whitespace) {
            Some(pos) => (&text[..pos], text[pos..].trim()),
            None => (text, ""),
        };
        let mnemonic = mnemonic.to_ascii_uppercase();
        let operands = if rest.is_empty() {
            Vec::new()
        } else {
            rest.split(',')
                .map(|tok| {
                    let tok = tok.trim();
                    if tok.is_empty() {
                        Err(err("empty operand".into()))
                    } else {
                        Ok(parse_operand(tok))
                    }
                })
                .collect::<Result<Vec<_>, _>>()?
        };

        addr += match mnemonic.as_str() {
            "DB" => operands.len() as u32,
            "DW" => 2 * operands.len() as u32,
            _ => 2,
        };
        if addr as usize > usize::from(PROGRAM_START) + MAX_ROM_SIZE {
            return Err(err(format!(
                "program exceeds the {MAX_ROM_SIZE}-byte ROM limit"
            )));
        }
        statements.push(Statement {
            line,
            mnemonic,
            operands,
        });
    }

    // ---- pass 2: encode ----
    let resolver = Resolver { labels: &labels };
    let mut bytes = Vec::new();
    for stmt in &statements {
        resolver.encode(stmt, &mut bytes)?;
    }
    Ok(Program { bytes, labels })
}

fn is_identifier(s: &str) -> bool {
    let mut chars = s.chars();
    matches!(chars.next(), Some(c) if c.is_ascii_alphabetic() || c == '_')
        && chars.all(|c| c.is_ascii_alphanumeric() || c == '_')
}

fn is_reserved(s: &str) -> bool {
    !matches!(parse_operand(s), Operand::Value(_))
}

fn parse_operand(tok: &str) -> Operand {
    let upper = tok.to_ascii_uppercase();
    match upper.as_str() {
        "I" => Operand::I,
        "[I]" => Operand::IndirectI,
        "DT" => Operand::Dt,
        "ST" => Operand::St,
        "K" => Operand::K,
        "F" => Operand::F,
        "B" => Operand::B,
        _ => {
            let bytes = upper.as_bytes();
            if bytes.len() == 2 && bytes[0] == b'V' {
                if let Some(d) = (bytes[1] as char).to_digit(16) {
                    return Operand::V(d as u8);
                }
            }
            Operand::Value(tok.to_string())
        }
    }
}

/// Parse a numeric literal: decimal, `0x`/`#`/`$` hex, `0b`/`%` binary, optional `-`.
fn parse_number(tok: &str) -> Option<i64> {
    let (negative, body) = match tok.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, tok),
    };
    let lower = body.to_ascii_lowercase();
    let (digits, radix) = if let Some(h) = lower
        .strip_prefix("0x")
        .or(lower.strip_prefix('#'))
        .or(lower.strip_prefix('$'))
    {
        (h, 16)
    } else if let Some(b) = lower.strip_prefix("0b").or(lower.strip_prefix('%')) {
        (b, 2)
    } else {
        (lower.as_str(), 10)
    };
    let digits = digits.replace('_', "");
    let value = i64::from_str_radix(&digits, radix).ok()?;
    Some(if negative { -value } else { value })
}

struct Resolver<'a> {
    labels: &'a HashMap<String, u16>,
}

impl Resolver<'_> {
    fn value(&self, tok: &str, line: usize) -> Result<i64, AsmError> {
        if let Some(n) = parse_number(tok) {
            return Ok(n);
        }
        if is_identifier(tok) {
            return self
                .labels
                .get(tok)
                .map(|&a| i64::from(a))
                .ok_or_else(|| AsmError {
                    line,
                    message: format!("undefined label '{tok}'"),
                });
        }
        Err(AsmError {
            line,
            message: format!("cannot parse operand '{tok}'"),
        })
    }

    fn ranged(
        &self,
        tok: &str,
        line: usize,
        min: i64,
        max: i64,
        what: &str,
    ) -> Result<i64, AsmError> {
        let v = self.value(tok, line)?;
        if v < min || v > max {
            return Err(AsmError {
                line,
                message: format!("{what} {v} out of range {min}..={max}"),
            });
        }
        Ok(v)
    }

    fn addr(&self, tok: &str, line: usize) -> Result<u16, AsmError> {
        self.ranged(tok, line, 0, 0xFFF, "address")
            .map(|v| v as u16)
    }

    /// Bytes accept -128..=255; negatives are stored two's-complement (`ADD V0, -1`).
    fn byte(&self, tok: &str, line: usize) -> Result<u8, AsmError> {
        self.ranged(tok, line, -128, 255, "byte").map(|v| v as u8)
    }

    fn nibble(&self, tok: &str, line: usize) -> Result<u8, AsmError> {
        self.ranged(tok, line, 0, 15, "nibble").map(|v| v as u8)
    }

    fn encode(&self, stmt: &Statement, out: &mut Vec<u8>) -> Result<(), AsmError> {
        use Instruction::*;
        use Operand::*;
        let line = stmt.line;
        let m = stmt.mnemonic.as_str();
        let ops = stmt.operands.as_slice();

        // Data directives first.
        match m {
            "DB" | "DW" => {
                if ops.is_empty() {
                    return Err(AsmError {
                        line,
                        message: format!("{m} needs at least one value"),
                    });
                }
                for op in ops {
                    let Value(tok) = op else {
                        return Err(AsmError {
                            line,
                            message: format!("{m} takes numbers or labels"),
                        });
                    };
                    if m == "DB" {
                        out.push(self.byte(tok, line)?);
                    } else {
                        let w = self.ranged(tok, line, 0, 0xFFFF, "word")? as u16;
                        out.extend_from_slice(&w.to_be_bytes());
                    }
                }
                return Ok(());
            }
            _ => {}
        }

        let ins = match (m, ops) {
            ("CLS", []) => Cls,
            ("RET", []) => Ret,
            ("SYS", [Value(a)]) => Sys(self.addr(a, line)?),
            ("JP", [Value(a)]) => Jp(self.addr(a, line)?),
            ("JP", [V(0), Value(a)]) => JpV0(self.addr(a, line)?),
            ("CALL", [Value(a)]) => Call(self.addr(a, line)?),
            ("SE", [V(x), V(y)]) => SeReg(*x, *y),
            ("SE", [V(x), Value(n)]) => SeImm(*x, self.byte(n, line)?),
            ("SNE", [V(x), V(y)]) => SneReg(*x, *y),
            ("SNE", [V(x), Value(n)]) => SneImm(*x, self.byte(n, line)?),
            ("LD", [V(x), V(y)]) => LdReg(*x, *y),
            ("LD", [V(x), Value(n)]) => LdImm(*x, self.byte(n, line)?),
            ("LD", [I, Value(a)]) => LdI(self.addr(a, line)?),
            ("LD", [V(x), Dt]) => LdVxDt(*x),
            ("LD", [V(x), K]) => LdVxK(*x),
            ("LD", [Dt, V(x)]) => LdDtVx(*x),
            ("LD", [St, V(x)]) => LdStVx(*x),
            ("LD", [F, V(x)]) => LdF(*x),
            ("LD", [B, V(x)]) => LdB(*x),
            ("LD", [IndirectI, V(x)]) => StoreRegs(*x),
            ("LD", [V(x), IndirectI]) => LoadRegs(*x),
            ("ADD", [V(x), V(y)]) => AddReg(*x, *y),
            ("ADD", [V(x), Value(n)]) => AddImm(*x, self.byte(n, line)?),
            ("ADD", [I, V(x)]) => AddI(*x),
            ("OR", [V(x), V(y)]) => Or(*x, *y),
            ("AND", [V(x), V(y)]) => And(*x, *y),
            ("XOR", [V(x), V(y)]) => Xor(*x, *y),
            ("SUB", [V(x), V(y)]) => Sub(*x, *y),
            ("SUBN", [V(x), V(y)]) => Subn(*x, *y),
            ("SHR", [V(x)]) => Shr(*x, *x),
            ("SHR", [V(x), V(y)]) => Shr(*x, *y),
            ("SHL", [V(x)]) => Shl(*x, *x),
            ("SHL", [V(x), V(y)]) => Shl(*x, *y),
            ("RND", [V(x), Value(n)]) => Rnd(*x, self.byte(n, line)?),
            ("DRW", [V(x), V(y), Value(n)]) => Drw(*x, *y, self.nibble(n, line)?),
            ("SKP", [V(x)]) => Skp(*x),
            ("SKNP", [V(x)]) => Sknp(*x),
            _ if KNOWN.contains(&m) => {
                return Err(AsmError {
                    line,
                    message: format!("invalid operands for {m}"),
                })
            }
            _ => {
                return Err(AsmError {
                    line,
                    message: format!("unknown mnemonic '{m}'"),
                })
            }
        };
        out.extend_from_slice(&ins.encode().to_be_bytes());
        Ok(())
    }
}

const KNOWN: &[&str] = &[
    "CLS", "RET", "SYS", "JP", "CALL", "SE", "SNE", "LD", "ADD", "OR", "AND", "XOR", "SUB", "SUBN",
    "SHR", "SHL", "RND", "DRW", "SKP", "SKNP",
];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn numbers() {
        assert_eq!(parse_number("42"), Some(42));
        assert_eq!(parse_number("0x2A"), Some(42));
        assert_eq!(parse_number("#2a"), Some(42));
        assert_eq!(parse_number("$2A"), Some(42));
        assert_eq!(parse_number("0b101010"), Some(42));
        assert_eq!(parse_number("%0010_1010"), Some(42));
        assert_eq!(parse_number("-1"), Some(-1));
        assert_eq!(parse_number("loop"), None);
    }

    #[test]
    fn operands() {
        assert_eq!(parse_operand("vA"), Operand::V(10));
        assert_eq!(parse_operand("[i]"), Operand::IndirectI);
        assert_eq!(parse_operand("VAX"), Operand::Value("VAX".into()));
    }
}
