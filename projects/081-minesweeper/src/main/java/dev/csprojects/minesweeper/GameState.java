package dev.csprojects.minesweeper;

/** Lifecycle of a single game. */
public enum GameState {
    /** No cell revealed yet; mines have not been placed. */
    READY,
    /** At least one cell revealed, game still in progress. */
    PLAYING,
    /** Every safe cell has been revealed. */
    WON,
    /** A mine was revealed. */
    LOST;

    public boolean isOver() {
        return this == WON || this == LOST;
    }
}
