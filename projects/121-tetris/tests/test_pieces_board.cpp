#include <set>
#include <utility>

#include "test_framework.hpp"
#include "tetris/board.hpp"
#include "tetris/piece.hpp"
#include "tetris/pixel_font.hpp"

using namespace tetris;

static std::set<std::pair<int, int>> asSet(const Cells& cells) {
    std::set<std::pair<int, int>> s;
    for (const Cell& c : cells) s.insert({c.x, c.y});
    return s;
}

TEST(every_shape_has_four_distinct_cells_inside_its_box) {
    for (PieceType t : kAllPieceTypes) {
        for (int r = 0; r < 4; ++r) {
            const Cells& cells = shapeCells(t, static_cast<Rotation>(r));
            CHECK_EQ(asSet(cells).size(), std::size_t{4});
            for (const Cell& c : cells) {
                CHECK(c.x >= 0 && c.x < boxSize(t));
                CHECK(c.y >= 0 && c.y < boxSize(t));
            }
        }
    }
}

TEST(t_piece_rotation_states_match_srs) {
    // Right state points right: a vertical bar in column 1 with a nub at (2,1).
    CHECK(asSet(shapeCells(PieceType::T, Rotation::Right)) ==
          (std::set<std::pair<int, int>>{{1, 0}, {1, 1}, {2, 1}, {1, 2}}));
    // Two state points down.
    CHECK(asSet(shapeCells(PieceType::T, Rotation::Two)) ==
          (std::set<std::pair<int, int>>{{0, 1}, {1, 1}, {2, 1}, {1, 2}}));
}

TEST(i_piece_rotates_about_the_box_center) {
    // Spawn: row 1. Right: column 2. Two: row 2. Left: column 1.
    CHECK(asSet(shapeCells(PieceType::I, Rotation::Right)) ==
          (std::set<std::pair<int, int>>{{2, 0}, {2, 1}, {2, 2}, {2, 3}}));
    CHECK(asSet(shapeCells(PieceType::I, Rotation::Two)) ==
          (std::set<std::pair<int, int>>{{0, 2}, {1, 2}, {2, 2}, {3, 2}}));
    CHECK(asSet(shapeCells(PieceType::I, Rotation::Left)) ==
          (std::set<std::pair<int, int>>{{1, 0}, {1, 1}, {1, 2}, {1, 3}}));
}

TEST(o_piece_is_rotation_invariant) {
    for (int r = 1; r < 4; ++r) {
        CHECK(asSet(shapeCells(PieceType::O, static_cast<Rotation>(r))) ==
              asSet(shapeCells(PieceType::O, Rotation::Spawn)));
    }
}

TEST(rotation_helpers_wrap_around) {
    CHECK(rotatedCW(Rotation::Left) == Rotation::Spawn);
    CHECK(rotatedCCW(Rotation::Spawn) == Rotation::Left);
    Rotation r = Rotation::Spawn;
    for (int i = 0; i < 4; ++i) r = rotatedCW(r);
    CHECK(r == Rotation::Spawn);
}

TEST(piece_cells_are_offset_by_position) {
    Piece p{PieceType::O, Rotation::Spawn, 4, 10};
    CHECK(asSet(p.cells()) == (std::set<std::pair<int, int>>{{4, 10}, {5, 10}, {4, 11}, {5, 11}}));
}

TEST(board_walls_and_floor_are_blocked) {
    Board b;
    CHECK(b.blocked(-1, 5));
    CHECK(b.blocked(Board::kWidth, 5));
    CHECK(b.blocked(3, Board::kHeight));
    CHECK(!b.blocked(0, 0));
    CHECK(b.fits(Piece{PieceType::O, Rotation::Spawn, 8, 20}));
    CHECK(!b.fits(Piece{PieceType::O, Rotation::Spawn, 9, 20}));
    CHECK(!b.fits(Piece{PieceType::O, Rotation::Spawn, 0, 21}));
}

TEST(board_lock_writes_piece_type) {
    Board b;
    b.lock(Piece{PieceType::S, Rotation::Spawn, 0, 20});
    CHECK(b.at(1, 20) == PieceType::S);
    CHECK(b.at(0, 21) == PieceType::S);
    CHECK(!b.at(0, 20).has_value());
    CHECK(!b.fits(Piece{PieceType::O, Rotation::Spawn, 0, 20}));
}

TEST(clear_full_rows_shifts_everything_above) {
    Board b;
    for (int x = 0; x < Board::kWidth; ++x) {
        b.set(x, 21, PieceType::I);
        b.set(x, 19, PieceType::I);
    }
    b.set(3, 20, PieceType::T);  // partial row between two full rows
    b.set(7, 18, PieceType::Z);  // block above
    CHECK_EQ(b.clearFullRows(), 2);
    CHECK(b.at(3, 21) == PieceType::T);
    CHECK(b.at(7, 20) == PieceType::Z);
    CHECK(!b.rowFull(21));
    int count = 0;
    for (int y = 0; y < Board::kHeight; ++y)
        for (int x = 0; x < Board::kWidth; ++x) count += b.at(x, y).has_value();
    CHECK_EQ(count, 2);
}

TEST(clear_with_no_full_rows_is_a_noop) {
    Board b;
    b.set(0, 21, PieceType::L);
    CHECK_EQ(b.clearFullRows(), 0);
    CHECK(b.at(0, 21) == PieceType::L);
    b.clear();
    CHECK(b.isEmpty());
}

TEST(pixel_font_covers_all_hud_text) {
    for (const char* s : {"SCORE", "LEVEL", "LINES", "BEST", "HOLD", "NEXT", "PAUSED",
                          "GAME OVER", "R TO RESTART", "T-SPIN MINI DOUBLE", "B2B TETRIS",
                          "3 COMBO", "0123456789"}) {
        for (const char* p = s; *p; ++p) CHECK(hasGlyph(*p));
    }
    CHECK(!hasGlyph('@'));
    for (char c = 'A'; c <= 'Z'; ++c) {
        for (const auto& row : glyphFor(c)) CHECK_EQ(row.size(), std::size_t{kGlyphWidth});
    }
}
