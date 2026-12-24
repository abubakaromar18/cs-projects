//! `chip8` command-line front end.

mod terminal;

use std::error::Error;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::thread;
use std::time::{Duration, Instant};

use chip8::cpu::PROGRAM_START;
use chip8::keypad::{key_for_char, HeldKeys};
use chip8::{asm, demo, disasm, Chip8, Quirks};

const USAGE: &str = "\
chip8 — CHIP-8 emulator, assembler and disassembler

USAGE:
    chip8 run      <ROM|demo> [--hz N] [--quirks cosmac|modern] [--beep]
    chip8 headless <ROM|demo> [--frames N] [--hold KEYS] [--hz N] [--quirks Q]
    chip8 asm      <SOURCE.asm> [-o OUT.ch8]
    chip8 disasm   <ROM|demo>

    ROM may be the word `demo` to use the built-in game.
    --hz      instructions per second (default 700)
    --quirks  interpreter behaviour preset (default cosmac)
    --hold    hex keypad keys held down for the whole headless run, e.g. 59
";

struct Options {
    hz: u32,
    quirks: Quirks,
    beep: bool,
    frames: u32,
    hold: Vec<u8>,
    output: Option<PathBuf>,
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match run(&args) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("error: {e}");
            ExitCode::FAILURE
        }
    }
}

fn run(args: &[String]) -> Result<(), Box<dyn Error>> {
    let (Some(command), Some(target)) = (args.first(), args.get(1)) else {
        print!("{USAGE}");
        return Ok(());
    };
    let opts = parse_options(&args[2..])?;
    match command.as_str() {
        "run" => run_interactive(&load_rom(target)?, &opts),
        "headless" => run_headless(&load_rom(target)?, &opts),
        "asm" => assemble_file(Path::new(target), &opts),
        "disasm" => {
            print!("{}", disasm::listing(&load_rom(target)?, PROGRAM_START));
            Ok(())
        }
        _ => Err(format!("unknown command '{command}'\n\n{USAGE}").into()),
    }
}

fn parse_options(args: &[String]) -> Result<Options, Box<dyn Error>> {
    let mut opts = Options {
        hz: 700,
        quirks: Quirks::cosmac(),
        beep: false,
        frames: 120,
        hold: Vec::new(),
        output: None,
    };
    let mut it = args.iter();
    while let Some(flag) = it.next() {
        let mut value = || it.next().ok_or_else(|| format!("{flag} needs a value"));
        match flag.as_str() {
            "--hz" => opts.hz = value()?.parse()?,
            "--frames" => opts.frames = value()?.parse()?,
            "--quirks" => {
                let name = value()?;
                opts.quirks = Quirks::by_name(name)
                    .ok_or_else(|| format!("unknown quirks preset '{name}'"))?;
            }
            "--hold" => {
                opts.hold = value()?
                    .chars()
                    .map(|c| {
                        c.to_digit(16)
                            .map(|d| d as u8)
                            .ok_or_else(|| format!("'{c}' is not a hex key"))
                    })
                    .collect::<Result<_, _>>()?;
            }
            "-o" | "--output" => opts.output = Some(PathBuf::from(value()?)),
            "--beep" => opts.beep = true,
            other => return Err(format!("unknown option '{other}'").into()),
        }
    }
    if opts.hz < 60 {
        return Err("--hz must be at least 60".into());
    }
    Ok(opts)
}

fn load_rom(target: &str) -> Result<Vec<u8>, Box<dyn Error>> {
    if target == "demo" {
        return Ok(demo::rom());
    }
    fs::read(target).map_err(|e| format!("cannot read {target}: {e}").into())
}

fn assemble_file(path: &Path, opts: &Options) -> Result<(), Box<dyn Error>> {
    let source = fs::read_to_string(path)?;
    let program = asm::assemble(&source).map_err(|e| format!("{}: {e}", path.display()))?;
    let out = opts
        .output
        .clone()
        .unwrap_or_else(|| path.with_extension("ch8"));
    fs::write(&out, &program.bytes)?;
    println!(
        "wrote {} bytes to {} ({} labels)",
        program.bytes.len(),
        out.display(),
        program.labels.len()
    );
    Ok(())
}

/// Run a fixed number of frames without a terminal and print the final screen.
fn run_headless(rom: &[u8], opts: &Options) -> Result<(), Box<dyn Error>> {
    let mut emu = Chip8::new(opts.quirks);
    emu.load_rom(rom)?;
    for &k in &opts.hold {
        emu.keypad.press(k);
    }
    let per_frame = opts.hz / 60;
    for _ in 0..opts.frames {
        emu.run_frame(per_frame)?;
    }
    print!("{}", emu.display.render_ascii('#', '.'));
    println!(
        "after {} frames ({} instructions): {emu:?}",
        opts.frames,
        emu.cycles()
    );
    Ok(())
}

/// The interactive loop: 60 frames per second, each running hz/60 instructions.
fn run_interactive(rom: &[u8], opts: &Options) -> Result<(), Box<dyn Error>> {
    let mut emu = Chip8::new(opts.quirks);
    emu.load_rom(rom)?;

    let _raw = terminal::RawMode::enable()?;
    let input = terminal::spawn_input_thread();
    let mut held = HeldKeys::new(Duration::from_millis(150));
    let frame_time = Duration::from_micros(16_667);
    let per_frame = opts.hz / 60;
    let mut paused = false;
    let mut was_beeping = false;
    let mut force_redraw = true;
    let mut next_frame = Instant::now();
    let mut stdout = io::stdout();

    loop {
        let now = Instant::now();
        while let Ok(byte) = input.try_recv() {
            match byte {
                0x1B | 0x03 => return Ok(()), // Esc or Ctrl-C
                b'p' | b'P' => {
                    paused = !paused;
                    force_redraw = true;
                }
                b => {
                    if let Some(key) = key_for_char(b as char) {
                        held.press(key, now);
                    }
                }
            }
        }
        held.apply(&mut emu.keypad, now);

        if !paused {
            emu.run_frame(per_frame)?;
        }
        if emu.display.take_dirty() || force_redraw || emu.sound_active() != was_beeping {
            let status = if paused {
                "PAUSED"
            } else if emu.sound_active() {
                "BEEP"
            } else {
                ""
            };
            let mut frame = terminal::frame(&emu, status);
            if opts.beep && emu.sound_active() && !was_beeping {
                frame.push('\x07');
            }
            stdout.write_all(frame.as_bytes())?;
            stdout.flush()?;
            force_redraw = false;
        }
        was_beeping = emu.sound_active();

        next_frame += frame_time;
        let now = Instant::now();
        if next_frame > now {
            thread::sleep(next_frame - now);
        } else {
            next_frame = now; // fell behind (slow terminal); don't try to catch up
        }
    }
}
