import itertools

import pytest

from nqueens.solver import (
    Action,
    attackers_of,
    count_solutions,
    is_valid_solution,
    solutions,
    solve_steps,
)

# OEIS A000170: number of solutions for n = 1..10
KNOWN = {1: 1, 2: 0, 3: 0, 4: 2, 5: 10, 6: 4, 7: 40, 8: 92, 9: 352, 10: 724}


def brute_force(n):
    """Reference implementation: check every permutation of columns."""
    return sorted(p for p in itertools.permutations(range(n)) if is_valid_solution(p))


@pytest.mark.parametrize("n,expected", KNOWN.items())
def test_count_matches_oeis(n, expected):
    assert count_solutions(n) == expected
    assert len(list(solutions(n))) == expected


@pytest.mark.parametrize("n", range(1, 8))
def test_solutions_match_brute_force(n):
    assert sorted(solutions(n)) == brute_force(n)


def test_solutions_are_in_lexicographic_order():
    sols = list(solutions(6))
    assert sols == sorted(sols)


def test_every_solution_is_valid_and_unique():
    sols = list(solutions(8))
    assert all(is_valid_solution(s) for s in sols)
    assert len(set(sols)) == len(sols)


def test_first_only_stops_after_first_solution():
    steps = list(solve_steps(8, first_only=True))
    assert steps[-1].action is Action.SOLUTION
    assert steps[-1].queens == (0, 4, 7, 5, 2, 6, 1, 3)
    assert sum(s.action is Action.SOLUTION for s in steps) == 1


def test_step_sequence_for_n4_starts_as_expected():
    first = [(s.action, s.row, s.col) for s in itertools.islice(solve_steps(4), 6)]
    assert first == [
        (Action.TRY, 0, 0),
        (Action.PLACE, 0, 0),
        (Action.TRY, 1, 0),
        (Action.CONFLICT, 1, 0),
        (Action.TRY, 1, 1),
        (Action.CONFLICT, 1, 1),
    ]


@pytest.mark.parametrize("n", [4, 5, 6])
def test_event_invariants(n):
    depth = 0
    for step in solve_steps(n):
        if step.action is Action.PLACE:
            depth += 1
            assert step.queens[-1] == step.col and len(step.queens) == step.row + 1
        elif step.action is Action.BACKTRACK:
            depth -= 1
            assert len(step.queens) == step.row
        elif step.action is Action.CONFLICT:
            assert step.attackers, "a conflict must name at least one attacker"
            assert set(step.attackers) == set(attackers_of(step.queens, step.row, step.col))
        assert len(step.queens) == depth
    assert depth == 0  # search fully unwinds


def test_places_equal_backtracks():
    steps = list(solve_steps(6))
    places = sum(s.action is Action.PLACE for s in steps)
    backs = sum(s.action is Action.BACKTRACK for s in steps)
    assert places == backs


def test_attackers_of_covers_column_and_both_diagonals():
    queens = (1, 3)  # (0,1) and (1,3)
    assert attackers_of(queens, 2, 1) == [(0, 1)]          # same column
    assert attackers_of(queens, 2, 2) == [(1, 3)]          # "/" diagonal
    assert attackers_of(queens, 2, 3) == [(0, 1), (1, 3)]  # "\" diagonal + column
    assert attackers_of(queens, 2, 0) == []


@pytest.mark.parametrize("bad", [(0, 0), (0, 1), (1, 3, 0), (0, 2, 5, 1), ()])
def test_is_valid_solution_rejects_bad_boards(bad):
    if bad == ():
        assert is_valid_solution(bad)  # trivially valid empty board
    else:
        assert not is_valid_solution(bad)


@pytest.mark.parametrize("fn", [count_solutions, lambda n: list(solve_steps(n))])
def test_rejects_non_positive_n(fn):
    with pytest.raises(ValueError):
        fn(0)
