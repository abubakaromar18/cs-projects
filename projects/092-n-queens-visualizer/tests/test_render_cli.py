import io

import pytest

from nqueens.cli import main
from nqueens.render import ATTACKER, CONFLICT, QUEEN, TRY, board_cells, describe, render_board, render_solution
from nqueens.solver import Action, Step


def test_render_solution_layout():
    text = render_solution((1, 3, 0, 2))
    assert text.splitlines() == [
        "  0 1 2 3",
        "0 . Q . .",
        "1 . . . Q",
        "2 Q . . .",
        "3 . . Q .",
    ]


def test_conflict_highlights_square_and_attackers():
    step = Step(Action.CONFLICT, 1, 1, (0,), ((0, 0),))
    grid = board_cells(4, step)
    assert grid[0][0] == ATTACKER
    assert grid[1][1] == CONFLICT
    assert describe(step) == "conflict row 1, col 1 (attacked by (0,0))"


def test_try_marks_candidate_and_keeps_queens():
    grid = board_cells(4, Step(Action.TRY, 1, 2, (0,)))
    assert grid[0][0] == QUEEN and grid[1][2] == TRY


def test_color_output_contains_ansi_only_when_requested():
    step = Step(Action.PLACE, 0, 0, (0,))
    assert "\033[" not in render_board(4, step)
    assert "\033[" in render_board(4, step, color=True)


def run(*argv):
    out = io.StringIO()
    code = main(list(argv), out=out)
    return code, out.getvalue()


def test_cli_count():
    assert run("count", "8") == (0, "92\n")


def test_cli_solutions_limit():
    code, text = run("solutions", "6", "--limit", "2", "--color", "never")
    assert code == 0
    assert text.count("#") == 2 and text.endswith("2 solution(s) shown\n")


def test_cli_animate_finds_first_solution():
    code, text = run("animate", "4", "--delay", "0", "--color", "never")
    assert code == 0
    assert "SOLUTION [1, 3, 0, 2]" in text
    assert text.endswith("solutions found: 1\n")


def test_cli_animate_all_and_max_steps():
    _, text = run("animate", "4", "--delay", "0", "--all")
    assert text.endswith("solutions found: 2\n")
    _, text = run("animate", "8", "--delay", "0", "--max-steps", "5")
    assert "stopped after 5 steps" in text


def test_cli_stats():
    _, text = run("stats", "8")
    assert "solution          92" in text


def test_cli_rejects_out_of_range():
    with pytest.raises(SystemExit):
        run("animate", "99")
    with pytest.raises(SystemExit):
        run("count", "0")
