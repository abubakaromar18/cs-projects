//! The CHIP-8 virtual machine.
//!
//! ```text
//!   Memory   4 KiB; programs load at 0x200, the font lives at 0x050
//!   V0–VF    sixteen 8-bit registers (VF doubles as the flag register)
//!   I        16-bit address register
//!   PC       program counter
//!   Stack    16 return addresses
//!   DT, ST   delay and sound timers, decremented at 60 Hz
//! ```
//!
//! The CPU is clocked by the caller: [`Chip8::step`] runs one instruction and
//! [`Chip8::tick_timers`] should be called 60 times per second. A typical
//! front end calls [`Chip8::run_frame`] once per 60 Hz frame.

use std::fmt;

use crate::display::Display;
use crate::font::{glyph_address, FONT, FONT_START};
use crate::instruction::Instruction;
use crate::keypad::Keypad;
use crate::quirks::Quirks;

pub const MEMORY_SIZE: usize = 4096;
pub const PROGRAM_START: u16 = 0x200;
pub const MAX_ROM_SIZE: usize = MEMORY_SIZE - PROGRAM_START as usize;
pub const STACK_DEPTH: usize = 16;
const ADDR_MASK: u16 = 0x0FFF;
const VF: usize = 0xF;

/// Ways execution can fail. A real VIP would just crash; we stop cleanly.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum EmuError {
    RomTooLarge(usize),
    UnknownOpcode { pc: u16, opcode: u16 },
    StackOverflow { pc: u16 },
    StackUnderflow { pc: u16 },
}

impl fmt::Display for EmuError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            EmuError::RomTooLarge(n) => {
                write!(f, "ROM is {n} bytes; at most {MAX_ROM_SIZE} fit in memory")
            }
            EmuError::UnknownOpcode { pc, opcode } => {
                write!(f, "unknown opcode {opcode:04X} at {pc:#05X}")
            }
            EmuError::StackOverflow { pc } => {
                write!(
                    f,
                    "stack overflow (more than {STACK_DEPTH} nested CALLs) at {pc:#05X}"
                )
            }
            EmuError::StackUnderflow { pc } => write!(f, "RET with an empty stack at {pc:#05X}"),
        }
    }
}

impl std::error::Error for EmuError {}

/// The complete machine state.
#[derive(Clone)]
pub struct Chip8 {
    memory: [u8; MEMORY_SIZE],
    v: [u8; 16],
    i: u16,
    pc: u16,
    stack: Vec<u16>,
    delay_timer: u8,
    sound_timer: u8,
    /// The framebuffer; front ends read it to render.
    pub display: Display,
    /// The keypad; front ends write it from keyboard input.
    pub keypad: Keypad,
    quirks: Quirks,
    rng_state: u32,
    /// For `FX0A`: the key we saw go down and are now waiting to be released.
    key_wait: Option<u8>,
    /// For the display-wait quirk: set at each 60 Hz tick, consumed by `DXYN`.
    vblank: bool,
    cycles: u64,
}

impl Chip8 {
    /// A fresh machine with the font loaded and PC at 0x200.
    pub fn new(quirks: Quirks) -> Self {
        Self::with_seed(quirks, 0x1234_5678)
    }

    /// Like [`Chip8::new`] with an explicit seed for `CXNN`, for reproducible runs.
    pub fn with_seed(quirks: Quirks, seed: u32) -> Self {
        let mut memory = [0u8; MEMORY_SIZE];
        let font_start = usize::from(FONT_START);
        memory[font_start..font_start + FONT.len()].copy_from_slice(&FONT);
        Chip8 {
            memory,
            v: [0; 16],
            i: 0,
            pc: PROGRAM_START,
            stack: Vec::with_capacity(STACK_DEPTH),
            delay_timer: 0,
            sound_timer: 0,
            display: Display::new(),
            keypad: Keypad::new(),
            quirks,
            rng_state: seed.max(1), // xorshift must never be seeded with 0
            key_wait: None,
            vblank: true,
            cycles: 0,
        }
    }

    /// Copy a program into memory at 0x200.
    pub fn load_rom(&mut self, rom: &[u8]) -> Result<(), EmuError> {
        if rom.len() > MAX_ROM_SIZE {
            return Err(EmuError::RomTooLarge(rom.len()));
        }
        let start = usize::from(PROGRAM_START);
        self.memory[start..start + rom.len()].copy_from_slice(rom);
        Ok(())
    }

    // ---- read-only accessors -------------------------------------------------

