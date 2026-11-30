package dev.csprojects.minesweeper;

/**
 * Mutable state of one square. Only {@link Board} mutates cells; everything else
 * sees them through the read-only accessors.
 */
public final class Cell {
    private boolean mine;
    private boolean revealed;
    private boolean flagged;
    private int adjacentMines;

    public boolean isMine() {
        return mine;
    }

    public boolean isRevealed() {
        return revealed;
    }

    public boolean isFlagged() {
        return flagged;
    }

    /** Number of mines in the 8 surrounding cells (0-8). */
    public int adjacentMines() {
        return adjacentMines;
    }

    void setMine(boolean mine) {
        this.mine = mine;
    }

    void setRevealed(boolean revealed) {
        this.revealed = revealed;
    }

    void setFlagged(boolean flagged) {
        this.flagged = flagged;
    }

    void setAdjacentMines(int adjacentMines) {
        this.adjacentMines = adjacentMines;
    }
}
