package dev.csprojects.minesweeper;

/**
 * Board presets. The three standard levels match the classic Windows Minesweeper
 * dimensions; {@link #custom(int, int, int)} validates arbitrary sizes.
 */
public record Difficulty(String name, int rows, int cols, int mines) {

    public static final Difficulty BEGINNER = new Difficulty("Beginner", 9, 9, 10);
    public static final Difficulty INTERMEDIATE = new Difficulty("Intermediate", 16, 16, 40);
    public static final Difficulty EXPERT = new Difficulty("Expert", 16, 30, 99);

    /** All built-in presets, in menu order. */
    public static final Difficulty[] PRESETS = {BEGINNER, INTERMEDIATE, EXPERT};

    public Difficulty {
        if (rows < 2 || cols < 2) {
            throw new IllegalArgumentException("Board must be at least 2x2");
        }
        if (rows > 99 || cols > 99) {
            throw new IllegalArgumentException("Board must be at most 99x99");
        }
        // Leave room for the first click and its neighbours to be mine-free (up to 9 cells),
        // so the opening move always triggers at least a small flood-fill.
        int maxMines = rows * cols - 9;
        if (mines < 1 || mines > maxMines) {
            throw new IllegalArgumentException(
                    "Mines must be between 1 and " + maxMines + " for a " + rows + "x" + cols + " board");
        }
    }

    public static Difficulty custom(int rows, int cols, int mines) {
        return new Difficulty("Custom", rows, cols, mines);
    }

    /** Looks up a preset by case-insensitive name (e.g. "expert"). */
    public static Difficulty byName(String name) {
        for (Difficulty d : PRESETS) {
            if (d.name.equalsIgnoreCase(name)) {
                return d;
            }
        }
        throw new IllegalArgumentException("Unknown difficulty: " + name);
    }

    @Override
    public String toString() {
        return name + " (" + rows + "x" + cols + ", " + mines + " mines)";
    }
}
