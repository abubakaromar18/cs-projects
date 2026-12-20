#include "tetris/piece.hpp"

namespace tetris {
namespace {

// Spawn-state shapes, row by row inside each bounding box (y down).
//   I: ....   O: ##   T: .#.   S: .##   Z: ##.   J: #..   L: ..#
//      ####      ##      ###      ##.      .##      ###      ###
//      ....
//      ....
Cells spawnShape(PieceType type) {
    switch (type) {
        case PieceType::I: return {{{0, 1}, {1, 1}, {2, 1}, {3, 1}}};
        case PieceType::O: return {{{0, 0}, {1, 0}, {0, 1}, {1, 1}}};
        case PieceType::T: return {{{1, 0}, {0, 1}, {1, 1}, {2, 1}}};
        case PieceType::S: return {{{1, 0}, {2, 0}, {0, 1}, {1, 1}}};
        case PieceType::Z: return {{{0, 0}, {1, 0}, {1, 1}, {2, 1}}};
        case PieceType::J: return {{{0, 0}, {0, 1}, {1, 1}, {2, 1}}};
        case PieceType::L: return {{{2, 0}, {0, 1}, {1, 1}, {2, 1}}};
    }
    return {};
}

// Rotating an N x N box 90 degrees clockwise (with y pointing down) maps
// (x, y) to (N - 1 - y, x).
Cells rotateBoxCW(const Cells& cells, int n) {
    Cells out{};
    for (std::size_t i = 0; i < cells.size(); ++i) {
        out[i] = Cell{n - 1 - cells[i].y, cells[i].x};
    }
    return out;
}

// All 7 x 4 shapes, computed once from the spawn shapes. Deriving the other
// states by rotation (instead of hand-typing 28 tables) keeps them consistent
// by construction.
using ShapeTable = std::array<std::array<Cells, 4>, kPieceTypeCount>;

ShapeTable buildShapeTable() {
    ShapeTable table{};
    for (std::size_t t = 0; t < table.size(); ++t) {
        const PieceType type = kAllPieceTypes[t];
        auto& states = table[t];
        states[0] = spawnShape(type);
        for (int r = 1; r < 4; ++r) states[r] = rotateBoxCW(states[r - 1], boxSize(type));
    }
    return table;
}

const ShapeTable& shapeTable() {
    static const ShapeTable table = buildShapeTable();
    return table;
}

}  // namespace

int boxSize(PieceType type) {
    switch (type) {
        case PieceType::I: return 4;
        case PieceType::O: return 2;
        default: return 3;
    }
}

const Cells& shapeCells(PieceType type, Rotation rotation) {
    return shapeTable()[static_cast<int>(type)][static_cast<int>(rotation)];
}

char pieceLetter(PieceType type) {
    static constexpr char kLetters[] = {'I', 'O', 'T', 'S', 'Z', 'J', 'L'};
    return kLetters[static_cast<int>(type)];
}

Cells Piece::cells() const {
    Cells out = shapeCells(type, rotation);
    for (Cell& c : out) {
        c.x += x;
        c.y += y;
    }
    return out;
}

}  // namespace tetris
