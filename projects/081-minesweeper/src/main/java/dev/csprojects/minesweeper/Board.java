package dev.csprojects.minesweeper;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Random;

/**
 * The complete Minesweeper game model, independent of any UI.
 *
 * <p>Key ideas:
 * <ul>
 *   <li><b>Lazy mine placement</b> &mdash; mines are placed on the first reveal, excluding the
 *       clicked cell and its neighbours, so the first click is always safe and always opens
 *       an area.</li>
 *   <li><b>Flood fill</b> &mdash; revealing a "0" cell reveals its neighbours, repeatedly,
 *       using an explicit queue (BFS) so huge empty regions cannot overflow the call stack.</li>
 *   <li><b>Chording</b> &mdash; revealing a numbered cell whose flag count matches its number
 *       reveals all its other neighbours at once.</li>
 * </ul>
 */
public final class Board {

    private final int rows;
    private final int cols;
    private final int mineCount;
    private final Cell[][] cells;
    private final Random random;

    private GameState state = GameState.READY;
    private int revealedCount;
    private int flagCount;
    private int explodedRow = -1;
    private int explodedCol = -1;

    public Board(Difficulty difficulty, Random random) {
        this.rows = difficulty.rows();
        this.cols = difficulty.cols();
        this.mineCount = difficulty.mines();
        this.random = random;
        this.cells = new Cell[rows][cols];
        for (int r = 0; r < rows; r++) {
            for (int c = 0; c < cols; c++) {
                cells[r][c] = new Cell();
            }
        }
    }

    public Board(Difficulty difficulty) {
        this(difficulty, new Random());
    }

    /**
     * Builds a board with a fixed mine layout, mainly for tests and puzzles.
     * Each string is one row; {@code '*'} marks a mine, anything else is safe.
     * First-click protection does not apply because the mines are already placed.
     */
    public static Board fromLayout(String... layout) {
        if (layout.length == 0) {
            throw new IllegalArgumentException("Layout must have at least one row");
        }
        int r = layout.length;
        int c = layout[0].length();
        int mines = 0;
        for (String row : layout) {
            if (row.length() != c) {
                throw new IllegalArgumentException("All layout rows must have the same length");
            }
            mines += (int) row.chars().filter(ch -> ch == '*').count();
        }
        Board board = new Board(r, c, mines);
        for (int i = 0; i < r; i++) {
            for (int j = 0; j < c; j++) {
                board.cells[i][j].setMine(layout[i].charAt(j) == '*');
            }
        }
        board.computeAdjacency();
        board.state = GameState.PLAYING;
        return board;
    }

    /** Raw constructor used by {@link #fromLayout}; skips Difficulty's playability limits. */
    private Board(int rows, int cols, int mines) {
        this.rows = rows;
        this.cols = cols;
        this.mineCount = mines;
        this.random = new Random();
        this.cells = new Cell[rows][cols];
        for (int r = 0; r < rows; r++) {
            for (int c = 0; c < cols; c++) {
                cells[r][c] = new Cell();
            }
        }
    }

    // ---------------------------------------------------------------- queries

    public int rows() {
        return rows;
    }

    public int cols() {
        return cols;
    }

    public int mineCount() {
        return mineCount;
    }

    public GameState state() {
        return state;
    }

    public Cell cell(int r, int c) {
        checkBounds(r, c);
        return cells[r][c];
    }

    public int flagCount() {
        return flagCount;
    }

    /** Mine counter shown in the UI; may go negative if the player over-flags. */
    public int minesRemaining() {
        return mineCount - flagCount;
    }

    public int revealedCount() {
        return revealedCount;
    }

    public boolean isExploded(int r, int c) {
        return r == explodedRow && c == explodedCol;
    }

    public boolean inBounds(int r, int c) {
        return r >= 0 && r < rows && c >= 0 && c < cols;
    }

    // ---------------------------------------------------------------- actions

    /**
     * Reveals a cell. Returns the number of cells newly revealed (0 if the move had
     * no effect, e.g. the cell was flagged or already open, or the game is over).
     */
    public int reveal(int r, int c) {
        checkBounds(r, c);
        if (state.isOver()) {
            return 0;
        }
        Cell cell = cells[r][c];
        if (cell.isRevealed() || cell.isFlagged()) {
            return 0;
        }
        if (state == GameState.READY) {
            placeMines(r, c);
            state = GameState.PLAYING;
        }
        if (cell.isMine()) {
            explode(r, c);
            return 1;
        }
        int opened = floodReveal(r, c);
        checkWin();
        return opened;
    }