    pub fn v(&self, reg: u8) -> u8 {
        self.v[usize::from(reg & 0xF)]
    }
    pub fn registers(&self) -> &[u8; 16] {
        &self.v
    }
    pub fn i(&self) -> u16 {
        self.i
    }
    pub fn pc(&self) -> u16 {
        self.pc
    }
    pub fn stack(&self) -> &[u16] {
        &self.stack
    }
    pub fn delay_timer(&self) -> u8 {
        self.delay_timer
    }
    pub fn sound_timer(&self) -> u8 {
        self.sound_timer
    }
    pub fn memory(&self) -> &[u8; MEMORY_SIZE] {
        &self.memory
    }
    pub fn quirks(&self) -> Quirks {
        self.quirks
    }
    /// Instructions executed so far.
    pub fn cycles(&self) -> u64 {
        self.cycles
    }
    /// The buzzer sounds while the sound timer is non-zero.
    pub fn sound_active(&self) -> bool {
        self.sound_timer > 0
    }
    /// The instruction at PC, if it decodes (useful for debuggers).
    pub fn current_instruction(&self) -> Option<Instruction> {
        Instruction::decode(self.fetch(self.pc))
    }

    // ---- clocking ------------------------------------------------------------

    /// The 60 Hz tick: decrement timers and signal vertical blank.
    pub fn tick_timers(&mut self) {
        self.delay_timer = self.delay_timer.saturating_sub(1);
        self.sound_timer = self.sound_timer.saturating_sub(1);
        self.vblank = true;
    }

    /// Run `cycles` instructions, then one timer tick. At the common speed of
    /// ~700 instructions per second that is about 11–12 cycles per frame.
    pub fn run_frame(&mut self, cycles: u32) -> Result<(), EmuError> {
        for _ in 0..cycles {
            self.step()?;
        }
        self.tick_timers();
        Ok(())
    }

    /// Fetch, decode and execute one instruction.
    pub fn step(&mut self) -> Result<(), EmuError> {
        let pc = self.pc;
        let opcode = self.fetch(pc);
        let ins = Instruction::decode(opcode).ok_or(EmuError::UnknownOpcode { pc, opcode })?;
        self.pc = pc.wrapping_add(2) & ADDR_MASK;
        self.cycles += 1;
        self.execute(ins, pc)
    }

    // ---- internals -----------------------------------------------------------

    fn fetch(&self, addr: u16) -> u16 {
        u16::from_be_bytes([self.read(addr), self.read(addr.wrapping_add(1))])
    }

    /// Memory accesses wrap at 4 KiB rather than panicking on bad pointers.
    fn read(&self, addr: u16) -> u8 {
        self.memory[usize::from(addr & ADDR_MASK)]
    }

    fn write(&mut self, addr: u16, value: u8) {
        self.memory[usize::from(addr & ADDR_MASK)] = value;
    }

    fn skip_if(&mut self, condition: bool) {
        if condition {
            self.pc = self.pc.wrapping_add(2) & ADDR_MASK;
        }
    }

    /// xorshift32 — tiny, fast and good enough for games.
    fn next_random(&mut self) -> u8 {
        let mut s = self.rng_state;
        s ^= s << 13;
        s ^= s >> 17;
        s ^= s << 5;
        self.rng_state = s;
        (s >> 24) as u8
    }

