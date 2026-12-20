// End-to-end rules through the Game API: drops, hold, ghost, gravity, lock
// delay, line clears, T-spins, back-to-back, game over.
#include "test_framework.hpp"
#include "tetris/game.hpp"

using namespace tetris;

namespace {

GameConfig cfg(std::uint32_t seed = 1) {
    GameConfig c;
    c.seed = seed;
    return c;
}

// Fill rows [top, bottom] except column `gap`.
void fillRowsExcept(Board& b, int top, int bottom, int gap) {
    for (int y = top; y <= bottom; ++y)
        for (int x = 0; x < Board::kWidth; ++x)
            if (x != gap) b.set(x, y, PieceType::Z);
}

// A vertical I whose cells are in column `col`.
Piece verticalI(int col, int y = 2) { return Piece{PieceType::I, Rotation::Right, col - 2, y}; }

}  // namespace

TEST(new_game_spawns_in_hidden_rows) {
    Game g(cfg());
    CHECK(g.state() == GameState::Playing);
    CHECK_EQ(g.active().y, 0);
    for (const Cell& c : g.active().cells()) CHECK(c.y < Board::kHiddenRows);
    CHECK_EQ(g.score(), 0);
    CHECK_EQ(g.level(), 1);
    CHECK_EQ(g.preview().size(), std::size_t{5});
}

TEST(same_seed_same_sequence) {
    Game a(cfg(42)), b(cfg(42));
    CHECK(a.active().type == b.active().type);
    CHECK(a.preview() == b.preview());
}

TEST(ghost_lands_on_the_floor) {
    Game g(cfg());
    g.setActiveForTesting(Game::spawnPiece(PieceType::T));
    const Piece ghost = g.ghost();
    int lowest = 0;
    for (const Cell& c : ghost.cells()) lowest = std::max(lowest, c.y);
    CHECK_EQ(lowest, Board::kHeight - 1);
    CHECK_EQ(ghost.x, g.active().x);
}

TEST(hard_drop_scores_two_per_row_and_locks) {
    Game g(cfg());
    g.setActiveForTesting(Game::spawnPiece(PieceType::T));
    const int rows = g.hardDrop();
    CHECK_EQ(rows, 20);
    CHECK_EQ(g.score(), 40);
    CHECK_EQ(g.piecesLocked(), 1);
    CHECK(g.board().at(4, 21) == PieceType::T);
    CHECK_EQ(g.active().y, 0);  // next piece spawned
}

TEST(soft_drop_scores_one_per_row) {
    Game g(cfg());
    const int y = g.active().y;
    CHECK(g.softDrop());
    CHECK(g.softDrop());
    CHECK_EQ(g.active().y, y + 2);
    CHECK_EQ(g.score(), 2);
}

TEST(walls_stop_horizontal_movement) {
    Game g(cfg());
    g.setActiveForTesting(Game::spawnPiece(PieceType::O));
    int moves = 0;
    while (g.moveLeft()) ++moves;
    CHECK_EQ(moves, 4);
    CHECK_EQ(g.active().x, 0);
    moves = 0;
    while (g.moveRight()) ++moves;
    CHECK_EQ(moves, 8);
}

TEST(hold_swaps_once_per_piece) {
    Game g(cfg(7));
    const PieceType first = g.active().type;
    const PieceType second = g.preview()[0];
    CHECK(g.hold());
    CHECK(g.held() == first);
    CHECK(g.active().type == second);
    CHECK(!g.holdAvailable());
    CHECK(!g.hold());          // only once until the piece locks
    g.hardDrop();
    CHECK(g.holdAvailable());
    CHECK(g.hold());
    CHECK(g.active().type == first);  // held piece comes back in spawn state
    CHECK_EQ(g.active().y, 0);
    CHECK(g.active().rotation == Rotation::Spawn);
}

TEST(gravity_moves_one_row_per_second_at_level_one) {
    Game g(cfg());
    g.update(0.5);
    CHECK_EQ(g.active().y, 0);
    g.update(0.6);
    CHECK_EQ(g.active().y, 1);
    g.update(2.0);
    CHECK_EQ(g.active().y, 3);
}

TEST(higher_levels_fall_faster) {
    GameConfig c = cfg();
    c.startLevel = 10;
    Game g(c);
    g.update(0.5);
    CHECK(g.active().y >= 4);  // level 10: ~0.1 s per row
}

