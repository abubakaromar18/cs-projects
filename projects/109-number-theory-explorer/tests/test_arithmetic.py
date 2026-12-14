"""Arithmetic functions vs. naive definitions."""

import math

import pytest

from ntx import (
    amicable_pairs, classify, divisors, euler_phi, mertens, mobius, num_divisors,
    perfect_numbers, phi_sieve, sigma,
)

N = 600


def naive_divisors(n):
    return [d for d in range(1, n + 1) if n % d == 0]


def test_divisors_and_sigma():
    for n in range(1, N):
        ds = naive_divisors(n)
        assert divisors(n) == ds
        assert num_divisors(n) == len(ds) == sigma(n, 0)
        assert sigma(n) == sum(ds)
        assert sigma(n, 2) == sum(d * d for d in ds)


def test_phi_both_ways():
    table = phi_sieve(N)
    for n in range(1, N + 1):
        expected = sum(1 for a in range(1, n + 1) if math.gcd(a, n) == 1)
        assert euler_phi(n) == table[n] == expected


def test_gauss_divisor_sum_of_phi():
    # sum_{d | n} phi(d) = n
    assert all(sum(euler_phi(d) for d in divisors(n)) == n for n in range(1, 300))


def test_mobius_inversion_identity():
    # sum_{d | n} mu(d) = [n == 1]
    assert all(sum(mobius(d) for d in divisors(n)) == (n == 1) for n in range(1, 300))


def test_mertens_against_mobius():
    m = mertens(N)
    assert m[0] == 0 and m[1] == 1
    running = 0
    for k in range(1, N + 1):
        running += mobius(k)
        assert m[k] == running
    assert mertens(10) == [0, 1, 0, -1, -1, -2, -1, -2, -2, -2, -1]


@pytest.mark.parametrize("n, kind", [(6, "perfect"), (12, "abundant"), (8, "deficient"), (1, "deficient")])
def test_classify(n, kind):
    assert classify(n) == kind


def test_perfect_and_amicable():
    assert perfect_numbers(10**4) == [6, 28, 496, 8128]
    assert perfect_numbers(10**8)[-1] == 33_550_336
    assert amicable_pairs(3000) == [(220, 284), (1184, 1210), (2620, 2924)]
