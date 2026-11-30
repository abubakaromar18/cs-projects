package dev.csprojects.minesweeper;

import java.awt.BorderLayout;
import java.awt.Font;
import java.awt.GridLayout;
import java.awt.event.ActionEvent;
import java.awt.event.KeyEvent;
import java.util.Random;
import javax.swing.BorderFactory;
import javax.swing.ButtonGroup;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JMenu;
import javax.swing.JMenuBar;
import javax.swing.JMenuItem;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JRadioButtonMenuItem;
import javax.swing.JSpinner;
import javax.swing.KeyStroke;
import javax.swing.SpinnerNumberModel;
import javax.swing.SwingConstants;
import javax.swing.Timer;

/**
 * Main window: menu bar, a status strip (mine counter, reset face, timer) and the board.
 */
public final class MinesweeperFrame extends JFrame {

    private final Random random;
    private Difficulty difficulty;
    private Board board;
    private final BoardPanel boardPanel;

    private final JLabel minesLabel = statusLabel(SwingConstants.LEFT);
    private final JLabel timeLabel = statusLabel(SwingConstants.RIGHT);
    private final JButton faceButton = new JButton();
    private final Timer clock;
    private long startMillis;
    private int elapsedSeconds;
    private boolean resultShown;

    public MinesweeperFrame(Difficulty difficulty, Random random) {
        super("Minesweeper");
        this.random = random;
        this.difficulty = difficulty;
        this.board = new Board(difficulty, random);
        this.boardPanel = new BoardPanel(board, this::refresh);
        // Ticks 4x/second so the display never lags a full second behind.
        this.clock = new Timer(250, e -> tick());

        setJMenuBar(buildMenu());

        faceButton.setFont(new Font(Font.MONOSPACED, Font.BOLD, 16));
        faceButton.setFocusable(false);
        faceButton.setToolTipText("New game (F2)");
        faceButton.addActionListener(e -> newGame(this.difficulty));

        JPanel status = new JPanel(new GridLayout(1, 3, 8, 0));
        status.setBorder(BorderFactory.createEmptyBorder(6, 10, 6, 10));
        status.add(minesLabel);
        status.add(faceButton);
        status.add(timeLabel);

        JPanel boardWrapper = new JPanel(new BorderLayout());
        boardWrapper.setBorder(BorderFactory.createEmptyBorder(0, 10, 10, 10));
        boardWrapper.add(boardPanel, BorderLayout.CENTER);

        getContentPane().add(status, BorderLayout.NORTH);
        getContentPane().add(boardWrapper, BorderLayout.CENTER);
        setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
        setResizable(false);
        refresh();
        pack();
        setLocationRelativeTo(null);
    }

    private static JLabel statusLabel(int alignment) {
        JLabel label = new JLabel("", alignment);
        label.setFont(new Font(Font.MONOSPACED, Font.BOLD, 20));
        return label;
    }

    private JMenuBar buildMenu() {
        JMenu game = new JMenu("Game");
        game.setMnemonic(KeyEvent.VK_G);

        JMenuItem newItem = new JMenuItem("New");
        newItem.setAccelerator(KeyStroke.getKeyStroke(KeyEvent.VK_F2, 0));
        newItem.addActionListener(e -> newGame(difficulty));
        game.add(newItem);
        game.addSeparator();

        ButtonGroup group = new ButtonGroup();
        for (Difficulty preset : Difficulty.PRESETS) {
            JRadioButtonMenuItem item = new JRadioButtonMenuItem(preset.toString());
            item.setSelected(preset.equals(difficulty));
            item.addActionListener(e -> newGame(preset));
            group.add(item);
            game.add(item);
        }
        JRadioButtonMenuItem custom = new JRadioButtonMenuItem("Custom...");
        custom.addActionListener(this::promptCustom);
        group.add(custom);
        game.add(custom);

        game.addSeparator();
        JMenuItem exit = new JMenuItem("Exit");
        exit.addActionListener(e -> dispose());
        game.add(exit);

        JMenu help = new JMenu("Help");
        JMenuItem howTo = new JMenuItem("How to play");
        howTo.addActionListener(e -> JOptionPane.showMessageDialog(this,
                "Left-click: reveal a cell\n"
                        + "Right-click or Ctrl+click: place/remove a flag\n"
                        + "Left-click an open number: chord (reveal neighbours when\n"
                        + "   the number of flags around it matches)\n"
                        + "F2 or the face button: new game\n\n"
                        + "Your first click is always safe.",
                "How to play", JOptionPane.INFORMATION_MESSAGE));
        help.add(howTo);

        JMenuBar bar = new JMenuBar();
        bar.add(game);
        bar.add(help);
        return bar;
    }

    private void promptCustom(ActionEvent e) {
        JSpinner rows = new JSpinner(new SpinnerNumberModel(difficulty.rows(), 4, 30, 1));
        JSpinner cols = new JSpinner(new SpinnerNumberModel(difficulty.cols(), 4, 50, 1));
        JSpinner mines = new JSpinner(new SpinnerNumberModel(difficulty.mines(), 1, 1491, 1));
        JPanel form = new JPanel(new GridLayout(3, 2, 6, 6));
        form.add(new JLabel("Rows (4-30):"));
        form.add(rows);
        form.add(new JLabel("Columns (4-50):"));
        form.add(cols);
        form.add(new JLabel("Mines:"));
        form.add(mines);
        int choice = JOptionPane.showConfirmDialog(this, form, "Custom board",
                JOptionPane.OK_CANCEL_OPTION, JOptionPane.PLAIN_MESSAGE);
        if (choice != JOptionPane.OK_OPTION) {
            return;
        }
        try {
            newGame(Difficulty.custom((Integer) rows.getValue(), (Integer) cols.getValue(),
                    (Integer) mines.getValue()));
        } catch (IllegalArgumentException ex) {
            JOptionPane.showMessageDialog(this, ex.getMessage(), "Invalid board",
                    JOptionPane.ERROR_MESSAGE);
        }
    }

    private void newGame(Difficulty next) {
        clock.stop();
        difficulty = next;
        board = new Board(next, random);
        elapsedSeconds = 0;
        resultShown = false;
        boardPanel.setBoard(board);
        refresh();
        pack();
    }

    private void tick() {
        elapsedSeconds = (int) Math.min(999, (System.currentTimeMillis() - startMillis) / 1000);
        timeLabel.setText(String.format("%03d", elapsedSeconds));
    }

    /** Syncs labels and the clock with the board after every move. */
    private void refresh() {
        GameState state = board.state();
        if (state == GameState.PLAYING && !clock.isRunning()) {
            startMillis = System.currentTimeMillis();
            clock.start();
        } else if (state.isOver() && clock.isRunning()) {
            clock.stop();
            tick();
        }
        minesLabel.setText(String.format("%03d", Math.max(-99, board.minesRemaining())));
        if (state == GameState.READY) {
            timeLabel.setText("000");
        }
        faceButton.setText(switch (state) {
            case WON -> "B-)";
            case LOST -> "X-(";
            default -> ":-)";
        });
        if (state.isOver() && !resultShown) {
            resultShown = true;
            String msg = state == GameState.WON
                    ? "You cleared " + difficulty.name() + " in " + elapsedSeconds + " s!"
                    : "Boom! Better luck next time.";
            // Defer so the final board paints before the modal dialog appears.
            javax.swing.SwingUtilities.invokeLater(() ->
                    JOptionPane.showMessageDialog(this, msg, "Minesweeper",
                            JOptionPane.INFORMATION_MESSAGE));
        }
    }
}
