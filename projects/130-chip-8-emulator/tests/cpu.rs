//! Instruction-level tests, written as small assembly programs.

use chip8::asm::assemble;
use chip8::font::glyph_address;
use chip8::{Chip8, EmuError, Quirks};

fn machine(src: &str, quirks: Quirks) -> Chip8 {
    let program = assemble(src).unwrap_or_else(|e| panic!("{e}"));
    let mut emu = Chip8::new(quirks);
    emu.load_rom(&program.bytes).unwrap();
    emu
}

/// Step until PC reaches the `done:` label (programs end with `done: JP done`).
fn run_to_done(src: &str, quirks: Quirks) -> Chip8 {
    let done = assemble(src).unwrap().labels["done"];
    let mut emu = machine(src, quirks);
    for _ in 0..10_000 {
        if emu.pc() == done {
            return emu;
        }
        emu.step().unwrap();
    }
    panic!("program never reached done: {emu:?}");
}

fn modern(src: &str) -> Chip8 {
    run_to_done(src, Quirks::modern())
}

#[test]
fn load_and_add_immediate_wraps_without_flag() {
    let emu = modern("LD V1, 250\nADD V1, 10\nLD VF, 7\nADD VF, 0\ndone: JP done");
    assert_eq!(emu.v(1), 4);
    assert_eq!(emu.v(0xF), 7, "7XNN must not touch VF");
}

#[test]
fn add_sets_carry() {
    let emu = modern(
        "LD V0, 200\nLD V1, 100\nADD V0, V1\nLD V2, VF\nLD V3, 1\nADD V3, V3\ndone: JP done",
    );
    assert_eq!(emu.v(0), 44);
    assert_eq!(emu.v(2), 1);
    assert_eq!(emu.v(0xF), 0);
}

#[test]
fn sub_and_subn_set_not_borrow() {
    let emu = modern(
        "LD V0, 10\nLD V1, 3\nSUB V0, V1\nLD V2, VF\n\
         LD V3, 3\nLD V4, 10\nSUB V3, V4\nLD V5, VF\n\
         LD V6, 3\nLD V7, 10\nSUBN V6, V7\nLD V8, VF\n\
         done: JP done",
    );
    assert_eq!((emu.v(0), emu.v(2)), (7, 1));
    assert_eq!((emu.v(3), emu.v(5)), (249, 0));
    assert_eq!((emu.v(6), emu.v(8)), (7, 1));
}

#[test]
fn flag_wins_when_vf_is_the_destination() {
    let emu = modern("LD VF, 200\nLD V1, 100\nADD VF, V1\ndone: JP done");
    assert_eq!(emu.v(0xF), 1);
}

#[test]
fn logic_ops_and_vf_reset_quirk() {
    let src = "LD V0, 0b1100\nLD V1, 0b1010\nLD V2, V0\nOR V2, V1\nLD V3, V0\nAND V3, V1\nLD V4, V0\nLD VF, 9\nXOR V4, V1\ndone: JP done";
    let emu = modern(src);
    assert_eq!((emu.v(2), emu.v(3), emu.v(4)), (0b1110, 0b1000, 0b0110));
    assert_eq!(emu.v(0xF), 9);
    let emu = run_to_done(
        src,
        Quirks {
            display_wait: false,
            ..Quirks::cosmac()
        },
    );
    assert_eq!(emu.v(0xF), 0, "COSMAC resets VF after logic ops");
}

#[test]
fn shift_quirk() {
    let src = "LD V0, 0x01\nLD V1, 0x80\nSHR V0, V1\nLD V2, VF\nLD V3, 0x81\nLD V4, 0x02\nSHL V3, V4\ndone: JP done";
    let m = modern(src);
    assert_eq!((m.v(0), m.v(2)), (0x00, 1), "modern shifts VX in place");
    assert_eq!((m.v(3), m.v(0xF)), (0x02, 1));
    let c = run_to_done(
        src,
        Quirks {
            display_wait: false,
            ..Quirks::cosmac()
        },
    );
    assert_eq!((c.v(0), c.v(2)), (0x40, 0), "COSMAC shifts VY into VX");
    assert_eq!((c.v(3), c.v(0xF)), (0x04, 0));
}

