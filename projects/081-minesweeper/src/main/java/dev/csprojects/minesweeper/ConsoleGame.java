package dev.csprojects.minesweeper;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.PrintStream;
import java.io.Reader;

/**
 * A minimal text front-end over the same {@link Board} model the Swing UI uses.
 * Useful over SSH, on headless machines, and for scripted demos.
 *
 * <p>Commands: {@code r ROW COL} reveal, {@code f ROW COL} flag, {@code c ROW COL} chord,
 * {@code q} quit.
 */
public final class ConsoleGame {

    private final Board board;
    private final BufferedReader in;
    private final PrintStream out;

    public ConsoleGame(Board board, Reader in, PrintStream out) {
        this.board = board;
        this.in = new BufferedReader(in);
        this.out = out;
    }

    /** Runs until the game ends, the player quits, or input runs out. Returns final state. */
    public GameState run() throws IOException {
        out.print(TextRenderer.render(board));
        while (!board.state().isOver()) {
            out.print("> ");
            String line = in.readLine();
            if (line == null) {
                break;
            }
            String result = execute(line.trim());
            if (result == null) {
                break; // quit
            }
            if (!result.isEmpty()) {
                out.println(result);
            }
            out.print(TextRenderer.render(board));
        }
        if (board.state() == GameState.WON) {
            out.println("You cleared the minefield!");
        } else if (board.state() == GameState.LOST) {
            out.println("BOOM. Game over.");
        }
        return board.state();
    }

    /**
     * Executes one command. Returns a message to print (possibly empty), or null to quit.
     */
    String execute(String line) {
        if (line.isEmpty()) {
            return "";
        }
        String[] parts = line.split("\\s+");
        String cmd = parts[0].toLowerCase();
        if (cmd.equals("q") || cmd.equals("quit")) {
            return null;
        }
        if (parts.length != 3) {
            return "Usage: r|f|c ROW COL   (or q to quit)";
        }
        int r;
        int c;
        try {
            r = Integer.parseInt(parts[1]);
            c = Integer.parseInt(parts[2]);
        } catch (NumberFormatException e) {
            return "ROW and COL must be numbers";
        }
        if (!board.inBounds(r, c)) {
            return "That cell is off the board";
        }
        return switch (cmd) {
            case "r", "reveal" -> {
                board.reveal(r, c);
                yield "";
            }
            case "f", "flag" -> {
                board.toggleFlag(r, c);
                yield "";
            }
            case "c", "chord" -> {
                board.chord(r, c);
                yield "";
            }
            default -> "Unknown command: " + cmd;
        };
    }
}
