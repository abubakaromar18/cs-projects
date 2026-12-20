// Super Rotation System (SRS): the rotation rules used by modern Tetris.
//
// A rotation first tries the plain rotated state in place. If that collides,
// it tries up to four alternative offsets ("wall kicks") from a table that
// depends on the piece family (J/L/S/T/Z share one table, I has its own, O
// never kicks) and on which state transition is being made. The first offset
// that fits wins; if none fit, the rotation fails.
#pragma once

#include <array>
#include <optional>

#include "tetris/board.hpp"
#include "tetris/piece.hpp"

namespace tetris {

inline constexpr int kKickTests = 5;

struct KickOffset {
    int dx;  // +x is right
    int dy;  // +y is UP, as in the published SRS tables (converted when applied)
};

// The five offsets tried for a rotation from `from` to `to` (which must be
// adjacent states). Test 0 is always (0, 0).
const std::array<KickOffset, kKickTests>& kickTable(PieceType type, Rotation from, Rotation to);

struct RotationResult {
    Piece piece;    // the piece after rotating (and kicking)
    int kickIndex;  // which of the five tests succeeded (0 = no kick)
};

// Attempts to rotate `piece` one step. Returns std::nullopt when all five
// tests collide, leaving the caller's piece untouched.
std::optional<RotationResult> tryRotate(const Board& board, const Piece& piece, bool clockwise);

}  // namespace tetris