#[test]
fn skips() {
    let emu = modern(
        "LD V0, 5\nLD V1, 5\nLD V9, 0\n\
         SE V0, 5\nADD V9, 1\n\
         SNE V0, 5\nADD V9, 2\n\
         SE V0, V1\nADD V9, 4\n\
         SNE V0, V1\nADD V9, 8\n\
         done: JP done",
    );
    // skipped +1 and +4, executed +2 and +8
    assert_eq!(emu.v(9), 10);
}

#[test]
fn call_and_return() {
    let emu = modern("CALL sub\nLD V1, 2\ndone: JP done\nsub: LD V0, 1\nRET");
    assert_eq!((emu.v(0), emu.v(1)), (1, 2));
    assert!(emu.stack().is_empty());
}

#[test]
fn stack_overflow_and_underflow_are_errors() {
    let mut emu = machine("loop: CALL loop", Quirks::modern());
    let err = (0..17).map(|_| emu.step()).find_map(Result::err).unwrap();
    assert_eq!(err, EmuError::StackOverflow { pc: 0x200 });
    assert_eq!(emu.stack().len(), 16);

    let mut emu = machine("RET", Quirks::modern());
    assert_eq!(emu.step(), Err(EmuError::StackUnderflow { pc: 0x200 }));
}

#[test]
fn unknown_opcode_is_reported() {
    let mut emu = machine("DW 0x5121", Quirks::modern());
    assert_eq!(
        emu.step(),
        Err(EmuError::UnknownOpcode {
            pc: 0x200,
            opcode: 0x5121
        })
    );
}

#[test]
fn rom_too_large() {
    let mut emu = Chip8::new(Quirks::modern());
    assert_eq!(emu.load_rom(&[0; 4000]), Err(EmuError::RomTooLarge(4000)));
}

#[test]
fn jump_with_offset_quirk() {
    // BNNN: modern jumps to NNN + VX (X = 2 here), COSMAC to NNN + V0.
    let src = "LD V0, 4\nLD V2, 8\nJP V0, 0x200\n";
    let mut m = machine(src, Quirks::modern());
    (0..3).for_each(|_| m.step().unwrap());
    assert_eq!(m.pc(), 0x208);
    let mut c = machine(src, Quirks::cosmac());
    (0..3).for_each(|_| c.step().unwrap());
    assert_eq!(c.pc(), 0x204);
}

#[test]
fn bcd_and_register_store_load() {
    let emu = modern(
        "LD V5, 254\nLD I, buf\nLD B, V5\nLD V2, [I]\n\
         LD V0, 0xAA\nLD V1, 0xBB\nLD I, buf2\nLD [I], V1\n\
         done: JP done\nbuf: DB 0,0,0\nbuf2: DB 0,0",
    );
    assert_eq!(&emu.registers()[0..3], &[0xAA, 0xBB, 4]);
    // I still points at buf2 (modern quirks); buf sits just before it.
    let i = emu.i() as usize;
    assert_eq!(&emu.memory()[i..i + 2], &[0xAA, 0xBB]);
    assert_eq!(&emu.memory()[i - 3..i], &[2, 5, 4]);
}

#[test]
fn memory_increment_quirk() {
    let src = "LD I, 0x300\nLD V3, [I]\ndone: JP done";
    assert_eq!(modern(src).i(), 0x300);
    let c = run_to_done(src, Quirks::cosmac());
    assert_eq!(c.i(), 0x304);
}

#[test]
fn add_i_and_font_address() {
    let emu = modern("LD V0, 0xB\nLD F, V0\nLD V1, 3\nADD I, V1\ndone: JP done");
    assert_eq!(emu.i(), glyph_address(0xB) + 3);
}

