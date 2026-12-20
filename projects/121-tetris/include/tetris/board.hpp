// The playfield: a 10 x 22 grid (20 visible rows plus 2 hidden rows above
// them where pieces spawn). Row 0 is the top.
#pragma once

#include <array>
#include <cstdint>
#include <optional>

#include "tetris/piece.hpp"

namespace tetris {

class Board {
public:
    static constexpr int kWidth = 10;
    static constexpr int kVisibleHeight = 20;
    static constexpr int kHiddenRows = 2;
    static constexpr int kHeight = kVisibleHeight + kHiddenRows;

    Board() { clear(); }

    void clear();

    static bool inBounds(int x, int y) { return x >= 0 && x < kWidth && y >= 0 && y < kHeight; }

    // Whether a cell blocks movement. Anything outside the grid counts as
    // blocked, so walls and floor need no special cases elsewhere.
    bool blocked(int x, int y) const { return !inBounds(x, y) || grid_[y][x].has_value(); }

    // The piece type that left a block here, if any (used for coloring).
    std::optional<PieceType> at(int x, int y) const;

    // Set or clear a single cell (used by tests and for building scenarios).
    void set(int x, int y, std::optional<PieceType> value);

    // True if every cell of the piece is inside the grid and unoccupied.
    bool fits(const Piece& piece) const;

    // Write the piece's cells into the grid. Precondition: fits(piece).
    void lock(const Piece& piece);

    // Remove every full row, shifting the rows above down. Returns how many
    // rows were removed.
    int clearFullRows();

    bool rowFull(int y) const;
    bool isEmpty() const;

private:
    std::array<std::array<std::optional<PieceType>, kWidth>, kHeight> grid_{};
};

}  // namespace tetris
