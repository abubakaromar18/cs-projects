#include "tetris/board.hpp"

#include <cassert>

namespace tetris {

void Board::clear() {
    for (auto& row : grid_) row.fill(std::nullopt);
}

std::optional<PieceType> Board::at(int x, int y) const {
    if (!inBounds(x, y)) return std::nullopt;
    return grid_[y][x];
}

void Board::set(int x, int y, std::optional<PieceType> value) {
    if (inBounds(x, y)) grid_[y][x] = value;
}

bool Board::fits(const Piece& piece) const {
    for (const Cell& c : piece.cells()) {
        if (blocked(c.x, c.y)) return false;
    }
    return true;
}

void Board::lock(const Piece& piece) {
    assert(fits(piece));
    for (const Cell& c : piece.cells()) grid_[c.y][c.x] = piece.type;
}

bool Board::rowFull(int y) const {
    for (const auto& cell : grid_[y]) {
        if (!cell) return false;
    }
    return true;
}

bool Board::isEmpty() const {
    for (const auto& row : grid_) {
        for (const auto& cell : row) {
            if (cell) return false;
        }
    }
    return true;
}

// Single bottom-up pass: `write` is the next row to fill. Non-full rows are
// copied down to `write`; full rows are skipped. O(width * height).
int Board::clearFullRows() {
    int write = kHeight - 1;
    int cleared = 0;
    for (int read = kHeight - 1; read >= 0; --read) {
        if (rowFull(read)) {
            ++cleared;
            continue;
        }
        if (write != read) grid_[write] = grid_[read];
        --write;
    }
    for (; write >= 0; --write) grid_[write].fill(std::nullopt);
    return cleared;
}

}  // namespace tetris
