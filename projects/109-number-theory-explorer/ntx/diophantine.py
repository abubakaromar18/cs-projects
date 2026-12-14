"""Diophantine equations, continued fractions and famous integer sequences."""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Iterator

from .modular import extended_gcd

__all__ = [
    "solve_linear",
    "continued_fraction",
    "convergents",
    "sqrt_continued_fraction",
    "pell",
    "pythagorean_triples",
    "collatz",
    "collatz_length",
]


def solve_linear(a: int, b: int, c: int) -> tuple[int, int, int, int] | None:
    """Solve a*x + b*y = c over the integers.

    Returns (x0, y0, dx, dy) so that every solution is (x0 + t*dx, y0 - t*dy)
    for integer t, or None when gcd(a, b) does not divide c.
    """
    if a == 0 and b == 0:
        return (0, 0, 0, 0) if c == 0 else None
    g, x, y = extended_gcd(a, b)
    if c % g:
        return None
    k = c // g
    return x * k, y * k, b // g, a // g


def continued_fraction(x: Fraction | int, max_terms: int = 64) -> list[int]:
    """Continued-fraction expansion [a0; a1, a2, ...] of a rational number (exact)."""
    x = Fraction(x)
    terms: list[int] = []
    while len(terms) < max_terms:
        a = math.floor(x)
        terms.append(a)
        frac = x - a
        if frac == 0:
            break
        x = 1 / frac
    return terms


def convergents(terms: list[int]) -> Iterator[Fraction]:
    """Successive best rational approximations p_k / q_k of [a0; a1, ...].

    Recurrence: p_k = a_k p_{k-1} + p_{k-2}, same for q.
    """
    p_prev, p = 1, terms[0] if terms else 0
    q_prev, q = 0, 1
    if terms:
        yield Fraction(p, q)
    for a in terms[1:]:
        p_prev, p = p, a * p + p_prev
        q_prev, q = q, a * q + q_prev
        yield Fraction(p, q)


def sqrt_continued_fraction(n: int) -> tuple[int, list[int]]:
    """For non-square n, sqrt(n) = [a0; (a1, ..., ak) repeating]. Returns (a0, period).

    Uses the exact integer recurrence m, d, a - no floating point.
    For a perfect square the period is empty.
    """
    a0 = math.isqrt(n)
    if a0 * a0 == n:
        return a0, []
    m, d, a = 0, 1, a0
    period: list[int] = []
    while a != 2 * a0:  # the period always ends with 2*a0
        m = d * a - m
        d = (n - m * m) // d
        a = (a0 + m) // d
        period.append(a)
    return a0, period


def pell(n: int) -> tuple[int, int]:
    """Fundamental solution (x, y) of x**2 - n*y**2 = 1 for non-square n > 0.

    It is the convergent just before the end of the first (or second, if the
    period is odd) period of sqrt(n)'s continued fraction. Solutions can be
    enormous: n = 61 gives x = 1766319049.
    """
    a0, period = sqrt_continued_fraction(n)
    if not period:
        raise ValueError(f"{n} is a perfect square; x^2 - {n}y^2 = 1 has only trivial solutions")
    k = len(period)
    length = k if k % 2 == 0 else 2 * k
    terms = [a0] + [period[i % k] for i in range(length - 1)]
    *_, last = convergents(terms)
    x, y = last.numerator, last.denominator
    assert x * x - n * y * y == 1
    return x, y


def pythagorean_triples(limit: int) -> list[tuple[int, int, int]]:
    """Primitive triples a < b < c <= limit via Euclid: (m**2 - n**2, 2mn, m**2 + n**2).

    m > n > 0, coprime, opposite parity -> every primitive triple exactly once.
    """
    out = []
    m = 2
    while m * m + 1 <= limit:
        for n in range(1 + m % 2, m, 2):
            if math.gcd(m, n) == 1:
                c = m * m + n * n
                if c > limit:
                    break
                a, b = m * m - n * n, 2 * m * n
                out.append((min(a, b), max(a, b), c))
        m += 1
    return sorted(out, key=lambda t: (t[2], t[0]))


def collatz(n: int) -> list[int]:
    """The Collatz trajectory of n down to 1 (n -> n/2 if even, else 3n+1)."""
    if n < 1:
        raise ValueError("n must be positive")
    seq = [n]
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        seq.append(n)
    return seq


def collatz_length(limit: int) -> list[int]:
    """steps[k] = number of steps for k to reach 1, for k in 0..limit (memoised)."""
    steps = [0] * (limit + 1)
    for start in range(2, limit + 1):
        n, path = start, []
        # Walk until we reach 1 or a number whose length is already known.
        while n != 1 and not (n <= limit and steps[n]):
            path.append(n)
            n = n // 2 if n % 2 == 0 else 3 * n + 1
        base = steps[n] if n <= limit else 0
        for i, v in enumerate(reversed(path), start=1):
            if v <= limit:
                steps[v] = base + i
    return steps
