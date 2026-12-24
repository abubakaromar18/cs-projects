//! The CHIP-8 instruction set as a typed enum.
//!
//! Every opcode is 16 bits, big-endian. The high nibble selects the family and
//! the remaining nibbles are operands, conventionally named:
//!
//! ```text
//!   NNN  12-bit address      NN  8-bit immediate      N  4-bit nibble
//!   X    register (bits 8–11) Y  register (bits 4–7)
//! ```
//!
//! [`Instruction::decode`] and [`Instruction::encode`] are exact inverses for
//! every opcode that decodes, and the `Display` impl prints assembler syntax
//! accepted by [`crate::asm`] — so decode → print → assemble is a round trip.

use std::fmt;

/// A register index, 0–15 (`V0`–`VF`).
pub type Reg = u8;

/// One decoded CHIP-8 instruction (Cowgod's mnemonics).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Instruction {
    /// `0NNN` SYS addr — call an RCA 1802 routine; ignored by interpreters.
    Sys(u16),
    /// `00E0` CLS — clear the display.
    Cls,
    /// `00EE` RET — return from subroutine.
    Ret,
    /// `1NNN` JP addr.
    Jp(u16),
    /// `2NNN` CALL addr.
    Call(u16),
    /// `3XNN` SE Vx, byte — skip next if Vx == NN.
    SeImm(Reg, u8),
    /// `4XNN` SNE Vx, byte — skip next if Vx != NN.
    SneImm(Reg, u8),
    /// `5XY0` SE Vx, Vy.
    SeReg(Reg, Reg),
    /// `6XNN` LD Vx, byte.
    LdImm(Reg, u8),
    /// `7XNN` ADD Vx, byte (no carry flag).
    AddImm(Reg, u8),
    /// `8XY0` LD Vx, Vy.
    LdReg(Reg, Reg),
    /// `8XY1` OR Vx, Vy.
    Or(Reg, Reg),
    /// `8XY2` AND Vx, Vy.
    And(Reg, Reg),
    /// `8XY3` XOR Vx, Vy.
    Xor(Reg, Reg),
    /// `8XY4` ADD Vx, Vy — VF = carry.
    AddReg(Reg, Reg),
    /// `8XY5` SUB Vx, Vy — Vx = Vx - Vy, VF = NOT borrow.
    Sub(Reg, Reg),
    /// `8XY6` SHR Vx, Vy — VF = bit shifted out.
    Shr(Reg, Reg),
    /// `8XY7` SUBN Vx, Vy — Vx = Vy - Vx, VF = NOT borrow.
    Subn(Reg, Reg),
    /// `8XYE` SHL Vx, Vy — VF = bit shifted out.
    Shl(Reg, Reg),
    /// `9XY0` SNE Vx, Vy.
    SneReg(Reg, Reg),
    /// `ANNN` LD I, addr.
    LdI(u16),
    /// `BNNN` JP V0, addr.
    JpV0(u16),
    /// `CXNN` RND Vx, byte — Vx = random & NN.
    Rnd(Reg, u8),
    /// `DXYN` DRW Vx, Vy, n — draw an N-byte sprite from I; VF = collision.
    Drw(Reg, Reg, u8),
    /// `EX9E` SKP Vx — skip if key Vx is down.
    Skp(Reg),
    /// `EXA1` SKNP Vx — skip if key Vx is up.
    Sknp(Reg),
    /// `FX07` LD Vx, DT.
    LdVxDt(Reg),
    /// `FX0A` LD Vx, K — block until a key is pressed and released.
    LdVxK(Reg),
    /// `FX15` LD DT, Vx.
    LdDtVx(Reg),
    /// `FX18` LD ST, Vx.
    LdStVx(Reg),
    /// `FX1E` ADD I, Vx.
    AddI(Reg),
    /// `FX29` LD F, Vx — I = address of font glyph for Vx.
    LdF(Reg),
    /// `FX33` LD B, Vx — store BCD of Vx at I, I+1, I+2.
    LdB(Reg),
    /// `FX55` LD [I], Vx — store V0..=Vx at I.
    StoreRegs(Reg),
    /// `FX65` LD Vx, [I] — load V0..=Vx from I.
    LoadRegs(Reg),
}

