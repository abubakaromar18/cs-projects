package dev.csprojects.minesweeper;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Random;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class BoardTest {

    @Test
    void adjacencyCountsAreComputedFromLayout() {
        Board b = Board.fromLayout(
                "*..",
                "...",
                "..*");
        assertEquals(1, b.cell(0, 1).adjacentMines());
        assertEquals(2, b.cell(1, 1).adjacentMines());
        assertEquals(0, b.cell(2, 0).adjacentMines());
        assertEquals(2, b.mineCount());
    }

    @Test
    void floodFillOpensZeroRegionAndStopsAtNumbers() {
        Board b = Board.fromLayout(
                ".....",
                ".....",
                "...**",
                "...*.");
        int opened = b.reveal(0, 0);
        assertEquals(String.join("\n",
                ".....",
                "..122",
                "..2##",
                "..2##") + "\n", TextRenderer.grid(b));
        assertEquals(16, opened);
        assertEquals(GameState.PLAYING, b.state());
    }

    @Test
    void revealingANumberOpensOnlyThatCell() {
        Board b = Board.fromLayout("*..", "...", "...");
        assertEquals(1, b.reveal(0, 1));
        assertFalse(b.cell(0, 2).isRevealed());
    }

    @Test
    void floodFillHandlesHugeEmptyBoardWithoutStackOverflow() {
        String empty = ".".repeat(99);
        String[] rows = new String[99];
        java.util.Arrays.fill(rows, empty);
        rows[98] = ".".repeat(98) + "*";
        Board b = Board.fromLayout(rows);
        assertEquals(99 * 99 - 1, b.reveal(0, 0));
        assertEquals(GameState.WON, b.state());
    }

    @Test
    void hittingAMineLosesAndRevealsAllMines() {
        Board b = Board.fromLayout("*.*", "...", "...");
        b.toggleFlag(0, 2);
        b.reveal(0, 0);
        assertEquals(GameState.LOST, b.state());
        assertTrue(b.isExploded(0, 0));
        assertEquals('X', TextRenderer.symbol(b, 0, 0));
        assertEquals('F', TextRenderer.symbol(b, 0, 2)); // correct flag stays a flag
        assertEquals(0, b.reveal(2, 2), "no moves after game over");
    }

    @Test
    void revealingAllSafeCellsWinsAndAutoFlagsMines() {
        Board b = Board.fromLayout("*.", "..");
        b.reveal(0, 1);
        b.reveal(1, 0);
        assertEquals(GameState.PLAYING, b.state());
        b.reveal(1, 1);
        assertEquals(GameState.WON, b.state());
        assertTrue(b.cell(0, 0).isFlagged());
        assertEquals(0, b.minesRemaining());
    }

    @Test
    void flaggedCellsCannotBeRevealedAndCounterTracksFlags() {
        Board b = Board.fromLayout("*..", "...", "...");
        assertTrue(b.toggleFlag(2, 2));
        assertEquals(0, b.minesRemaining());
        assertEquals(0, b.reveal(2, 2));
        assertTrue(b.toggleFlag(1, 1));
        assertEquals(-1, b.minesRemaining(), "over-flagging shows a negative counter");
        assertFalse(b.toggleFlag(2, 2));
        assertEquals(0, b.minesRemaining());
    }

    @Test
    void revealedCellsCannotBeFlagged() {
        Board b = Board.fromLayout("*..", "...", "...");
        b.reveal(0, 1); // a "1": opens just this cell, game continues
        assertFalse(b.toggleFlag(0, 1));
        assertEquals(0, b.flagCount());
    }

    @Test
    void chordRevealsNeighboursWhenFlagsMatch() {
        Board b = Board.fromLayout(
                "*..",
                "...",
                "...");
        b.reveal(1, 1); // shows "1"
        assertEquals(0, b.chord(1, 1), "no chord without enough flags");
        b.toggleFlag(0, 0);
        assertTrue(b.chord(1, 1) > 0);
        assertEquals(GameState.WON, b.state());
    }

    @Test
    void chordWithWrongFlagDetonates() {
        Board b = Board.fromLayout(
                "*..",
                "...",
                "...");
        b.reveal(1, 1);
        b.toggleFlag(2, 2); // wrong flag
        b.chord(1, 1);
        assertEquals(GameState.LOST, b.state());
    }

    @ParameterizedTest
    @ValueSource(longs = {1, 2, 3, 42, 1234, 99999})
    void firstClickIsAlwaysSafeAndOpensAnArea(long seed) {
        Difficulty d = Difficulty.EXPERT;
        Board b = new Board(d, new Random(seed));
        assertEquals(GameState.READY, b.state());
        b.reveal(8, 15);
        assertTrue(b.state() == GameState.PLAYING || b.state() == GameState.WON);
        for (int r = 7; r <= 9; r++) {
            for (int c = 14; c <= 16; c++) {
                assertFalse(b.cell(r, c).isMine(), "neighbourhood of first click must be clear");
            }
        }
        assertEquals(0, b.cell(8, 15).adjacentMines());
        assertTrue(b.revealedCount() >= 9);
    }

    @Test
    void placesExactlyTheRequestedNumberOfMines() {
        Board b = new Board(Difficulty.INTERMEDIATE, new Random(7));
        b.reveal(0, 0);
        int mines = 0;
        for (int r = 0; r < b.rows(); r++) {
            for (int c = 0; c < b.cols(); c++) {
                if (b.cell(r, c).isMine()) {
                    mines++;
                }
            }
        }
        assertEquals(40, mines);
    }

    @Test
    void sameSeedGivesSameBoard() {
        Board a = new Board(Difficulty.BEGINNER, new Random(5));
        Board b = new Board(Difficulty.BEGINNER, new Random(5));
        a.reveal(4, 4);
        b.reveal(4, 4);
        assertEquals(TextRenderer.grid(a), TextRenderer.grid(b));
    }

    @Test
    void densestAllowedBoardIsWinnableFromFirstClick() {
        // 9 safe cells, all around the first click: one reveal wins.
        Board b = new Board(Difficulty.custom(5, 5, 16), new Random(0));
        b.reveal(2, 2);
        assertEquals(GameState.WON, b.state());
    }

    @Test
    void outOfBoundsIsRejected() {
        Board b = new Board(Difficulty.BEGINNER);
        assertThrows(IndexOutOfBoundsException.class, () -> b.reveal(9, 0));
        assertThrows(IndexOutOfBoundsException.class, () -> b.toggleFlag(0, -1));
    }
}
