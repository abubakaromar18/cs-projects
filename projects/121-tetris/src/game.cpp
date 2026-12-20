#include "tetris/game.hpp"

#include <array>

#include "tetris/srs.hpp"

namespace tetris {

Game::Game(GameConfig config) : config_(config), bag_(config.seed) { reset(); }

void Game::reset() {
    board_.clear();
    bag_ = BagRandomizer(config_.seed);
    held_.reset();
    holdUsed_ = false;
    state_ = GameState::Playing;
    score_ = 0;
    lines_ = 0;
    level_ = levelFor(config_.startLevel, 0);
    combo_ = -1;
    backToBack_ = false;
    lastLock_.reset();
    piecesLocked_ = 0;
    spawn(bag_.next());
}

Piece Game::spawnPiece(PieceType type) {
    // Centered horizontally (left of center for odd widths), in the hidden
    // rows above the visible field.
    const int x = type == PieceType::O ? 4 : 3;
    return Piece{type, Rotation::Spawn, x, 0};
}

void Game::spawn(PieceType type) {
    active_ = spawnPiece(type);
    gravityTimer_ = 0.0;
    lockTimer_ = 0.0;
    lockResets_ = 0;
    lowestRow_ = active_.y;
    lastMoveWasRotation_ = false;
    lastKickIndex_ = 0;
    // "Block out": the new piece overlaps the stack.
    if (!board_.fits(active_)) state_ = GameState::GameOver;
}

void Game::setActiveForTesting(const Piece& piece) {
    active_ = piece;
    lockTimer_ = 0.0;
    lockResets_ = 0;
    lowestRow_ = piece.y;
    lastMoveWasRotation_ = false;
}

std::vector<PieceType> Game::preview() {
    std::vector<PieceType> out;
    out.reserve(config_.previewCount);
    for (int i = 0; i < config_.previewCount; ++i) out.push_back(bag_.peek(i));
    return out;
}

Piece Game::ghost() const {
    Piece p = active_;
    while (board_.fits(p.shifted(0, 1))) p = p.shifted(0, 1);
    return p;
}

// Called after any successful shift or rotation. Implements "move reset" lock
// delay: while grounded, moving restarts the lock timer, but only a limited
// number of times per piece unless it reaches a new lowest row.
void Game::afterSuccessfulMove() {
    if (active_.y > lowestRow_) {
        lowestRow_ = active_.y;
        lockResets_ = 0;
    }
    if (lockResets_ < config_.maxLockResets) {
        lockTimer_ = 0.0;
        ++lockResets_;
    }
}

bool Game::tryShift(int dx, int dy) {
    if (state_ != GameState::Playing) return false;
    const Piece moved = active_.shifted(dx, dy);
    if (!board_.fits(moved)) return false;
    active_ = moved;
    lastMoveWasRotation_ = false;
    afterSuccessfulMove();
    return true;
}

bool Game::moveLeft() { return tryShift(-1, 0); }
bool Game::moveRight() { return tryShift(+1, 0); }

bool Game::softDrop() {
    if (!tryShift(0, 1)) return false;
    score_ += 1;
    gravityTimer_ = 0.0;
    return true;
}

bool Game::applyRotation(bool clockwise) {
    if (state_ != GameState::Playing) return false;
    const auto result = tryRotate(board_, active_, clockwise);
    if (!result) return false;
    active_ = result->piece;
    lastMoveWasRotation_ = true;
    lastKickIndex_ = result->kickIndex;
    afterSuccessfulMove();
    return true;
}

bool Game::rotateCW() { return applyRotation(true); }
bool Game::rotateCCW() { return applyRotation(false); }

int Game::hardDrop() {
    if (state_ != GameState::Playing) return 0;
    const Piece landed = ghost();
    const int rows = landed.y - active_.y;
    if (rows > 0) {
        active_ = landed;
        lastMoveWasRotation_ = false;  // a drop after a twist is not a spin
    }
    score_ += 2 * rows;
    lockActive();
    return rows;
}

bool Game::hold() {
    if (state_ != GameState::Playing || holdUsed_) return false;
    const PieceType current = active_.type;
    if (held_) {
        spawn(*held_);
    } else {
        spawn(bag_.next());
    }
    held_ = current;
    holdUsed_ = true;
    return true;
}

void Game::togglePause() {
    if (state_ == GameState::Playing) {
        state_ = GameState::Paused;
    } else if (state_ == GameState::Paused) {
        state_ = GameState::Playing;
    }
}

// The "3-corner" rule. Look at the four diagonal corners of the T's 3x3 box
// (walls and floor count as filled). With 3+ filled it is a T-spin; it is a
// full T-spin when both corners beside the T's pointing side are filled, or
// when the rotation needed the last (far) kick, otherwise a mini.
TSpin Game::detectTSpin() const {
    if (active_.type != PieceType::T || !lastMoveWasRotation_) return TSpin::None;

    const int x = active_.x;
    const int y = active_.y;
    // Corners in order: top-left, top-right, bottom-right, bottom-left.
    const std::array<bool, 4> filled = {
        board_.blocked(x, y), board_.blocked(x + 2, y),
        board_.blocked(x + 2, y + 2), board_.blocked(x, y + 2)};
    const int count = filled[0] + filled[1] + filled[2] + filled[3];
    if (count < 3) return TSpin::None;

    // The two "front" corners for each facing: Spawn faces up (TL, TR),
    // Right faces right (TR, BR), Two faces down (BR, BL), Left (BL, TL).
    const int r = static_cast<int>(active_.rotation);
    const bool frontA = filled[r];
    const bool frontB = filled[(r + 1) % 4];
    if ((frontA && frontB) || lastKickIndex_ == kKickTests - 1) return TSpin::Full;
    return TSpin::Mini;
}

void Game::lockActive() {
    const TSpin tspin = detectTSpin();

    // "Lock out": the whole piece locked inside the hidden rows.
    bool allHidden = true;
    for (const Cell& c : active_.cells()) {
        if (c.y >= Board::kHiddenRows) allHidden = false;
    }

    board_.lock(active_);
    const int cleared = board_.clearFullRows();
    const ClearKind kind = classifyClear(cleared, tspin);

    combo_ = cleared > 0 ? combo_ + 1 : -1;
    const bool b2b = isDifficult(kind) && backToBack_;
    const int points = scoreFor(kind, level_, b2b, combo_);
    score_ += points;
    if (isDifficult(kind)) {
        backToBack_ = true;
    } else if (breaksBackToBack(kind)) {
        backToBack_ = false;
    }

    lines_ += cleared;
    level_ = levelFor(config_.startLevel, lines_);
    lastLock_ = LockEvent{kind, points, b2b, combo_};
    ++piecesLocked_;

    holdUsed_ = false;
    if (allHidden && cleared == 0) {
        state_ = GameState::GameOver;
        return;
    }
    spawn(bag_.next());
}

void Game::update(double seconds) {
    if (state_ != GameState::Playing) return;

    // Gravity. At high levels several rows can fall in one frame.
    gravityTimer_ += seconds;
    const double perRow = gravitySecondsPerRow(level_);
    while (gravityTimer_ >= perRow) {
        if (!board_.fits(active_.shifted(0, 1))) {
            gravityTimer_ = 0.0;
            break;
        }
        gravityTimer_ -= perRow;
        active_ = active_.shifted(0, 1);
        lastMoveWasRotation_ = false;
        if (active_.y > lowestRow_) {
            lowestRow_ = active_.y;
            lockResets_ = 0;
            lockTimer_ = 0.0;
        }
    }

    // Lock delay only runs while the piece is resting on something.
    if (grounded()) {
        lockTimer_ += seconds;
        if (lockTimer_ >= config_.lockDelaySeconds) lockActive();
    } else {
        lockTimer_ = 0.0;
    }
}

}  // namespace tetris
