//! The 16-key hexadecimal keypad.
//!
//! The COSMAC VIP keypad is laid out as on the left; the conventional PC
//! mapping uses the 4×4 block of keys on the right:
//!
//! ```text
//!   1 2 3 C        1 2 3 4
//!   4 5 6 D   <-   Q W E R
//!   7 8 9 E        A S D F
//!   A 0 B F        Z X C V
//! ```

use std::time::{Duration, Instant};

/// Keyboard characters in keypad order, row by row.
pub const LAYOUT: [[(char, u8); 4]; 4] = [
    [('1', 0x1), ('2', 0x2), ('3', 0x3), ('4', 0xC)],
    [('q', 0x4), ('w', 0x5), ('e', 0x6), ('r', 0xD)],
    [('a', 0x7), ('s', 0x8), ('d', 0x9), ('f', 0xE)],
    [('z', 0xA), ('x', 0x0), ('c', 0xB), ('v', 0xF)],
];

/// Map a keyboard character (case-insensitive) to a CHIP-8 key.
pub fn key_for_char(c: char) -> Option<u8> {
    let c = c.to_ascii_lowercase();
    LAYOUT
        .iter()
        .flatten()
        .find(|(ch, _)| *ch == c)
        .map(|&(_, k)| k)
}

/// Current up/down state of the 16 keys.
#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct Keypad {
    down: [bool; 16],
}

impl Keypad {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn set(&mut self, key: u8, pressed: bool) {
        self.down[usize::from(key & 0xF)] = pressed;
    }

    pub fn press(&mut self, key: u8) {
        self.set(key, true);
    }

    pub fn release(&mut self, key: u8) {
        self.set(key, false);
    }

    pub fn release_all(&mut self) {
        self.down = [false; 16];
    }

    /// Only the low nibble is significant, as on real hardware.
    pub fn is_down(&self, key: u8) -> bool {
        self.down[usize::from(key & 0xF)]
    }

    /// The lowest-numbered key currently held, if any.
    pub fn first_down(&self) -> Option<u8> {
        (0u8..16).find(|&k| self.is_down(k))
    }
}

/// Terminals report key *presses* (plus auto-repeat) but never releases.
/// `HeldKeys` approximates a key being held by treating it as down until no
/// press has been seen for `hold` — long enough to bridge auto-repeat gaps.
#[derive(Debug, Clone)]
pub struct HeldKeys {
    last_seen: [Option<Instant>; 16],
    hold: Duration,
}

impl HeldKeys {
    pub fn new(hold: Duration) -> Self {
        HeldKeys {
            last_seen: [None; 16],
            hold,
        }
    }

    /// Record a press of `key` at time `now`.
    pub fn press(&mut self, key: u8, now: Instant) {
        self.last_seen[usize::from(key & 0xF)] = Some(now);
    }

    /// Write the inferred state into the emulator's keypad.
    pub fn apply(&self, keypad: &mut Keypad, now: Instant) {
        for (k, seen) in self.last_seen.iter().enumerate() {
            let held = seen.is_some_and(|t| now.saturating_duration_since(t) < self.hold);
            keypad.set(k as u8, held);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn layout_maps_every_key_once() {
        let mut seen = [false; 16];
        for &(c, k) in LAYOUT.iter().flatten() {
            assert_eq!(key_for_char(c), Some(k));
            assert!(!seen[k as usize]);
            seen[k as usize] = true;
        }
        assert!(seen.iter().all(|&s| s));
        assert_eq!(key_for_char('W'), Some(0x5));
        assert_eq!(key_for_char('p'), None);
    }

    #[test]
    fn keypad_state() {
        let mut k = Keypad::new();
        assert_eq!(k.first_down(), None);
        k.press(0xB);
        k.press(0x3);
        assert!(k.is_down(0x1B)); // high nibble ignored
        assert_eq!(k.first_down(), Some(0x3));
        k.release_all();
        assert_eq!(k.first_down(), None);
    }

    #[test]
    fn held_keys_expire() {
        let t0 = Instant::now();
        let mut held = HeldKeys::new(Duration::from_millis(100));
        let mut pad = Keypad::new();
        held.press(0x5, t0);
        held.apply(&mut pad, t0 + Duration::from_millis(50));
        assert!(pad.is_down(0x5));
        held.apply(&mut pad, t0 + Duration::from_millis(150));
        assert!(!pad.is_down(0x5));
    }
}
