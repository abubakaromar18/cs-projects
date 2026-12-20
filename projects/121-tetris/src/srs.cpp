#include "tetris/srs.hpp"

namespace tetris {
namespace {

using KickRow = std::array<KickOffset, kKickTests>;

// Index of the transition in the tables below. Order:
//   0->R, R->0, R->2, 2->R, 2->L, L->2, L->0, 0->L
int transitionIndex(Rotation from, Rotation to) {
    const int f = static_cast<int>(from);
    const int t = static_cast<int>(to);
    if (t == (f + 1) % 4) {  // clockwise: 0->R=0, R->2=2, 2->L=4, L->0=6
        return 2 * f;
    }
    // counter-clockwise: R->0=1, 2->R=3, L->2=5, 0->L=7
    return f == 0 ? 7 : 2 * f - 1;
}

// Kick data for J, L, S, T, Z (from the Tetris Guideline; +y is up).
constexpr std::array<KickRow, 8> kJLSTZ = {{
    {{{0, 0}, {-1, 0}, {-1, +1}, {0, -2}, {-1, -2}}},  // 0->R
    {{{0, 0}, {+1, 0}, {+1, -1}, {0, +2}, {+1, +2}}},  // R->0
    {{{0, 0}, {+1, 0}, {+1, -1}, {0, +2}, {+1, +2}}},  // R->2
    {{{0, 0}, {-1, 0}, {-1, +1}, {0, -2}, {-1, -2}}},  // 2->R
    {{{0, 0}, {+1, 0}, {+1, +1}, {0, -2}, {+1, -2}}},  // 2->L
    {{{0, 0}, {-1, 0}, {-1, -1}, {0, +2}, {-1, +2}}},  // L->2
    {{{0, 0}, {-1, 0}, {-1, -1}, {0, +2}, {-1, +2}}},  // L->0
    {{{0, 0}, {+1, 0}, {+1, +1}, {0, -2}, {+1, -2}}},  // 0->L
}};

// Kick data for I.
constexpr std::array<KickRow, 8> kI = {{
    {{{0, 0}, {-2, 0}, {+1, 0}, {-2, -1}, {+1, +2}}},  // 0->R
    {{{0, 0}, {+2, 0}, {-1, 0}, {+2, +1}, {-1, -2}}},  // R->0
    {{{0, 0}, {-1, 0}, {+2, 0}, {-1, +2}, {+2, -1}}},  // R->2
    {{{0, 0}, {+1, 0}, {-2, 0}, {+1, -2}, {-2, +1}}},  // 2->R
    {{{0, 0}, {+2, 0}, {-1, 0}, {+2, +1}, {-1, -2}}},  // 2->L
    {{{0, 0}, {-2, 0}, {+1, 0}, {-2, -1}, {+1, +2}}},  // L->2
    {{{0, 0}, {+1, 0}, {-2, 0}, {+1, -2}, {-2, +1}}},  // L->0
    {{{0, 0}, {-1, 0}, {+2, 0}, {-1, +2}, {+2, -1}}},  // 0->L
}};

// O rotates in place and never kicks.
constexpr KickRow kNoKicks = {{{0, 0}, {0, 0}, {0, 0}, {0, 0}, {0, 0}}};

}  // namespace

const std::array<KickOffset, kKickTests>& kickTable(PieceType type, Rotation from, Rotation to) {
    if (type == PieceType::O) return kNoKicks;
    const int idx = transitionIndex(from, to);
    return type == PieceType::I ? kI[idx] : kJLSTZ[idx];
}

std::optional<RotationResult> tryRotate(const Board& board, const Piece& piece, bool clockwise) {
    const Rotation target = clockwise ? rotatedCW(piece.rotation) : rotatedCCW(piece.rotation);
    const auto& kicks = kickTable(piece.type, piece.rotation, target);
    const int tests = piece.type == PieceType::O ? 1 : kKickTests;

    for (int i = 0; i < tests; ++i) {
        // Table offsets use +y = up; the board uses +y = down.
        Piece candidate{piece.type, target, piece.x + kicks[i].dx, piece.y - kicks[i].dy};
        if (board.fits(candidate)) return RotationResult{candidate, i};
    }
    return std::nullopt;
}

}  // namespace tetris
