package dev.csprojects.minesweeper;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

class DifficultyAndCliTest {

    @Test
    void presetsMatchClassicSizes() {
        assertEquals(10, Difficulty.BEGINNER.mines());
        assertEquals(16 * 16, Difficulty.INTERMEDIATE.rows() * Difficulty.INTERMEDIATE.cols());
        assertEquals(99, Difficulty.EXPERT.mines());
        assertEquals(Difficulty.EXPERT, Difficulty.byName("EXPERT"));
    }

    @Test
    void customRejectsUnplayableBoards() {
        assertThrows(IllegalArgumentException.class, () -> Difficulty.custom(5, 5, 17));
        assertThrows(IllegalArgumentException.class, () -> Difficulty.custom(5, 5, 0));
        assertThrows(IllegalArgumentException.class, () -> Difficulty.custom(1, 5, 1));
        assertThrows(IllegalArgumentException.class, () -> Difficulty.byName("nightmare"));
    }

    @Test
    void parsesCommandLine() {
        Main.Options o = Main.parse(new String[] {"-d", "intermediate", "--seed", "9", "--text"});
        assertEquals(Difficulty.INTERMEDIATE, o.difficulty());
        assertEquals(9L, o.seed());
        assertTrue(o.text());

        Main.Options c = Main.parse(new String[] {"--custom", "12x20x40"});
        assertEquals(12, c.difficulty().rows());
        assertEquals(20, c.difficulty().cols());
        assertEquals(40, c.difficulty().mines());
        assertNull(c.seed());
        assertFalse(c.text());

        assertThrows(IllegalArgumentException.class, () -> Main.parse(new String[] {"--bogus"}));
        assertThrows(IllegalArgumentException.class, () -> Main.parse(new String[] {"--seed"}));
    }

    @Test
    void consoleGamePlaysToAWin() throws Exception {
        Board board = Board.fromLayout("*.", "..");
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        PrintStream out = new PrintStream(buf, true, StandardCharsets.UTF_8);
        String script = "f 0 0\nr 0 1\nhello\nr 9 9\nr 1 0\nr 1 1\n";
        GameState result = new ConsoleGame(board, new StringReader(script), out).run();
        String text = buf.toString(StandardCharsets.UTF_8);
        assertEquals(GameState.WON, result);
        assertTrue(text.contains("Usage:"));
        assertTrue(text.contains("off the board"));
        assertTrue(text.contains("You cleared the minefield!"));
    }

    @Test
    void consoleGameQuits() throws Exception {
        Board board = new Board(Difficulty.BEGINNER);
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        GameState result = new ConsoleGame(board, new StringReader("q\n"),
                new PrintStream(buf, true, StandardCharsets.UTF_8)).run();
        assertEquals(GameState.READY, result);
    }
}
