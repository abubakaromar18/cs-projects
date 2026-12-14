"""Linear Diophantine equations, continued fractions, Pell, triples, Collatz."""

import math
from fractions import Fraction

import pytest

from ntx import (
    collatz, collatz_length, continued_fraction, convergents, pell,
    pythagorean_triples, solve_linear, sqrt_continued_fraction,
)


def test_solve_linear_family():
    x0, y0, dx, dy = solve_linear(12, 18, 30)
    for t in range(-5, 6):
        assert 12 * (x0 + t * dx) + 18 * (y0 - t * dy) == 30
    assert solve_linear(4, 6, 7) is None
    assert solve_linear(0, 0, 0) == (0, 0, 0, 0)
    assert solve_linear(0, 0, 1) is None


def test_continued_fraction_and_convergents():
    assert continued_fraction(Fraction(415, 93)) == [4, 2, 6, 7]
    assert list(convergents([4, 2, 6, 7]))[-1] == Fraction(415, 93)
    assert continued_fraction(7) == [7]
    assert list(convergents([])) == []
    # 355/113 is a convergent of pi = [3; 7, 15, 1, 292, ...]
    assert Fraction(355, 113) in list(convergents([3, 7, 15, 1, 292]))


@pytest.mark.parametrize("n, a0, period", [
    (2, 1, [2]), (3, 1, [1, 2]), (7, 2, [1, 1, 1, 4]), (13, 3, [1, 1, 1, 1, 6]), (16, 4, []),
])
def test_sqrt_continued_fraction(n, a0, period):
    assert sqrt_continued_fraction(n) == (a0, period)


def test_pell_fundamental_solutions():
    assert pell(2) == (3, 2)
    assert pell(13) == (649, 180)          # odd period -> uses two periods
    assert pell(61) == (1766319049, 226153980)
    for n in range(2, 200):
        if math.isqrt(n) ** 2 != n:
            x, y = pell(n)
            assert x * x - n * y * y == 1
            # fundamental = smallest: no smaller positive y works
            if y < 2000:
                assert all(math.isqrt(n * k * k + 1) ** 2 != n * k * k + 1 for k in range(1, y))
    with pytest.raises(ValueError):
        pell(9)


def test_pythagorean_triples_primitive_and_complete():
    triples = pythagorean_triples(100)
    assert triples[:3] == [(3, 4, 5), (5, 12, 13), (8, 15, 17)]
    brute = {(a, b, c) for c in range(1, 101) for b in range(1, c) for a in range(1, b)
             if a * a + b * b == c * c and math.gcd(a, b) == 1}
    assert set(triples) == brute and len(triples) == len(brute) == 16


def test_collatz():
    assert collatz(6) == [6, 3, 10, 5, 16, 8, 4, 2, 1]
    assert collatz(1) == [1]
    with pytest.raises(ValueError):
        collatz(0)
    lengths = collatz_length(2000)
    assert all(lengths[n] == len(collatz(n)) - 1 for n in range(1, 2001))
    assert lengths[27] == 111
