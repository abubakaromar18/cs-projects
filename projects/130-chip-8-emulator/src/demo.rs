//! A tiny built-in game, written in CHIP-8 assembly and assembled at start-up,
//! so the emulator is playable without downloading any ROM.
//!
//! Move the box with W/A/S/D (keypad 5/7/8/9) and collect the dots. The score
//! is drawn with the built-in font using BCD conversion (`LD B, Vx`).

use crate::asm::{assemble, Program};

pub const SOURCE: &str = r#"
; ---------------------------------------------------------------
;  DOTS - collect the dots.  W/A/S/D = keypad 5/7/8/9
;  Registers:  VA,VB player x,y   V6,V7 dot x,y   V8 score
; ---------------------------------------------------------------
start:
        CLS
        LD   V0, 0xC          ; title "C8" in the top-right corner
        LD   F, V0
        LD   V1, 53
        LD   V2, 1
        DRW  V1, V2, 5
        LD   V0, 8
        LD   F, V0
        LD   V1, 58
        DRW  V1, V2, 5

        LD   VA, 28           ; player starts mid-screen
        LD   VB, 14
        LD   V8, 0
        CALL draw_score
        CALL new_dot
        CALL draw_dot
        LD   I, player
        DRW  VA, VB, 4

loop:
        LD   VC, VA           ; VC,VD = proposed new position
        LD   VD, VB
        LD   V0, 5            ; W: up
        SKNP V0
        ADD  VD, -1
        LD   V0, 8            ; S: down
        SKNP V0
        ADD  VD, 1
        LD   V0, 7            ; A: left
        SKNP V0
        ADD  VC, -1
        LD   V0, 9            ; D: right
        SKNP V0
        ADD  VC, 1
        LD   V1, 0x3F         ; wrap around the screen
        AND  VC, V1
        LD   V1, 0x1F
        AND  VD, V1

        LD   I, player
        DRW  VA, VB, 4        ; erase at the old position (XOR)
        DRW  VC, VD, 4        ; draw at the new one; VF = collision
        LD   VA, VC
        LD   VB, VD
        SE   VF, 1
        JP   wait
        CALL check_hit        ; collided with *something*; was it the dot?
        SE   V0, 1
        JP   wait

        LD   I, player        ; collected: redraw everything cleanly
        DRW  VA, VB, 4
        CALL draw_dot         ; erase the old dot
        CALL draw_score       ; erase the old score
        ADD  V8, 1
        CALL draw_score
        CALL new_dot
        CALL draw_dot
        LD   I, player
        DRW  VA, VB, 4
        LD   V0, 4            ; short beep
        LD   ST, V0

wait:                         ; pace the game with the delay timer
        LD   V0, 2
        LD   DT, V0
wait_loop:
        LD   V0, DT
        SE   V0, 0
        JP   wait_loop
        JP   loop

; V0 = 1 when the dot (V6,V7) lies inside the 4x4 box at (VA,VB).
check_hit:
        LD   V0, V6
        SUB  V0, VA           ; dx = dot.x - x, VF = 0 on borrow
        SE   VF, 1
        JP   miss
        LD   V1, 0xFC         ; dx >= 4 ?
        AND  V0, V1
        SE   V0, 0
        JP   miss
        LD   V0, V7
        SUB  V0, VB
        SE   VF, 1
        JP   miss
        LD   V1, 0xFC
        AND  V0, V1
        SE   V0, 0
        JP   miss
        LD   V0, 1
        RET
miss:
        LD   V0, 0
        RET

; Random dot position below the score line.
new_dot:
        RND  V6, 0x3F
        RND  V7, 0x0F
        ADD  V7, 10
        RET

draw_dot:
        LD   I, dot
        DRW  V6, V7, 1
        RET

; Draw V8 as three decimal digits at (1,1). Drawing twice erases.
draw_score:
        LD   I, bcd
        LD   B, V8
        LD   V2, [I]          ; V0..V2 = hundreds, tens, ones
        LD   V3, 1
        LD   V4, 1
        LD   F, V0
        DRW  V3, V4, 5
        ADD  V3, 5
        LD   F, V1
        DRW  V3, V4, 5
        ADD  V3, 5
        LD   F, V2
        DRW  V3, V4, 5
        RET

player: DB 0xF0, 0x90, 0x90, 0xF0
dot:    DB 0x80
bcd:    DB 0, 0, 0
"#;

/// Assemble the demo. The source is fixed, so failure is a bug.
pub fn program() -> Program {
    assemble(SOURCE).expect("built-in demo must assemble")
}

/// The demo as raw ROM bytes.
pub fn rom() -> Vec<u8> {
    program().bytes
}
