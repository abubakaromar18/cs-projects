package dev.csprojects.minesweeper;

/**
 * Renders a board as plain text. Used by the console mode, by tests, and handy for
 * debugging the model without opening a window.
 *
 * <pre>
 * #  hidden      F  flag        .  empty (0)
 * 1-8 count      *  mine        X  the mine that exploded
 * </pre>
 */
public final class TextRenderer {

    private TextRenderer() {
    }

    /** Single character for one cell, as the player currently sees it. */
    public static char symbol(Board board, int r, int c) {
        Cell cell = board.cell(r, c);
        if (cell.isFlagged()) {
            return 'F';
        }
        if (!cell.isRevealed()) {
            return '#';
        }
        if (cell.isMine()) {
            return board.isExploded(r, c) ? 'X' : '*';
        }
        int n = cell.adjacentMines();
        return n == 0 ? '.' : (char) ('0' + n);
    }

    /** Grid only, one row per line, no coordinates. */
    public static String grid(Board board) {
        StringBuilder sb = new StringBuilder();
        for (int r = 0; r < board.rows(); r++) {
            for (int c = 0; c < board.cols(); c++) {
                sb.append(symbol(board, r, c));
            }
            sb.append('\n');
        }
        return sb.toString();
    }

    /** Grid with column/row coordinates and a status line, for the console game. */
    public static String render(Board board) {
        StringBuilder sb = new StringBuilder();
        sb.append("    ");
        for (int c = 0; c < board.cols(); c++) {
            sb.append(String.format("%2d", c));
        }
        sb.append('\n');
        for (int r = 0; r < board.rows(); r++) {
            sb.append(String.format("%3d ", r));
            for (int c = 0; c < board.cols(); c++) {
                sb.append(' ').append(symbol(board, r, c));
            }
            sb.append('\n');
        }
        sb.append("Mines left: ").append(board.minesRemaining())
                .append("   State: ").append(board.state()).append('\n');
        return sb.toString();
    }
}