impl Instruction {
    /// Decode a raw opcode. Returns `None` for the bit patterns that are not
    /// CHIP-8 instructions (e.g. `5XY1`, `8XY8`, `E000`, `FXFF`).
    pub fn decode(op: u16) -> Option<Self> {
        use Instruction::*;
        let x = ((op >> 8) & 0xF) as u8;
        let y = ((op >> 4) & 0xF) as u8;
        let n = (op & 0xF) as u8;
        let nn = (op & 0xFF) as u8;
        let nnn = op & 0x0FFF;

        Some(match op >> 12 {
            0x0 => match op {
                0x00E0 => Cls,
                0x00EE => Ret,
                _ => Sys(nnn),
            },
            0x1 => Jp(nnn),
            0x2 => Call(nnn),
            0x3 => SeImm(x, nn),
            0x4 => SneImm(x, nn),
            0x5 if n == 0 => SeReg(x, y),
            0x6 => LdImm(x, nn),
            0x7 => AddImm(x, nn),
            0x8 => match n {
                0x0 => LdReg(x, y),
                0x1 => Or(x, y),
                0x2 => And(x, y),
                0x3 => Xor(x, y),
                0x4 => AddReg(x, y),
                0x5 => Sub(x, y),
                0x6 => Shr(x, y),
                0x7 => Subn(x, y),
                0xE => Shl(x, y),
                _ => return None,
            },
            0x9 if n == 0 => SneReg(x, y),
            0xA => LdI(nnn),
            0xB => JpV0(nnn),
            0xC => Rnd(x, nn),
            0xD => Drw(x, y, n),
            0xE => match nn {
                0x9E => Skp(x),
                0xA1 => Sknp(x),
                _ => return None,
            },
            0xF => match nn {
                0x07 => LdVxDt(x),
                0x0A => LdVxK(x),
                0x15 => LdDtVx(x),
                0x18 => LdStVx(x),
                0x1E => AddI(x),
                0x29 => LdF(x),
                0x33 => LdB(x),
                0x55 => StoreRegs(x),
                0x65 => LoadRegs(x),
                _ => return None,
            },
            _ => return None,
        })
    }

    /// Encode back to the raw 16-bit opcode.
    pub fn encode(self) -> u16 {
        use Instruction::*;
        let nnn = |family: u16, addr: u16| family << 12 | addr & 0x0FFF;
        let xnn =
            |family: u16, x: Reg, nn: u8| family << 12 | u16::from(x & 0xF) << 8 | u16::from(nn);
        let xyn = |family: u16, x: Reg, y: Reg, n: u8| {
            family << 12 | u16::from(x & 0xF) << 8 | u16::from(y & 0xF) << 4 | u16::from(n & 0xF)
        };
        match self {
            Sys(a) => nnn(0x0, a),
            Cls => 0x00E0,
            Ret => 0x00EE,
            Jp(a) => nnn(0x1, a),
            Call(a) => nnn(0x2, a),
            SeImm(x, nn) => xnn(0x3, x, nn),
            SneImm(x, nn) => xnn(0x4, x, nn),
            SeReg(x, y) => xyn(0x5, x, y, 0),
            LdImm(x, nn) => xnn(0x6, x, nn),
            AddImm(x, nn) => xnn(0x7, x, nn),
            LdReg(x, y) => xyn(0x8, x, y, 0x0),
            Or(x, y) => xyn(0x8, x, y, 0x1),
            And(x, y) => xyn(0x8, x, y, 0x2),
            Xor(x, y) => xyn(0x8, x, y, 0x3),
            AddReg(x, y) => xyn(0x8, x, y, 0x4),
            Sub(x, y) => xyn(0x8, x, y, 0x5),
            Shr(x, y) => xyn(0x8, x, y, 0x6),
            Subn(x, y) => xyn(0x8, x, y, 0x7),
            Shl(x, y) => xyn(0x8, x, y, 0xE),
            SneReg(x, y) => xyn(0x9, x, y, 0),
            LdI(a) => nnn(0xA, a),
            JpV0(a) => nnn(0xB, a),
            Rnd(x, nn) => xnn(0xC, x, nn),
            Drw(x, y, n) => xyn(0xD, x, y, n),
            Skp(x) => xnn(0xE, x, 0x9E),
            Sknp(x) => xnn(0xE, x, 0xA1),
            LdVxDt(x) => xnn(0xF, x, 0x07),
            LdVxK(x) => xnn(0xF, x, 0x0A),
            LdDtVx(x) => xnn(0xF, x, 0x15),
            LdStVx(x) => xnn(0xF, x, 0x18),
            AddI(x) => xnn(0xF, x, 0x1E),
            LdF(x) => xnn(0xF, x, 0x29),
            LdB(x) => xnn(0xF, x, 0x33),
            StoreRegs(x) => xnn(0xF, x, 0x55),
            LoadRegs(x) => xnn(0xF, x, 0x65),
        }
    }
}

