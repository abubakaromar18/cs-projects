//! Interpreter quirks.
//!
//! CHIP-8 was never formally specified; later interpreters (CHIP-48,
//! SUPER-CHIP) changed a handful of behaviours and many ROMs depend on one
//! variant or the other. Each difference is a flag so the core stays honest
//! about which behaviour it implements.

/// Behaviour switches. Use [`Quirks::cosmac`] or [`Quirks::modern`] for presets.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Quirks {
    /// `8XY1/2/3` (OR/AND/XOR) reset VF to 0, as on the COSMAC VIP.
    pub vf_reset: bool,
    /// `FX55/FX65` leave I pointing past the last register (I += X + 1).
    pub memory_increment_i: bool,
    /// `8XY6/8XYE` shift VY into VX (original) instead of shifting VX in place.
    pub shift_uses_vy: bool,
    /// `BNNN` jumps to NNN + VX (X = high nibble of NNN) instead of NNN + V0.
    pub jump_with_vx: bool,
    /// Sprites that cross the screen edge wrap around instead of being clipped.
    pub wrap_sprites: bool,
    /// `DXYN` waits for the next 60 Hz vertical blank (at most one draw per frame).
    pub display_wait: bool,
}

impl Quirks {
    /// The original COSMAC VIP interpreter (1977).
    pub const fn cosmac() -> Self {
        Quirks {
            vf_reset: true,
            memory_increment_i: true,
            shift_uses_vy: true,
            jump_with_vx: false,
            wrap_sprites: false,
            display_wait: true,
        }
    }

    /// The behaviour most modern ROMs and emulators assume (CHIP-48/SUPER-CHIP style).
    pub const fn modern() -> Self {
        Quirks {
            vf_reset: false,
            memory_increment_i: false,
            shift_uses_vy: false,
            jump_with_vx: true,
            wrap_sprites: false,
            display_wait: false,
        }
    }

    /// Look up a preset by name (`cosmac`/`vip`, `modern`/`schip`).
    pub fn by_name(name: &str) -> Option<Self> {
        match name.to_ascii_lowercase().as_str() {
            "cosmac" | "vip" | "chip8" => Some(Self::cosmac()),
            "modern" | "schip" | "chip48" => Some(Self::modern()),
            _ => None,
        }
    }
}

impl Default for Quirks {
    fn default() -> Self {
        Self::cosmac()
    }
}
