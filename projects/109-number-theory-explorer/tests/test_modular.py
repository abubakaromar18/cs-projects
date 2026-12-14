"""Modular arithmetic: Bezout, CRT, orders, residues, discrete logs."""

import math
import random

import pytest

from ntx import (
    crt, discrete_log, extended_gcd, jacobi, legendre, mod_inverse,
    multiplicative_order, power_table, primitive_root, primes_up_to, sqrt_mod,
)


def test_extended_gcd_bezout():
    rng = random.Random(1)
    for _ in range(500):
        a, b = rng.randrange(-10**9, 10**9), rng.randrange(-10**9, 10**9)
        g, x, y = extended_gcd(a, b)
        assert g == math.gcd(a, b) and a * x + b * y == g


def test_mod_inverse():
    assert mod_inverse(3, 11) == 4
    assert mod_inverse(-3, 11) == 7
    assert all(a * mod_inverse(a, 97) % 97 == 1 for a in range(1, 97))
    with pytest.raises(ValueError):
        mod_inverse(6, 9)


def test_crt_classic_sunzi():
    # "3 left over by threes, 2 by fives, 2 by sevens" - Sunzi Suanjing, ~400 AD
    assert crt([2, 3, 2], [3, 5, 7]) == (23, 105)


def test_crt_non_coprime_moduli():
    assert crt([2, 4], [6, 8]) == (20, 24)
    with pytest.raises(ValueError):
        crt([1, 2], [4, 6])
    with pytest.raises(ValueError):
        crt([], [])


def test_crt_random_systems():
    rng = random.Random(2)
    for _ in range(200):
        ms = [rng.randrange(2, 60) for _ in range(3)]
        x = rng.randrange(0, math.lcm(*ms))
        assert crt([x % m for m in ms], ms) == (x, math.lcm(*ms))


def test_multiplicative_order():
    for n in (7, 12, 35, 97):
        for a in range(1, n):
            if math.gcd(a, n) == 1:
                k = multiplicative_order(a, n)
                assert pow(a, k, n) == 1 % n
                assert all(pow(a, j, n) != 1 for j in range(1, k))
    with pytest.raises(ValueError):
        multiplicative_order(2, 4)


@pytest.mark.parametrize("n, g", [(2, 1), (4, 3), (7, 3), (9, 2), (10, 3), (23, 5), (41, 6), (50, 3)])
def test_primitive_root_exists(n, g):
    assert primitive_root(n) == g


@pytest.mark.parametrize("n", [8, 12, 15, 21, 24, 100])
def test_primitive_root_missing(n):
    assert primitive_root(n) is None


def test_legendre_matches_brute_force():
    for p in primes_up_to(60)[1:]:
        squares = {x * x % p for x in range(1, p)}
        for a in range(p):
            expected = 0 if a == 0 else (1 if a in squares else -1)
            assert legendre(a, p) == expected
    with pytest.raises(ValueError):
        legendre(3, 9)


def test_jacobi_equals_product_of_legendre():
    for n in range(3, 200, 2):
        f, m, ps = 2, n, []
        while m > 1:
            f += 1
            while m % f == 0:
                ps.append(f)
                m //= f
        for a in range(0, 50):
            assert jacobi(a, n) == math.prod(legendre(a, p) for p in ps)
    with pytest.raises(ValueError):
        jacobi(1, 4)


def test_sqrt_mod_all_residues():
    for p in (3, 5, 13, 17, 41, 97, 7919, 1_000_000_007):
        for a in random.Random(p).sample(range(1, p), min(p - 1, 40)):
            r = sqrt_mod(a, p)
            if legendre(a, p) == 1:
                assert r * r % p == a
            else:
                assert r is None
    assert sqrt_mod(0, 13) == 0


def test_discrete_log():
    assert discrete_log(3, 13, 17) == 4
    assert discrete_log(2, 1, 11) == 0
    p, g = 1_000_003, 2
    for x in (0, 1, 12345, 999_999):
        assert pow(g, discrete_log(g, pow(g, x, p), p), p) == pow(g, x, p)
    assert discrete_log(2, 3, 7) is None  # 2 only generates {1, 2, 4}
    assert discrete_log(2, 4, 8) == 2     # non-invertible base fallback
    assert discrete_log(2, 3, 8) is None


def test_power_table_shape():
    t = power_table(5)
    assert len(t) == 5 and t[2] == [1, 2, 4, 3, 1]