impl fmt::Display for Instruction {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        use Instruction::*;
        match *self {
            Sys(a) => write!(f, "SYS {a:#05X}"),
            Cls => write!(f, "CLS"),
            Ret => write!(f, "RET"),
            Jp(a) => write!(f, "JP {a:#05X}"),
            Call(a) => write!(f, "CALL {a:#05X}"),
            SeImm(x, nn) => write!(f, "SE V{x:X}, {nn:#04X}"),
            SneImm(x, nn) => write!(f, "SNE V{x:X}, {nn:#04X}"),
            SeReg(x, y) => write!(f, "SE V{x:X}, V{y:X}"),
            LdImm(x, nn) => write!(f, "LD V{x:X}, {nn:#04X}"),
            AddImm(x, nn) => write!(f, "ADD V{x:X}, {nn:#04X}"),
            LdReg(x, y) => write!(f, "LD V{x:X}, V{y:X}"),
            Or(x, y) => write!(f, "OR V{x:X}, V{y:X}"),
            And(x, y) => write!(f, "AND V{x:X}, V{y:X}"),
            Xor(x, y) => write!(f, "XOR V{x:X}, V{y:X}"),
            AddReg(x, y) => write!(f, "ADD V{x:X}, V{y:X}"),
            Sub(x, y) => write!(f, "SUB V{x:X}, V{y:X}"),
            Shr(x, y) => write!(f, "SHR V{x:X}, V{y:X}"),
            Subn(x, y) => write!(f, "SUBN V{x:X}, V{y:X}"),
            Shl(x, y) => write!(f, "SHL V{x:X}, V{y:X}"),
            SneReg(x, y) => write!(f, "SNE V{x:X}, V{y:X}"),
            LdI(a) => write!(f, "LD I, {a:#05X}"),
            JpV0(a) => write!(f, "JP V0, {a:#05X}"),
            Rnd(x, nn) => write!(f, "RND V{x:X}, {nn:#04X}"),
            Drw(x, y, n) => write!(f, "DRW V{x:X}, V{y:X}, {n}"),
            Skp(x) => write!(f, "SKP V{x:X}"),
            Sknp(x) => write!(f, "SKNP V{x:X}"),
            LdVxDt(x) => write!(f, "LD V{x:X}, DT"),
            LdVxK(x) => write!(f, "LD V{x:X}, K"),
            LdDtVx(x) => write!(f, "LD DT, V{x:X}"),
            LdStVx(x) => write!(f, "LD ST, V{x:X}"),
            AddI(x) => write!(f, "ADD I, V{x:X}"),
            LdF(x) => write!(f, "LD F, V{x:X}"),
            LdB(x) => write!(f, "LD B, V{x:X}"),
            StoreRegs(x) => write!(f, "LD [I], V{x:X}"),
            LoadRegs(x) => write!(f, "LD V{x:X}, [I]"),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decode_encode_is_identity_for_every_valid_opcode() {
        let mut valid = 0;
        for op in 0..=u16::MAX {
            if let Some(ins) = Instruction::decode(op) {
                assert_eq!(ins.encode(), op, "{op:04X} -> {ins:?}");
                valid += 1;
            }
        }
        // 0/1/2/3/4/6/7/A/B/C/D families are fully populated (11 × 4096), plus
        // 5XY0 and 9XY0 (256 each), nine 8XYn forms, 2 × 16 EX.. and 9 × 16 FX..
        assert_eq!(valid, 11 * 4096 + 2 * 256 + 9 * 256 + 2 * 16 + 9 * 16);
    }

    #[test]
    fn invalid_patterns_are_rejected() {
        for op in [0x5121, 0x8008, 0x900F, 0xE000, 0xE19F, 0xF0FF, 0xF100] {
            assert_eq!(Instruction::decode(op), None, "{op:04X}");
        }
    }

    #[test]
    fn display_uses_assembler_syntax() {
        assert_eq!(
            Instruction::decode(0x6A1C).unwrap().to_string(),
            "LD VA, 0x1C"
        );
        assert_eq!(
            Instruction::decode(0xDAB4).unwrap().to_string(),
            "DRW VA, VB, 4"
        );
        assert_eq!(Instruction::decode(0x1208).unwrap().to_string(), "JP 0x208");
        assert_eq!(
            Instruction::decode(0xF355).unwrap().to_string(),
            "LD [I], V3"
        );
    }
}
