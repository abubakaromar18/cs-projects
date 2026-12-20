// SRS kicks, the 7-bag randomizer, scoring math and DAS/ARR timing.
#include <array>
#include <set>

#include "test_framework.hpp"
#include "tetris/autorepeat.hpp"
#include "tetris/randomizer.hpp"
#include "tetris/scoring.hpp"
#include "tetris/srs.hpp"

using namespace tetris;

TEST(kick_tables_start_with_no_offset) {
    for (PieceType t : kAllPieceTypes) {
        for (int r = 0; r < 4; ++r) {
            const auto from = static_cast<Rotation>(r);
            CHECK_EQ(kickTable(t, from, rotatedCW(from))[0].dx, 0);
            CHECK_EQ(kickTable(t, from, rotatedCW(from))[0].dy, 0);
        }
    }
}

TEST(kick_tables_are_inverse_between_opposite_rotations) {
    // Rotating a->b with kick k and then b->a with kick -k must undo it, so
    // each reverse-transition row is the negation of the forward one.
    for (PieceType t : {PieceType::I, PieceType::T}) {
        for (int r = 0; r < 4; ++r) {
            const auto a = static_cast<Rotation>(r);
            const auto b = rotatedCW(a);
            const auto& fwd = kickTable(t, a, b);
            const auto& back = kickTable(t, b, a);
            for (int i = 0; i < kKickTests; ++i) {
                CHECK_EQ(fwd[i].dx, -back[i].dx);
                CHECK_EQ(fwd[i].dy, -back[i].dy);
            }
        }
    }
}

TEST(rotation_without_obstacles_uses_kick_zero) {
    Board b;
    auto res = tryRotate(b, Piece{PieceType::T, Rotation::Spawn, 3, 10}, true);
    CHECK(res.has_value());
    CHECK_EQ(res->kickIndex, 0);
    CHECK(res->piece == (Piece{PieceType::T, Rotation::Right, 3, 10}));
}

TEST(i_piece_kicks_off_the_left_wall) {
    Board b;
    // Vertical I hugging the left wall (its column is box column 2).
    const Piece vertical{PieceType::I, Rotation::Right, -2, 10};
    CHECK(b.fits(vertical));
    auto res = tryRotate(b, vertical, true);  // R -> 2
    CHECK(res.has_value());
    // Tests 0 and 1 poke through the wall; test 2 (+2, 0) fits.
    CHECK_EQ(res->kickIndex, 2);
    CHECK(res->piece == (Piece{PieceType::I, Rotation::Two, 0, 10}));
}

TEST(t_piece_kicks_up_off_the_floor) {
    Board b;
    // A flat T on the floor in the left corner. Rotating counter-clockwise
    // (0 -> L) in place would push its stem through the floor; test 1 (+1, 0)
    // still hits the floor, so test 2 (+1, +1) lifts it one row and right one.
    const Piece flat{PieceType::T, Rotation::Spawn, 0, 20};
    CHECK(b.fits(flat));
    auto ccw = tryRotate(b, flat, false);
    CHECK(ccw.has_value());
    CHECK_EQ(ccw->kickIndex, 2);
    CHECK(ccw->piece == (Piece{PieceType::T, Rotation::Left, 1, 19}));
}

TEST(rotation_fails_when_completely_boxed_in) {
    Board b;
    const Piece p{PieceType::T, Rotation::Spawn, 3, 10};
    std::set<std::pair<int, int>> own;
    for (const Cell& c : p.cells()) own.insert({c.x, c.y});
    for (int y = 0; y < Board::kHeight; ++y)
        for (int x = 0; x < Board::kWidth; ++x)
            if (!own.count({x, y})) b.set(x, y, PieceType::Z);
    CHECK(!tryRotate(b, p, true).has_value());
    CHECK(!tryRotate(b, p, false).has_value());
}

TEST(o_piece_rotation_never_moves_it) {
    Board b;
    auto res = tryRotate(b, Piece{PieceType::O, Rotation::Spawn, 4, 5}, true);
    CHECK(res.has_value());
    CHECK_EQ(res->piece.x, 4);
    CHECK_EQ(res->piece.y, 5);
}

TEST(seven_bag_contains_each_piece_once_per_bag) {
    BagRandomizer bag(12345);
    for (int round = 0; round < 50; ++round) {
        std::set<int> seen;
        for (int i = 0; i < kPieceTypeCount; ++i) seen.insert(static_cast<int>(bag.next()));
        CHECK_EQ(seen.size(), std::size_t{7});
    }
}

