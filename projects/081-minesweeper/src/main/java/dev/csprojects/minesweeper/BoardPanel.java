package dev.csprojects.minesweeper;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import javax.swing.JPanel;
import javax.swing.SwingUtilities;

/**
 * Custom-painted grid. Painting the whole board in one component is far cheaper than
 * one JButton per cell (an Expert board would need 480 buttons) and gives full control
 * over the look.
 *
 * <p>Controls: left-click reveals, right-click (or Ctrl+click) flags, left-click on an
 * open number chords.
 */
public final class BoardPanel extends JPanel {

    static final int CELL = 28;

    /** Classic number colours, indexed by adjacent-mine count. */
    private static final Color[] NUMBER_COLORS = {
        null,
        new Color(0x1976D2), new Color(0x388E3C), new Color(0xD32F2F), new Color(0x7B1FA2),
        new Color(0xFF8F00), new Color(0x0097A7), new Color(0x424242), new Color(0x9E9E9E),
    };
    private static final Color HIDDEN = new Color(0xBDBDBD);
    private static final Color HIDDEN_LIGHT = new Color(0xEEEEEE);
    private static final Color HIDDEN_DARK = new Color(0x757575);
    private static final Color OPEN = new Color(0xE0E0E0);
    private static final Color GRID = new Color(0x9E9E9E);
    private static final Color EXPLODED = new Color(0xFF5252);

    private Board board;
    private final Runnable onChange;

    /**
     * @param onChange called after any move so the owner can refresh counters and timer
     */
    public BoardPanel(Board board, Runnable onChange) {
        this.board = board;
        this.onChange = onChange;
        setFont(new Font(Font.SANS_SERIF, Font.BOLD, 16));
        addMouseListener(new MouseAdapter() {
            @Override
            public void mouseReleased(MouseEvent e) {
                handleClick(e);
            }
        });
    }

    public void setBoard(Board board) {
        this.board = board;
        revalidate();
        repaint();
    }

    @Override
    public Dimension getPreferredSize() {
        return new Dimension(board.cols() * CELL + 1, board.rows() * CELL + 1);
    }

    private void handleClick(MouseEvent e) {
        int c = e.getX() / CELL;
        int r = e.getY() / CELL;
        if (!board.inBounds(r, c)) {
            return;
        }
        boolean flagGesture = SwingUtilities.isRightMouseButton(e) || e.isControlDown();
        if (flagGesture) {
            board.toggleFlag(r, c);
        } else if (SwingUtilities.isLeftMouseButton(e) || SwingUtilities.isMiddleMouseButton(e)) {
            if (board.cell(r, c).isRevealed()) {
                board.chord(r, c);
            } else {
                board.reveal(r, c);
            }
        }
        repaint();
        onChange.run();
    }

    @Override
    protected void paintComponent(Graphics g) {
        super.paintComponent(g);
        Graphics2D g2 = (Graphics2D) g.create();
        g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g2.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING,
                RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        for (int r = 0; r < board.rows(); r++) {
            for (int c = 0; c < board.cols(); c++) {
                paintCell(g2, r, c, c * CELL, r * CELL);
            }
        }
        g2.dispose();
    }

    private void paintCell(Graphics2D g, int r, int c, int x, int y) {
        Cell cell = board.cell(r, c);
        if (!cell.isRevealed()) {
            // Raised 3D tile.
            g.setColor(HIDDEN);
            g.fillRect(x, y, CELL, CELL);
            g.setColor(HIDDEN_LIGHT);
            g.fillRect(x, y, CELL, 3);
            g.fillRect(x, y, 3, CELL);
            g.setColor(HIDDEN_DARK);
            g.fillRect(x, y + CELL - 3, CELL, 3);
            g.fillRect(x + CELL - 3, y, 3, CELL);
            if (cell.isFlagged()) {
                paintFlag(g, x, y, board.state() == GameState.LOST && !cell.isMine());
            }
            return;
        }
        g.setColor(board.isExploded(r, c) ? EXPLODED : OPEN);
        g.fillRect(x, y, CELL, CELL);
        g.setColor(GRID);
        g.drawRect(x, y, CELL, CELL);
        if (cell.isMine()) {
            paintMine(g, x, y);
        } else if (cell.adjacentMines() > 0) {
            String text = Integer.toString(cell.adjacentMines());
            FontMetrics fm = g.getFontMetrics();
            g.setColor(NUMBER_COLORS[cell.adjacentMines()]);
            g.drawString(text, x + (CELL - fm.stringWidth(text)) / 2,
                    y + (CELL - fm.getHeight()) / 2 + fm.getAscent());
        }
    }

    private void paintFlag(Graphics2D g, int x, int y, boolean wrong) {
        g.setColor(Color.BLACK);
        g.fillRect(x + 15, y + 6, 2, 15);          // pole
        g.fillRect(x + 9, y + 20, 13, 3);          // base
        g.setColor(new Color(0xD32F2F));
        g.fillPolygon(new int[] {x + 16, x + 16, x + 5}, new int[] {y + 5, y + 16, y + 10}, 3);
        if (wrong) {
            // Misplaced flag revealed at game over.
            g.setColor(Color.BLACK);
            g.setStroke(new BasicStroke(2));
            g.drawLine(x + 5, y + 5, x + CELL - 5, y + CELL - 5);
            g.drawLine(x + CELL - 5, y + 5, x + 5, y + CELL - 5);
        }
    }

    private void paintMine(Graphics2D g, int x, int y) {
        int cx = x + CELL / 2;
        int cy = y + CELL / 2;
        g.setColor(Color.BLACK);
        g.setStroke(new BasicStroke(2));
        g.drawLine(cx - 9, cy, cx + 9, cy);
        g.drawLine(cx, cy - 9, cx, cy + 9);
        g.drawLine(cx - 6, cy - 6, cx + 6, cy + 6);
        g.drawLine(cx - 6, cy + 6, cx + 6, cy - 6);
        g.fillOval(cx - 6, cy - 6, 12, 12);
        g.setColor(Color.WHITE);
        g.fillOval(cx - 3, cy - 3, 3, 3);
    }
}
