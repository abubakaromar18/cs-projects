// Game rules: the active piece, gravity, lock delay, hold, next queue, ghost
// piece, line clears, T-spin detection, scoring and levels.
//
// The Game knows nothing about graphics, keyboards or wall-clock time. The
// frontend calls the input methods and feeds elapsed seconds into update(),
// which makes every rule deterministic and unit-testable.
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "tetris/board.hpp"
#include "tetris/piece.hpp"
#include "tetris/randomizer.hpp"
#include "tetris/scoring.hpp"

namespace tetris {

struct GameConfig {
    std::uint32_t seed = 0;
    int startLevel = 1;
    double lockDelaySeconds = 0.5;
    int maxLockResets = 15;  // "move reset" limit, stops infinite spinning
    int previewCount = 5;
};

enum class GameState { Playing, Paused, GameOver };

// What the most recent lock did, for the HUD ("T-SPIN DOUBLE", "B2B", ...).
struct LockEvent {
    ClearKind kind = ClearKind::None;
    int points = 0;
    bool backToBack = false;
    int combo = -1;
};

class Game {
public:
    explicit Game(GameConfig config = {});

    // Start over with the same configuration (and a fresh piece sequence
    // from the same seed).
    void reset();

    // --- player input. Each returns whether it did anything. ---
    bool moveLeft();
    bool moveRight();
    bool rotateCW();
    bool rotateCCW();
    bool softDrop();  // one row down, 1 point
    int hardDrop();   // drop and lock immediately; returns rows dropped (2 points each)
    bool hold();      // swap with the hold slot, once per piece
    void togglePause();

    // Advance time by `seconds`: applies gravity and lock delay.
    void update(double seconds);

    // --- read-only view for renderers and tests ---
    const Board& board() const { return board_; }
    const Piece& active() const { return active_; }
    Piece ghost() const;  // where the active piece would land
    std::optional<PieceType> held() const { return held_; }
    bool holdAvailable() const { return !holdUsed_; }
    std::vector<PieceType> preview();
    int score() const { return score_; }
    int level() const { return level_; }
    int lines() const { return lines_; }
    GameState state() const { return state_; }
    const std::optional<LockEvent>& lastLock() const { return lastLock_; }
    int piecesLocked() const { return piecesLocked_; }  // changes on every lock
    bool grounded() const { return !board_.fits(active_.shifted(0, 1)); }

    // --- test hooks: build exact scenarios ---
    Board& boardForTesting() { return board_; }
    void setActiveForTesting(const Piece& piece);

    // Spawn position of a piece's bounding box.
    static Piece spawnPiece(PieceType type);

private:
    void spawn(PieceType type);
    bool tryShift(int dx, int dy);
    bool applyRotation(bool clockwise);
    void afterSuccessfulMove();
    void lockActive();
    TSpin detectTSpin() const;

    GameConfig config_;
    Board board_;
    BagRandomizer bag_;
    Piece active_;
    std::optional<PieceType> held_;
    bool holdUsed_ = false;

    GameState state_ = GameState::Playing;
    int score_ = 0;
    int lines_ = 0;
    int level_ = 1;
    int combo_ = -1;
    bool backToBack_ = false;
    std::optional<LockEvent> lastLock_;
    int piecesLocked_ = 0;

    double gravityTimer_ = 0.0;
    double lockTimer_ = 0.0;
    int lockResets_ = 0;
    int lowestRow_ = 0;  // deepest y the current piece has reached

    bool lastMoveWasRotation_ = false;
    int lastKickIndex_ = 0;
};

}  // namespace tetris
