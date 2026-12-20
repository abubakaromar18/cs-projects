// Guideline-style scoring and speed curve, as pure functions so they can be
// tested on their own.
#pragma once

#include <string_view>

namespace tetris {

enum class ClearKind {
    None,          // piece locked, no lines, no T-spin
    Single,
    Double,
    Triple,
    Tetris,
    TSpinMini,     // mini T-spin, no lines
    TSpinMiniSingle,
    TSpinMiniDouble,
    TSpinZero,     // full T-spin, no lines
    TSpinSingle,
    TSpinDouble,
    TSpinTriple,
};

enum class TSpin { None, Mini, Full };

// Classify a lock from the number of cleared lines and T-spin status.
ClearKind classifyClear(int lines, TSpin tspin);

// Points before the level multiplier and back-to-back bonus.
int basePoints(ClearKind kind);

// "Difficult" clears (Tetris and any T-spin that clears lines) build a
// back-to-back chain; consecutive difficult clears earn a 1.5x bonus.
bool isDifficult(ClearKind kind);

// Whether this lock breaks a back-to-back chain (a plain single/double/triple
// does; locks without line clears do not).
bool breaksBackToBack(ClearKind kind);

int linesCleared(ClearKind kind);

std::string_view clearName(ClearKind kind);

// Full score for one lock.
//   combo: number of consecutive line-clearing locks before this one (0 for
//          the first clear in a row), or -1 if this lock cleared nothing.
int scoreFor(ClearKind kind, int level, bool backToBack, int combo);

// Guideline gravity: seconds for a piece to fall one row at `level`.
//   (0.8 - (level - 1) * 0.007) ^ (level - 1)
double gravitySecondsPerRow(int level);

// Level reached after `totalLines`, starting from `startLevel` (10 lines per
// level).
int levelFor(int startLevel, int totalLines);

}  // namespace tetris
