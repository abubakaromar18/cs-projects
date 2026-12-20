#include "tetris/scoring.hpp"

#include <algorithm>
#include <cmath>

namespace tetris {

ClearKind classifyClear(int lines, TSpin tspin) {
    switch (tspin) {
        case TSpin::Full:
            switch (lines) {
                case 0: return ClearKind::TSpinZero;
                case 1: return ClearKind::TSpinSingle;
                case 2: return ClearKind::TSpinDouble;
                default: return ClearKind::TSpinTriple;
            }
        case TSpin::Mini:
            switch (lines) {
                case 0: return ClearKind::TSpinMini;
                case 1: return ClearKind::TSpinMiniSingle;
                default: return ClearKind::TSpinMiniDouble;
            }
        case TSpin::None:
            break;
    }
    switch (lines) {
        case 0: return ClearKind::None;
        case 1: return ClearKind::Single;
        case 2: return ClearKind::Double;
        case 3: return ClearKind::Triple;
        default: return ClearKind::Tetris;
    }
}

int basePoints(ClearKind kind) {
    switch (kind) {
        case ClearKind::None: return 0;
        case ClearKind::Single: return 100;
        case ClearKind::Double: return 300;
        case ClearKind::Triple: return 500;
        case ClearKind::Tetris: return 800;
        case ClearKind::TSpinMini: return 100;
        case ClearKind::TSpinMiniSingle: return 200;
        case ClearKind::TSpinMiniDouble: return 400;
        case ClearKind::TSpinZero: return 400;
        case ClearKind::TSpinSingle: return 800;
        case ClearKind::TSpinDouble: return 1200;
        case ClearKind::TSpinTriple: return 1600;
    }
    return 0;
}

int linesCleared(ClearKind kind) {
    switch (kind) {
        case ClearKind::Single:
        case ClearKind::TSpinSingle:
        case ClearKind::TSpinMiniSingle: return 1;
        case ClearKind::Double:
        case ClearKind::TSpinDouble:
        case ClearKind::TSpinMiniDouble: return 2;
        case ClearKind::Triple:
        case ClearKind::TSpinTriple: return 3;
        case ClearKind::Tetris: return 4;
        default: return 0;
    }
}

bool isDifficult(ClearKind kind) {
    switch (kind) {
        case ClearKind::Tetris:
        case ClearKind::TSpinMiniSingle:
        case ClearKind::TSpinMiniDouble:
        case ClearKind::TSpinSingle:
        case ClearKind::TSpinDouble:
        case ClearKind::TSpinTriple: return true;
        default: return false;
    }
}

bool breaksBackToBack(ClearKind kind) {
    return linesCleared(kind) > 0 && !isDifficult(kind);
}

std::string_view clearName(ClearKind kind) {
    switch (kind) {
        case ClearKind::None: return "";
        case ClearKind::Single: return "SINGLE";
        case ClearKind::Double: return "DOUBLE";
        case ClearKind::Triple: return "TRIPLE";
        case ClearKind::Tetris: return "TETRIS";
        case ClearKind::TSpinMini: return "T-SPIN MINI";
        case ClearKind::TSpinMiniSingle: return "T-SPIN MINI SINGLE";
        case ClearKind::TSpinMiniDouble: return "T-SPIN MINI DOUBLE";
        case ClearKind::TSpinZero: return "T-SPIN";
        case ClearKind::TSpinSingle: return "T-SPIN SINGLE";
        case ClearKind::TSpinDouble: return "T-SPIN DOUBLE";
        case ClearKind::TSpinTriple: return "T-SPIN TRIPLE";
    }
    return "";
}

int scoreFor(ClearKind kind, int level, bool backToBack, int combo) {
    int points = basePoints(kind) * level;
    if (backToBack && isDifficult(kind)) points = points * 3 / 2;
    if (combo > 0 && linesCleared(kind) > 0) points += 50 * combo * level;
    return points;
}

double gravitySecondsPerRow(int level) {
    const int l = std::clamp(level, 1, 20);  // the curve flattens out past 20
    return std::pow(0.8 - (l - 1) * 0.007, l - 1);
}

int levelFor(int startLevel, int totalLines) {
    return std::max(startLevel, totalLines / 10 + 1);
}

}  // namespace tetris