    /** Toggles a flag on an unrevealed cell. Returns true if the cell is now flagged. */
    public boolean toggleFlag(int r, int c) {
        checkBounds(r, c);
        Cell cell = cells[r][c];
        if (state.isOver() || cell.isRevealed()) {
            return cell.isFlagged();
        }
        cell.setFlagged(!cell.isFlagged());
        flagCount += cell.isFlagged() ? 1 : -1;
        return cell.isFlagged();
    }

    /**
     * "Chord" on a revealed number: if exactly that many neighbours are flagged, reveal
     * every other neighbour. A wrong flag means this can detonate a mine, as in the original.
     * Returns the number of cells newly revealed.
     */
    public int chord(int r, int c) {
        checkBounds(r, c);
        Cell cell = cells[r][c];
        if (state != GameState.PLAYING || !cell.isRevealed() || cell.adjacentMines() == 0) {
            return 0;
        }
        int flagged = 0;
        for (int[] n : neighbours(r, c)) {
            if (cells[n[0]][n[1]].isFlagged()) {
                flagged++;
            }
        }
        if (flagged != cell.adjacentMines()) {
            return 0;
        }
        int opened = 0;
        for (int[] n : neighbours(r, c)) {
            opened += reveal(n[0], n[1]);
            if (state.isOver()) {
                break;
            }
        }
        return opened;
    }

    // --------------------------------------------------------------- internals

    /**
     * Places mines uniformly at random among all cells outside the 3x3 block around
     * the first click, using a partial Fisher-Yates shuffle over candidate indices.
     */
    private void placeMines(int safeRow, int safeCol) {
        List<Integer> candidates = new ArrayList<>(rows * cols);
        for (int r = 0; r < rows; r++) {
            for (int c = 0; c < cols; c++) {
                if (Math.abs(r - safeRow) > 1 || Math.abs(c - safeCol) > 1) {
                    candidates.add(r * cols + c);
                }
            }
        }
        for (int i = 0; i < mineCount; i++) {
            int j = i + random.nextInt(candidates.size() - i);
            int chosen = candidates.get(j);
            candidates.set(j, candidates.get(i));
            candidates.set(i, chosen);
            cells[chosen / cols][chosen % cols].setMine(true);
        }
        computeAdjacency();
    }

    private void computeAdjacency() {
        for (int r = 0; r < rows; r++) {
            for (int c = 0; c < cols; c++) {
                int count = 0;
                for (int[] n : neighbours(r, c)) {
                    if (cells[n[0]][n[1]].isMine()) {
                        count++;
                    }
                }
                cells[r][c].setAdjacentMines(count);
            }
        }
    }

    /** Breadth-first flood fill from a safe cell. */
    private int floodReveal(int startRow, int startCol) {
        Deque<int[]> queue = new ArrayDeque<>();
        queue.add(new int[] {startRow, startCol});
        cells[startRow][startCol].setRevealed(true);
        int opened = 1;
        while (!queue.isEmpty()) {
            int[] p = queue.poll();
            if (cells[p[0]][p[1]].adjacentMines() != 0) {
                continue; // numbered cells form the boundary of the fill
            }
            for (int[] n : neighbours(p[0], p[1])) {
                Cell next = cells[n[0]][n[1]];
                if (!next.isRevealed() && !next.isFlagged() && !next.isMine()) {
                    next.setRevealed(true); // mark on enqueue so each cell is visited once
                    opened++;
                    queue.add(n);
                }
            }
        }
        revealedCount += opened;
        return opened;
    }

    private void explode(int r, int c) {
        state = GameState.LOST;
        explodedRow = r;
        explodedCol = c;
        // Show every mine so the player can see what they missed.
        for (Cell[] row : cells) {
            for (Cell cell : row) {
                if (cell.isMine() && !cell.isFlagged()) {
                    cell.setRevealed(true);
                }
            }
        }
    }

    private void checkWin() {
        if (revealedCount == rows * cols - mineCount) {
            state = GameState.WON;
            // Auto-flag remaining mines, matching the classic game's end screen.
            for (Cell[] row : cells) {
                for (Cell cell : row) {
                    if (cell.isMine() && !cell.isFlagged()) {
                        cell.setFlagged(true);
                        flagCount++;
                    }
                }
            }
        }
    }

    private List<int[]> neighbours(int r, int c) {
        List<int[]> result = new ArrayList<>(8);
        for (int dr = -1; dr <= 1; dr++) {
            for (int dc = -1; dc <= 1; dc++) {
                if ((dr != 0 || dc != 0) && inBounds(r + dr, c + dc)) {
                    result.add(new int[] {r + dr, c + dc});
                }
            }
        }
        return result;
    }

    private void checkBounds(int r, int c) {
        if (!inBounds(r, c)) {
            throw new IndexOutOfBoundsException("Cell (" + r + "," + c + ") is off the board");
        }
    }
}