#[test]
fn drawing_sets_collision_flag() {
    let emu = modern(
        "LD V0, 10\nLD V1, 5\nLD I, box\nDRW V0, V1, 2\nLD V2, VF\nDRW V0, V1, 2\nLD V3, VF\ndone: JP done\nbox: DB 0xFF, 0x81",
    );
    assert_eq!((emu.v(2), emu.v(3)), (0, 1));
    assert_eq!(emu.display.lit_count(), 0);
}

#[test]
fn font_glyphs_render() {
    let emu = modern("LD V0, 0\nLD F, V0\nLD V1, 0\nDRW V1, V1, 5\ndone: JP done");
    assert_eq!(emu.display.lit_count(), 14); // the "0" glyph
    assert!(emu.display.get(0, 0) && !emu.display.get(1, 1));
}

#[test]
fn display_wait_quirk_limits_draws_to_one_per_frame() {
    let mut emu = machine(
        "LD I, 0x050\nDRW V0, V0, 1\nDRW V0, V0, 1\ndone: JP done",
        Quirks::cosmac(),
    );
    for _ in 0..20 {
        emu.step().unwrap();
    }
    assert_eq!(emu.pc(), 0x204, "second DRW must wait for vblank");
    emu.tick_timers();
    emu.step().unwrap();
    assert_eq!(emu.pc(), 0x206);
}

#[test]
fn key_skips() {
    let src = "LD V0, 0xA\nLD V9, 0\nSKP V0\nADD V9, 1\nSKNP V0\nADD V9, 2\ndone: JP done";
    assert_eq!(modern(src).v(9), 1);
    let mut emu = machine(src, Quirks::modern());
    emu.keypad.press(0xA);
    (0..6).for_each(|_| emu.step().unwrap());
    assert_eq!(emu.v(9), 2);
}

#[test]
fn wait_for_key_blocks_until_release() {
    let mut emu = machine("LD V3, K\ndone: JP done", Quirks::modern());
    for _ in 0..5 {
        emu.step().unwrap();
    }
    assert_eq!(emu.pc(), 0x200, "blocks with no key");
    emu.keypad.press(0x7);
    emu.step().unwrap();
    emu.step().unwrap();
    assert_eq!(emu.pc(), 0x200, "still blocked while held");
    emu.keypad.release(0x7);
    emu.step().unwrap();
    assert_eq!((emu.pc(), emu.v(3)), (0x202, 7));
}

#[test]
fn timers_count_down_at_60hz() {
    let mut emu = machine(
        "LD V0, 3\nLD DT, V0\nLD ST, V0\nloop: LD V1, DT\nJP loop",
        Quirks::modern(),
    );
    (0..3).for_each(|_| emu.step().unwrap());
    assert!(emu.sound_active());
    emu.tick_timers();
    emu.tick_timers();
    emu.step().unwrap();
    assert_eq!(emu.v(1), 1);
    emu.tick_timers();
    emu.tick_timers(); // saturates at zero
    assert_eq!((emu.delay_timer(), emu.sound_timer()), (0, 0));
    assert!(!emu.sound_active());
}

#[test]
fn random_respects_mask_and_seed() {
    let src = "RND V0, 0x0F\nRND V1, 0x0F\nRND V2, 0x0F\nRND V3, 0x0F\ndone: JP done";
    let a = run_to_done(src, Quirks::modern());
    let b = run_to_done(src, Quirks::modern());
    assert_eq!(a.registers(), b.registers(), "same seed, same sequence");
    assert!(a.registers()[..4].iter().all(|&r| r <= 0x0F));
    let values: std::collections::HashSet<u8> = a.registers()[..4].iter().copied().collect();
    assert!(values.len() > 1);
}

#[test]
fn run_frame_executes_cycles_then_ticks() {
    let mut emu = machine("LD V0, 5\nLD DT, V0\nloop: JP loop", Quirks::modern());
    emu.run_frame(10).unwrap();
    assert_eq!(emu.cycles(), 10);
    assert_eq!(emu.delay_timer(), 4);
}