    /// Execute `ins`, which was fetched from `pc` (PC already points past it).
    /// Blocking instructions re-execute by resetting PC to `pc`.
    fn execute(&mut self, ins: Instruction, pc: u16) -> Result<(), EmuError> {
        use Instruction::*;
        let q = self.quirks;
        let r = usize::from;

        match ins {
            Sys(_) => {} // machine-code routines don't exist here
            Cls => self.display.clear(),
            Ret => self.pc = self.stack.pop().ok_or(EmuError::StackUnderflow { pc })?,
            Jp(addr) => self.pc = addr,
            Call(addr) => {
                if self.stack.len() >= STACK_DEPTH {
                    return Err(EmuError::StackOverflow { pc });
                }
                self.stack.push(self.pc);
                self.pc = addr;
            }
            SeImm(x, nn) => self.skip_if(self.v[r(x)] == nn),
            SneImm(x, nn) => self.skip_if(self.v[r(x)] != nn),
            SeReg(x, y) => self.skip_if(self.v[r(x)] == self.v[r(y)]),
            SneReg(x, y) => self.skip_if(self.v[r(x)] != self.v[r(y)]),
            LdImm(x, nn) => self.v[r(x)] = nn,
            AddImm(x, nn) => self.v[r(x)] = self.v[r(x)].wrapping_add(nn),
            LdReg(x, y) => self.v[r(x)] = self.v[r(y)],
            Or(x, y) | And(x, y) | Xor(x, y) => {
                let (a, b) = (self.v[r(x)], self.v[r(y)]);
                self.v[r(x)] = match ins {
                    Or(..) => a | b,
                    And(..) => a & b,
                    _ => a ^ b,
                };
                if q.vf_reset {
                    self.v[VF] = 0;
                }
            }
            // For the flag-setting ALU ops the result is written first and VF
            // last, so when X is F the flag wins (matches original hardware).
            AddReg(x, y) => {
                let (sum, carry) = self.v[r(x)].overflowing_add(self.v[r(y)]);
                self.v[r(x)] = sum;
                self.v[VF] = u8::from(carry);
            }
            Sub(x, y) => {
                let (diff, borrow) = self.v[r(x)].overflowing_sub(self.v[r(y)]);
                self.v[r(x)] = diff;
                self.v[VF] = u8::from(!borrow);
            }
            Subn(x, y) => {
                let (diff, borrow) = self.v[r(y)].overflowing_sub(self.v[r(x)]);
                self.v[r(x)] = diff;
                self.v[VF] = u8::from(!borrow);
            }
            Shr(x, y) => {
                let src = if q.shift_uses_vy {
                    self.v[r(y)]
                } else {
                    self.v[r(x)]
                };
                self.v[r(x)] = src >> 1;
                self.v[VF] = src & 1;
            }
            Shl(x, y) => {
                let src = if q.shift_uses_vy {
                    self.v[r(y)]
                } else {
                    self.v[r(x)]
                };
                self.v[r(x)] = src << 1;
                self.v[VF] = src >> 7;
            }
            LdI(addr) => self.i = addr,
            JpV0(addr) => {
                let reg = if q.jump_with_vx {
                    usize::from((addr >> 8) & 0xF)
                } else {
                    0
                };
                self.pc = addr.wrapping_add(u16::from(self.v[reg])) & ADDR_MASK;
            }
            Rnd(x, nn) => self.v[r(x)] = self.next_random() & nn,
            Drw(x, y, n) => {
                if q.display_wait {
                    if !self.vblank {
                        self.pc = pc; // wait for the next 60 Hz tick
                        return Ok(());
                    }
                    self.vblank = false;
                }
                let sprite: Vec<u8> = (0..u16::from(n))
                    .map(|row| self.read(self.i.wrapping_add(row)))
                    .collect();
                let hit =
                    self.display
                        .draw_sprite(self.v[r(x)], self.v[r(y)], &sprite, q.wrap_sprites);
                self.v[VF] = u8::from(hit);
            }
            Skp(x) => self.skip_if(self.keypad.is_down(self.v[r(x)])),
            Sknp(x) => self.skip_if(!self.keypad.is_down(self.v[r(x)])),
            LdVxDt(x) => self.v[r(x)] = self.delay_timer,
            LdVxK(x) => match self.key_wait {
                // The original VIP stores the key on *release*.
                Some(key) if !self.keypad.is_down(key) => {
                    self.v[r(x)] = key;
                    self.key_wait = None;
                }
                Some(_) => self.pc = pc,
                None => {
                    self.key_wait = self.keypad.first_down();
                    self.pc = pc;
                }
            },
            LdDtVx(x) => self.delay_timer = self.v[r(x)],
            LdStVx(x) => self.sound_timer = self.v[r(x)],
            AddI(x) => self.i = self.i.wrapping_add(u16::from(self.v[r(x)])),
            LdF(x) => self.i = glyph_address(self.v[r(x)]),
            LdB(x) => {
                let value = self.v[r(x)];
                self.write(self.i, value / 100);
                self.write(self.i.wrapping_add(1), value / 10 % 10);
                self.write(self.i.wrapping_add(2), value % 10);
            }
            StoreRegs(x) => {
                for reg in 0..=x {
                    self.write(self.i.wrapping_add(u16::from(reg)), self.v[r(reg)]);
                }
                if q.memory_increment_i {
                    self.i = self.i.wrapping_add(u16::from(x) + 1);
                }
            }
            LoadRegs(x) => {
                for reg in 0..=x {
                    self.v[r(reg)] = self.read(self.i.wrapping_add(u16::from(reg)));
                }
                if q.memory_increment_i {
                    self.i = self.i.wrapping_add(u16::from(x) + 1);
                }
            }
        }
        Ok(())
    }
}

impl fmt::Debug for Chip8 {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "PC={:#05X} I={:#05X} DT={} ST={} SP={}",
            self.pc,
            self.i,
            self.delay_timer,
            self.sound_timer,
            self.stack.len()
        )?;
        for (n, value) in self.v.iter().enumerate() {
            write!(f, " V{n:X}={value:02X}")?;
        }
        Ok(())
    }
}
