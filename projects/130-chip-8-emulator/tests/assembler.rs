//! Assembler, disassembler and demo tests.

use chip8::asm::assemble;
use chip8::{demo, disasm, Chip8, Instruction, Quirks};

#[test]
fn labels_resolve_forward_and_backward() {
    let p = assemble("start: JP end\nLD V0, 1\nend: JP start\ndata: DB 1, 2, 3\nafter:").unwrap();
    assert_eq!(p.bytes, [0x12, 0x04, 0x60, 0x01, 0x12, 0x00, 1, 2, 3]);
    assert_eq!(p.labels["data"], 0x206);
    assert_eq!(p.labels["after"], 0x209);
}

#[test]
fn case_comments_and_number_formats() {
    let p = assemble(
        "  ld va, #1c ; comment\n\n; only a comment\nadd v0, -1\nLD I, $2A0\nDW 0xBEEF, 0b1",
    )
    .unwrap();
    assert_eq!(
        p.bytes,
        [0x6A, 0x1C, 0x70, 0xFF, 0xA2, 0xA0, 0xBE, 0xEF, 0x00, 0x01]
    );
}

#[test]
fn shift_without_second_register() {
    assert_eq!(assemble("SHR V3").unwrap().bytes, [0x83, 0x36]);
    assert_eq!(assemble("SHL V3, V4").unwrap().bytes, [0x83, 0x4E]);
}

#[test]
fn errors_name_the_line() {
    let cases = [
        ("CLS\nFOO V1", 2, "unknown mnemonic"),
        ("LD V1", 1, "invalid operands"),
        ("LD V0, 256", 1, "out of range"),
        ("DRW V0, V1, 16", 1, "out of range"),
        ("JP nowhere", 1, "undefined label"),
        ("a: CLS\na: CLS", 2, "duplicate label"),
        ("DT: CLS", 1, "reserved"),
        ("1abc: CLS", 1, "invalid label"),
        ("LD V0, , 1", 1, "empty operand"),
    ];
    for (src, line, needle) in cases {
        let err = assemble(src).unwrap_err();
        assert_eq!(err.line, line, "{src:?}");
        assert!(err.message.contains(needle), "{src:?}: {}", err.message);
    }
}

#[test]
fn every_instruction_round_trips_through_text() {
    for op in 0..=u16::MAX {
        if let Some(ins) = Instruction::decode(op) {
            let text = ins.to_string();
            let bytes = assemble(&text)
                .unwrap_or_else(|e| panic!("{text}: {e}"))
                .bytes;
            assert_eq!(bytes, op.to_be_bytes(), "{text}");
        }
    }
}

#[test]
fn disassembly_reassembles_to_identical_bytes() {
    let rom = demo::rom();
    let source = disasm::source(&rom, 0x200);
    assert_eq!(assemble(&source).unwrap().bytes, rom);
    // Odd length and invalid opcodes become DB directives.
    let odd = [0x51, 0x21, 0x00, 0xE0, 0x42];
    let source = disasm::source(&odd, 0x200);
    assert_eq!(source, "DB 0x51, 0x21\nCLS\nDB 0x42\n");
    assert_eq!(assemble(&source).unwrap().bytes, odd);
}

#[test]
fn listing_format() {
    let listing = disasm::listing(&[0x6A, 0x1C], 0x200);
    assert_eq!(listing, "0x200  6A1C  LD VA, 0x1C\n");
}

#[test]
fn demo_draws_title_and_score() {
    let program = demo::program();
    let mut emu = Chip8::new(Quirks::modern());
    emu.load_rom(&program.bytes).unwrap();
    // Run until the first frame is complete and the game is pacing itself.
    while emu.pc() != program.labels["wait_loop"] {
        emu.step().unwrap();
    }
    // "000" score digits at (1,1), "C8" title, a dot and the 4x4 player box.
    assert!(emu.display.get(1, 1) && emu.display.get(53, 1) && emu.display.get(28, 14));
    assert_eq!(emu.v(8), 0);
}

#[test]
fn demo_player_moves_with_keys_under_both_quirk_sets() {
    for quirks in [Quirks::modern(), Quirks::cosmac()] {
        let mut emu = Chip8::new(quirks);
        emu.load_rom(&demo::rom()).unwrap();
        emu.keypad.press(0x9); // D: right
        emu.keypad.press(0x8); // S: down
        for _ in 0..60 {
            emu.run_frame(11).unwrap();
        }
        assert!(emu.v(0xA) > 28 + 5, "{quirks:?}: x = {}", emu.v(0xA));
        assert!(emu.v(0xB) > 14 + 5, "{quirks:?}: y = {}", emu.v(0xB));
    }
}

#[test]
fn demo_collects_a_dot() {
    // Steer the player straight onto the dot by reading its position from
    // V6/V7 each frame — a tiny "bot" that exercises the scoring code path.
    let mut emu = Chip8::new(Quirks::modern());
    emu.load_rom(&demo::rom()).unwrap();
    for _ in 0..2_000 {
        let (x, y, dx, dy) = (emu.v(0xA), emu.v(0xB), emu.v(6), emu.v(7));
        emu.keypad.release_all();
        if x > dx {
            emu.keypad.press(0x7)
        } else if x + 1 < dx {
            emu.keypad.press(0x9)
        }
        if y > dy {
            emu.keypad.press(0x5)
        } else if y + 1 < dy {
            emu.keypad.press(0x8)
        }
        emu.run_frame(11).unwrap();
        if emu.v(8) >= 3 {
            return;
        }
    }
    panic!("bot failed to collect 3 dots: score {}", emu.v(8));
}