TEST(seven_bag_is_deterministic_and_peek_matches_next) {
    BagRandomizer a(99), b(99);
    std::array<PieceType, 10> peeked{};
    for (int i = 0; i < 10; ++i) peeked[i] = a.peek(i);
    for (int i = 0; i < 10; ++i) {
        const PieceType n = a.next();
        CHECK(n == peeked[i]);
        CHECK(n == b.next());
    }
}

TEST(seven_bag_bounds_droughts) {
    // With a 7-bag there can be at most 12 non-I pieces between two I pieces.
    BagRandomizer bag(2024);
    int gap = 0, worst = 0;
    for (int i = 0; i < 7000; ++i) {
        if (bag.next() == PieceType::I) {
            worst = std::max(worst, gap);
            gap = 0;
        } else {
            ++gap;
        }
    }
    CHECK(worst <= 12);
}

TEST(guideline_line_clear_points) {
    CHECK_EQ(scoreFor(ClearKind::Single, 1, false, 0), 100);
    CHECK_EQ(scoreFor(ClearKind::Double, 1, false, 0), 300);
    CHECK_EQ(scoreFor(ClearKind::Triple, 1, false, 0), 500);
    CHECK_EQ(scoreFor(ClearKind::Tetris, 1, false, 0), 800);
    CHECK_EQ(scoreFor(ClearKind::Tetris, 3, false, 0), 2400);
    CHECK_EQ(scoreFor(ClearKind::TSpinDouble, 1, false, 0), 1200);
    CHECK_EQ(scoreFor(ClearKind::TSpinZero, 2, false, -1), 800);
}

TEST(back_to_back_and_combo_bonuses) {
    CHECK_EQ(scoreFor(ClearKind::Tetris, 1, true, 0), 1200);
    CHECK_EQ(scoreFor(ClearKind::TSpinDouble, 1, true, 0), 1800);
    CHECK_EQ(scoreFor(ClearKind::Single, 1, true, 0), 100);   // singles never get B2B
    CHECK_EQ(scoreFor(ClearKind::Single, 2, false, 3), 200 + 300);
    CHECK(breaksBackToBack(ClearKind::Double));
    CHECK(!breaksBackToBack(ClearKind::None));
    CHECK(!breaksBackToBack(ClearKind::TSpinZero));
}

TEST(classify_clear_kinds) {
    CHECK(classifyClear(0, TSpin::None) == ClearKind::None);
    CHECK(classifyClear(4, TSpin::None) == ClearKind::Tetris);
    CHECK(classifyClear(2, TSpin::Full) == ClearKind::TSpinDouble);
    CHECK(classifyClear(1, TSpin::Mini) == ClearKind::TSpinMiniSingle);
    CHECK_EQ(linesCleared(ClearKind::TSpinTriple), 3);
    CHECK(clearName(ClearKind::TSpinDouble) == "T-SPIN DOUBLE");
}

TEST(gravity_curve_speeds_up) {
    CHECK_NEAR(gravitySecondsPerRow(1), 1.0, 1e-9);
    CHECK_NEAR(gravitySecondsPerRow(2), 0.793, 1e-9);
    CHECK_NEAR(gravitySecondsPerRow(15), 0.00706, 1e-4);
    for (int l = 1; l < 20; ++l) CHECK(gravitySecondsPerRow(l + 1) < gravitySecondsPerRow(l));
}

TEST(level_advances_every_ten_lines) {
    CHECK_EQ(levelFor(1, 0), 1);
    CHECK_EQ(levelFor(1, 9), 1);
    CHECK_EQ(levelFor(1, 10), 2);
    CHECK_EQ(levelFor(1, 45), 5);
    CHECK_EQ(levelFor(5, 12), 5);  // starting level is a floor
}

TEST(das_then_arr_repeat) {
    AutoRepeat ar(0.1, 0.02);
    CHECK_EQ(ar.update(true, 0.016), 1);   // press: immediate move
    CHECK_EQ(ar.update(true, 0.05), 0);    // charging
    CHECK_EQ(ar.update(true, 0.05), 1);    // DAS reached at 0.1
    CHECK_EQ(ar.update(true, 0.04), 2);    // two ARR periods
    CHECK_EQ(ar.update(false, 0.016), 0);  // release resets
    CHECK_EQ(ar.update(true, 0.016), 1);   // fresh press again
}

TEST(zero_arr_teleports) {
    AutoRepeat ar(0.05, 0.0);
    CHECK_EQ(ar.update(true, 0.01), 1);
    CHECK_EQ(ar.update(true, 0.06), AutoRepeat::kInstant);
}
