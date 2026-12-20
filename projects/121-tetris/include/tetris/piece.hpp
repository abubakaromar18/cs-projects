// Tetromino definitions: the seven piece types, their four rotation states,
// and a positioned Piece value type.
//
// Coordinates are (x, y) with y growing DOWNWARD, matching the board's row
// order. Every piece lives inside a square "bounding box" (4x4 for I, 2x2 for
// O, 3x3 for the rest); a Piece's (x, y) is the box's top-left corner on the
// board. Rotation states are produced by rotating the box itself, which is
// exactly the "true rotation" the Super Rotation System (SRS) is built on.
#pragma once

#include <array>
#include <cstdint>

namespace tetris {

enum class PieceType : std::uint8_t { I = 0, O, T, S, Z, J, L };
inline constexpr int kPieceTypeCount = 7;
inline constexpr std::array<PieceType, kPieceTypeCount> kAllPieceTypes = {
    PieceType::I, PieceType::O, PieceType::T, PieceType::S,
    PieceType::Z, PieceType::J, PieceType::L};

// SRS names the states 0 (spawn), R (one turn clockwise), 2 and L.
enum class Rotation : std::uint8_t { Spawn = 0, Right = 1, Two = 2, Left = 3 };

struct Cell {
    int x;
    int y;
    friend bool operator==(Cell a, Cell b) { return a.x == b.x && a.y == b.y; }
};
using Cells = std::array<Cell, 4>;

constexpr Rotation rotatedCW(Rotation r) {
    return static_cast<Rotation>((static_cast<int>(r) + 1) % 4);
}
constexpr Rotation rotatedCCW(Rotation r) {
    return static_cast<Rotation>((static_cast<int>(r) + 3) % 4);
}

// Side length of the piece's bounding box.
int boxSize(PieceType type);

// The four occupied cells of `type` in `rotation`, relative to the box's
// top-left corner.
const Cells& shapeCells(PieceType type, Rotation rotation);

// One-letter name ("I", "O", ...), handy for logs and tests.
char pieceLetter(PieceType type);

// A piece placed on the board.
struct Piece {
    PieceType type = PieceType::T;
    Rotation rotation = Rotation::Spawn;
    int x = 0;  // board column of the bounding box's left edge
    int y = 0;  // board row of the bounding box's top edge

    // Absolute board cells this piece covers.
    Cells cells() const;

    Piece shifted(int dx, int dy) const { return Piece{type, rotation, x + dx, y + dy}; }

    friend bool operator==(const Piece& a, const Piece& b) {
        return a.type == b.type && a.rotation == b.rotation && a.x == b.x && a.y == b.y;
    }
};

}  // namespace tetris
