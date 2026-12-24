# 130 · CHIP-8 Emulator

A complete CHIP-8 interpreter in Rust with **zero external dependencies**. It
implements all 35 instructions, the 64×32 XOR display, the 16-key keypad and
the 60 Hz timers, with switchable *quirks* for COSMAC VIP versus modern
behaviour. It plays in any terminal (Unicode half-block graphics, keyboard
input), runs headless for testing, and ships with a two-pass **assembler**, a
**disassembler** and a small built-in game written in CHIP-8 assembly, so it
works without downloading a ROM.

```text
$ chip8 headless demo --quirks modern --frames 30 --hold 9
................................................................
.####.####.####......................................####.####..
.#..#.#..#.#..#......................................#....#..#..
.#..#.#..#.#..#......................................#....####..
.#..#.#..#.#..#......................................#....#..#..
.####.####.####......................................####.####..
................................................................
   ... score "000", title "C8", the dot, and the player box ...
after 30 frames (330 instructions): PC=0x278 I=0x2D2 DT=1 ST=0 SP=0 V0=02 ...
```

In the terminal (`chip8 run demo`) the same screen is drawn inside a frame with
`▀ ▄ █` characters, so 64×32 pixels fit in 64×16 cells.

## Features

- **Full instruction set** — every `00E0`…`FX65` opcode, decoded into a typed
  `Instruction` enum, with errors (not panics) for unknown opcodes and
  stack overflow/underflow.
- **Accurate details** — VF written *after* the result (so `ADD VF, Vy` keeps
  the flag), `FX0A` stores the key on *release* like the VIP, sprites clip at
  the screen edge, memory addresses wrap at 4 KiB.
- **Quirks** — `--quirks cosmac` (default) or `--quirks modern` toggle six
  behaviours: VF reset on logic ops, `I` increment on `FX55/65`, shift source
  register, `BNNN` vs `BXNN`, sprite wrapping, and the one-draw-per-frame
  display wait.
- **Terminal front end** — raw mode via `stty`, a background input thread, a
  fixed 60 fps loop running `hz/60` instructions per frame, redraw only when the
  display changes, optional terminal bell for the sound timer, pause.
- **Assembler** — labels (forward references), `DB`/`DW`, decimal/hex/binary
  literals, negative bytes, line-numbered errors.
- **Disassembler** — a linear sweep whose output re-assembles byte-for-byte.
- **Built-in demo** — *DOTS*: steer a box with W/A/S/D and collect dots; the
  score is rendered with the font via BCD (`LD B, Vx`).

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Fetch–decode–execute cycle, program counter, call stack | `cpu.rs` |
| Instruction encoding, bit-field extraction, enum-based decoding | `instruction.rs` |
| Two's-complement arithmetic, carry and borrow flags | `cpu.rs` (`8XY4`, `8XY5`, `8XY7`) |
| Memory-mapped font, BCD conversion | `font.rs`, `FX29`, `FX33` |
| XOR framebuffer and collision detection | `display.rs` |
| Clock domains: CPU speed vs 60 Hz timers, vertical-blank sync | `run_frame`, `tick_timers`, display-wait quirk |
| Two-pass assembly and symbol tables | `asm.rs` |
| Linear-sweep disassembly; code/data ambiguity | `disasm.rs` |
| PRNG (xorshift32) with reproducible seeds | `cpu.rs` |
| RAII for terminal state, non-blocking input via channels | `terminal.rs` |
| Spec ambiguity and compatibility modes | `quirks.rs` |

## Layout

```text
src/
  lib.rs          crate root and module docs
  instruction.rs  Instruction enum, decode / encode / Display
  cpu.rs          Chip8 machine: memory, registers, stack, timers, execution
  display.rs      64×32 framebuffer, sprite XOR, ASCII and half-block rendering
  keypad.rs       keypad state, keyboard layout, held-key inference for terminals
  quirks.rs       COSMAC / modern behaviour presets
  font.rs         hex font glyphs
  asm.rs          two-pass assembler
  disasm.rs       disassembler / listing
  demo.rs         built-in game (assembly source)
  terminal.rs     raw mode + ANSI renderer (binary only)
  main.rs         CLI
tests/
  cpu.rs          per-instruction behaviour and quirks, as tiny assembly programs
  assembler.rs    assembler, round trips, and demo gameplay (incl. a bot that scores)
```

## Build, run, test

Requires a Rust toolchain (stable, 2021 edition).

```bash
cargo build --release
cargo test                     # 48 tests: unit + integration

# Play the built-in game in a terminal (Esc quits, P pauses)
cargo run --release -- run demo
cargo run --release -- run demo --quirks modern --hz 1000 --beep

# Run any .ch8 ROM you have
cargo run --release -- run path/to/game.ch8

# Headless: N frames with keys held, prints the screen and registers
cargo run --release -- headless demo --frames 60 --hold 59

# Assemble and disassemble
cargo run --release -- asm my_game.asm -o my_game.ch8
cargo run --release -- disasm my_game.ch8
```

Keyboard mapping (left: keypad, right: your keyboard):

```text
1 2 3 C        1 2 3 4
4 5 6 D   <-   Q W E R
7 8 9 E        A S D F
A 0 B F        Z X C V
```

Terminals report key presses (with auto-repeat) but not releases, so a key
counts as held for 150 ms after its last press. Games that need precise
key-up timing play better with a GUI front end (see extensions).

## Example: writing a program

```asm
; count.asm - show a counter that increments every second
        LD   V5, 0
loop:   LD   I, digits
        LD   B, V5          ; BCD of V5 -> digits[0..3]
        LD   V2, [I]
        CLS
        LD   F, V1          ; tens
        LD   V3, 28
        LD   V4, 12
        DRW  V3, V4, 5
        LD   F, V2          ; ones
        ADD  V3, 5
        DRW  V3, V4, 5
        LD   V0, 60
        LD   DT, V0
wait:   LD   V0, DT
        SE   V0, 0
        JP   wait
        ADD  V5, 1
        JP   loop
digits: DB 0, 0, 0
```

```text
$ chip8 asm count.asm && chip8 disasm count.ch8 | head -4
0x200  6500  LD V5, 0x00
0x202  A226  LD I, 0x226
0x204  F533  LD B, V5
0x206  F265  LD V2, [I]
```

## Possible extensions

- SUPER-CHIP / XO-CHIP: 128×64 hi-res mode, scrolling, 16-bit `I`, audio patterns.
- A GUI front end (e.g. `minifb` or SDL2) with real key-up events and a square-wave beeper.
- A step debugger: breakpoints, register and memory views, reverse stepping via snapshots.
- Save states (the `Chip8` struct is `Clone`, so this is mostly serialization).
- Recursive-descent disassembly that follows jumps to separate code from data.
- A JIT or cached-decode interpreter and a benchmark against the plain loop.
