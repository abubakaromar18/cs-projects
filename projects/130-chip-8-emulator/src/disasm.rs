//! Disassembler: turns ROM bytes back into assembler source.
//!
//! CHIP-8 ROMs mix code and data with nothing to tell them apart, so this is a
//! *linear sweep*: every aligned pair of bytes is decoded as an instruction,
//! and pairs that are not valid opcodes come out as `DB` directives. Because
//! the output uses exactly the syntax [`crate::asm`] accepts, re-assembling a
//! listing reproduces the original bytes.

use crate::instruction::Instruction;

/// One disassembled line.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Line {
    pub addr: u16,
    pub bytes: Vec<u8>,
    pub text: String,
}

/// Disassemble `rom`, assuming it is loaded at `origin`.
pub fn disassemble(rom: &[u8], origin: u16) -> Vec<Line> {
    rom.chunks(2)
        .enumerate()
        .map(|(n, chunk)| {
            let addr = origin.wrapping_add((n * 2) as u16);
            let text = match *chunk {
                [hi, lo] => match Instruction::decode(u16::from_be_bytes([hi, lo])) {
                    Some(ins) => ins.to_string(),
                    None => format!("DB {hi:#04X}, {lo:#04X}"),
                },
                [b] => format!("DB {b:#04X}"),
                _ => unreachable!("chunks(2) yields one or two bytes"),
            };
            Line {
                addr,
                bytes: chunk.to_vec(),
                text,
            }
        })
        .collect()
}

/// A human-readable listing: address, raw bytes, then the instruction.
///
/// ```text
/// 0x200  6A1C  LD VA, 0x1C
/// ```
pub fn listing(rom: &[u8], origin: u16) -> String {
    disassemble(rom, origin)
        .iter()
        .map(|l| {
            let hex: String = l.bytes.iter().map(|b| format!("{b:02X}")).collect();
            format!("{:#05X}  {hex:<4}  {}\n", l.addr, l.text)
        })
        .collect()
}

/// Just the source text, one instruction per line — re-assemblable.
pub fn source(rom: &[u8], origin: u16) -> String {
    disassemble(rom, origin)
        .iter()
        .map(|l| format!("{}\n", l.text))
        .collect()
}