TEST(lock_delay_waits_half_a_second) {
    Game g(cfg());
    g.setActiveForTesting(Piece{PieceType::O, Rotation::Spawn, 0, 20});
    CHECK(g.grounded());
    g.update(0.3);
    CHECK_EQ(g.piecesLocked(), 0);
    g.update(0.25);
    CHECK_EQ(g.piecesLocked(), 1);
}

TEST(moving_on_the_ground_resets_lock_delay) {
    Game g(cfg());
    g.setActiveForTesting(Piece{PieceType::O, Rotation::Spawn, 0, 20});
    g.update(0.4);
    CHECK(g.moveRight());
    g.update(0.4);
    CHECK_EQ(g.piecesLocked(), 0);
    g.update(0.15);
    CHECK_EQ(g.piecesLocked(), 1);
}

TEST(lock_resets_are_limited) {
    GameConfig c = cfg();
    c.maxLockResets = 2;
    Game g(c);
    g.setActiveForTesting(Piece{PieceType::O, Rotation::Spawn, 0, 20});
    g.update(0.4);
    g.moveRight();  // reset 1
    g.update(0.4);
    g.moveLeft();   // reset 2
    g.update(0.4);
    g.moveRight();  // limit reached: no reset
    g.update(0.15);
    CHECK_EQ(g.piecesLocked(), 1);
}

TEST(pause_freezes_the_game) {
    Game g(cfg());
    g.togglePause();
    CHECK(g.state() == GameState::Paused);
    g.update(10.0);
    CHECK_EQ(g.active().y, 0);
    CHECK(!g.moveLeft());
    CHECK_EQ(g.hardDrop(), 0);
    g.togglePause();
    CHECK(g.state() == GameState::Playing);
}

TEST(single_line_clear) {
    Game g(cfg());
    fillRowsExcept(g.boardForTesting(), 21, 21, 9);
    g.setActiveForTesting(verticalI(9));
    g.hardDrop();
    CHECK_EQ(g.lines(), 1);
    CHECK(g.lastLock()->kind == ClearKind::Single);
    CHECK_EQ(g.lastLock()->points, 100);
    // The three I cells above the cleared row drop down by one.
    CHECK(g.board().at(9, 21) == PieceType::I);
    CHECK(!g.board().at(9, 18).has_value());
}

TEST(back_to_back_tetris_with_combo) {
    Game g(cfg());
    fillRowsExcept(g.boardForTesting(), 18, 21, 9);
    g.setActiveForTesting(verticalI(9));
    g.hardDrop();
    CHECK(g.lastLock()->kind == ClearKind::Tetris);
    CHECK_EQ(g.lastLock()->points, 800);
    CHECK(!g.lastLock()->backToBack);
    CHECK(g.board().isEmpty());

    fillRowsExcept(g.boardForTesting(), 18, 21, 9);
    g.setActiveForTesting(verticalI(9));
    g.hardDrop();
    CHECK(g.lastLock()->backToBack);
    CHECK_EQ(g.lastLock()->combo, 1);
    CHECK_EQ(g.lastLock()->points, 1200 + 50);  // 1.5x B2B + 1-combo bonus
    CHECK_EQ(g.lines(), 8);
}

TEST(non_clearing_lock_breaks_combo) {
    Game g(cfg());
    fillRowsExcept(g.boardForTesting(), 21, 21, 9);
    g.setActiveForTesting(verticalI(9));
    g.hardDrop();
    CHECK_EQ(g.lastLock()->combo, 0);
    g.setActiveForTesting(Piece{PieceType::O, Rotation::Spawn, 0, 2});
    g.hardDrop();
    CHECK_EQ(g.lastLock()->combo, -1);
    CHECK(g.lastLock()->kind == ClearKind::None);
}

TEST(level_up_after_ten_lines) {
    Game g(cfg());
    for (int i = 0; i < 10; ++i) {
        g.boardForTesting().clear();
        fillRowsExcept(g.boardForTesting(), 21, 21, 9);
        g.setActiveForTesting(verticalI(9));
        g.hardDrop();
    }
    CHECK_EQ(g.lines(), 10);
    CHECK_EQ(g.level(), 2);
}

// Classic T-spin double slot:
//   row 19: . . . X . . . . . .   (overhang at x = 3)
//   row 20: X X X . . . X X X X
//   row 21: X X X X . X X X X X
static void buildTsdSlot(Board& b, bool overhang) {
    fillRowsExcept(b, 20, 20, -1);
    for (int x = 3; x <= 5; ++x) b.set(x, 20, std::nullopt);
    fillRowsExcept(b, 21, 21, 4);
    if (overhang) b.set(3, 19, PieceType::L);
}

