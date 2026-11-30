package dev.csprojects.minesweeper;

import java.awt.GraphicsEnvironment;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Random;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

/**
 * Entry point.
 *
 * <pre>
 * java -jar minesweeper.jar [--difficulty beginner|intermediate|expert]
 *                           [--custom ROWSxCOLSxMINES] [--seed N] [--text]
 * </pre>
 *
 * Falls back to the console UI automatically when no display is available.
 */
public final class Main {

    private Main() {
    }

    /** Parsed command-line options. */
    record Options(Difficulty difficulty, Long seed, boolean text) {
    }

    static Options parse(String[] args) {
        Difficulty difficulty = Difficulty.BEGINNER;
        Long seed = null;
        boolean text = false;
        for (int i = 0; i < args.length; i++) {
            switch (args[i]) {
                case "--difficulty", "-d" -> difficulty = Difficulty.byName(value(args, ++i));
                case "--custom" -> {
                    String[] parts = value(args, ++i).toLowerCase().split("x");
                    if (parts.length != 3) {
                        throw new IllegalArgumentException("--custom expects ROWSxCOLSxMINES, e.g. 12x20x40");
                    }
                    difficulty = Difficulty.custom(Integer.parseInt(parts[0]),
                            Integer.parseInt(parts[1]), Integer.parseInt(parts[2]));
                }
                case "--seed" -> seed = Long.parseLong(value(args, ++i));
                case "--text", "-t" -> text = true;
                case "--help", "-h" -> throw new IllegalArgumentException(usage());
                default -> throw new IllegalArgumentException("Unknown option: " + args[i] + "\n" + usage());
            }
        }
        return new Options(difficulty, seed, text);
    }

    private static String value(String[] args, int i) {
        if (i >= args.length) {
            throw new IllegalArgumentException("Missing value for " + args[i - 1]);
        }
        return args[i];
    }

    static String usage() {
        return "Usage: minesweeper [--difficulty beginner|intermediate|expert] "
                + "[--custom ROWSxCOLSxMINES] [--seed N] [--text]";
    }

    public static void main(String[] args) throws IOException {
        Options opts;
        try {
            opts = parse(args);
        } catch (IllegalArgumentException e) {
            System.err.println(e.getMessage());
            System.exit(2);
            return;
        }
        Random random = opts.seed() == null ? new Random() : new Random(opts.seed());

        if (opts.text() || GraphicsEnvironment.isHeadless()) {
            if (!opts.text()) {
                System.out.println("No display detected; starting console mode.");
            }
            System.out.println(opts.difficulty() + " - commands: r ROW COL | f ROW COL | c ROW COL | q");
            Board board = new Board(opts.difficulty(), random);
            new ConsoleGame(board, new InputStreamReader(System.in, StandardCharsets.UTF_8), System.out).run();
            return;
        }

        SwingUtilities.invokeLater(() -> {
            try {
                UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName());
            } catch (Exception ignored) {
                // Default Metal look-and-feel is fine.
            }
            new MinesweeperFrame(opts.difficulty(), random).setVisible(true);
        });
    }
}