TEST(t_spin_double_is_detected_and_scored) {
    Game g(cfg());
    buildTsdSlot(g.boardForTesting(), true);
    // T pointing right sits in the slot; rotating clockwise points it down
    // into the hole, with three corners filled.
    g.setActiveForTesting(Piece{PieceType::T, Rotation::Right, 3, 19});
    CHECK(g.rotateCW());
    CHECK(g.active().rotation == Rotation::Two);
    g.hardDrop();
    CHECK(g.lastLock()->kind == ClearKind::TSpinDouble);
    CHECK_EQ(g.lastLock()->points, 1200);
    CHECK_EQ(g.lines(), 2);
}

TEST(same_shape_without_corners_is_a_plain_double) {
    Game g(cfg());
    buildTsdSlot(g.boardForTesting(), false);  // only two corners filled
    g.setActiveForTesting(Piece{PieceType::T, Rotation::Right, 3, 19});
    CHECK(g.rotateCW());
    g.hardDrop();
    CHECK(g.lastLock()->kind == ClearKind::Double);
    CHECK_EQ(g.lastLock()->points, 300);
}

TEST(t_placed_without_rotating_is_not_a_spin) {
    Game g(cfg());
    buildTsdSlot(g.boardForTesting(), true);
    g.setActiveForTesting(Piece{PieceType::T, Rotation::Two, 3, 19});
    g.hardDrop();
    CHECK(g.lastLock()->kind == ClearKind::Double);
}

TEST(t_spin_mini_when_a_front_corner_is_open) {
    Game g(cfg());
    Board& b = g.boardForTesting();
    // Corners of the box at (0,19): TL(0,19) BL(0,21) BR(2,21) filled; TR open.
    b.set(0, 19, PieceType::J);
    b.set(0, 21, PieceType::J);
    b.set(2, 21, PieceType::J);
    g.setActiveForTesting(Piece{PieceType::T, Rotation::Spawn, 0, 19});
    CHECK(g.rotateCW());  // -> Right, pointing at the open TR/BR side
    CHECK(g.active() == (Piece{PieceType::T, Rotation::Right, 0, 19}));
    g.hardDrop();
    CHECK(g.lastLock()->kind == ClearKind::TSpinMini);
    CHECK_EQ(g.lastLock()->points, 100);
}

TEST(t_spin_double_then_tetris_is_back_to_back) {
    Game g(cfg());
    buildTsdSlot(g.boardForTesting(), true);
    g.setActiveForTesting(Piece{PieceType::T, Rotation::Right, 3, 19});
    g.rotateCW();
    g.hardDrop();
    g.boardForTesting().clear();
    fillRowsExcept(g.boardForTesting(), 18, 21, 0);
    g.setActiveForTesting(verticalI(0));
    g.hardDrop();
    CHECK(g.lastLock()->kind == ClearKind::Tetris);
    CHECK(g.lastLock()->backToBack);
}

TEST(blocked_spawn_ends_the_game) {
    Game g(cfg());
    g.boardForTesting().set(4, 1, PieceType::Z);  // every spawn shape uses (4,1)
    g.setActiveForTesting(Piece{PieceType::O, Rotation::Spawn, 0, 20});
    g.hardDrop();
    CHECK(g.state() == GameState::GameOver);
    CHECK(!g.moveLeft());
    g.update(1.0);
    CHECK(g.state() == GameState::GameOver);
}

TEST(locking_entirely_above_the_field_ends_the_game) {
    Game g(cfg());
    Board& b = g.boardForTesting();
    // Columns 0-1 stacked to the top of the visible field (no full rows).
    for (int y = Board::kHiddenRows; y < Board::kHeight; ++y) {
        b.set(0, y, PieceType::Z);
        b.set(1, y, PieceType::Z);
    }
    g.setActiveForTesting(Piece{PieceType::O, Rotation::Spawn, 0, 0});
    g.hardDrop();
    CHECK(g.state() == GameState::GameOver);
}

TEST(reset_starts_a_fresh_identical_game) {
    Game g(cfg(5));
    const PieceType first = g.active().type;
    g.hardDrop();
    g.hardDrop();
    g.reset();
    CHECK_EQ(g.score(), 0);
    CHECK(g.board().isEmpty());
    CHECK(g.active().type == first);
}
