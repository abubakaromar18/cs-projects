"""Prime sieves, Miller-Rabin and Pollard rho, checked against brute force."""

import math
import random

import pytest

from ntx import (
    factorize, goldbach_pairs, is_prime, next_prime, nth_prime, pollard_rho,
    prime_gaps, prime_pi, primes_up_to, sieve, twin_primes,
)


def brute_is_prime(n):
    return n >= 2 and all(n % d for d in range(2, math.isqrt(n) + 1))


def test_sieve_matches_brute_force():
    flags = sieve(2000)
    assert [i for i in range(2001) if flags[i]] == [i for i in range(2001) if brute_is_prime(i)]


@pytest.mark.parametrize("n", [-5, 0, 1])
def test_sieve_tiny(n):
    assert primes_up_to(n) == []


@pytest.mark.parametrize("n, expected", [(10, 4), (100, 25), (1000, 168), (10**6, 78498)])
def test_prime_pi_known_values(n, expected):
    assert prime_pi(n) == expected


@pytest.mark.parametrize("k, p", [(1, 2), (5, 11), (6, 13), (100, 541), (10_000, 104_729)])
def test_nth_prime(k, p):
    assert nth_prime(k) == p


def test_nth_prime_rejects_zero():
    with pytest.raises(ValueError):
        nth_prime(0)


def test_is_prime_agrees_with_sieve():
    flags = sieve(20_000)
    assert all(is_prime(n) == bool(flags[n]) for n in range(20_001))


@pytest.mark.parametrize("n", [561, 1105, 1729, 2465, 41041, 3215031751, 3825123056546413051])
def test_carmichael_and_strong_pseudoprimes_are_composite(n):
    # These fool Fermat's test (or several Miller-Rabin bases) but not our base set.
    assert not is_prime(n)


@pytest.mark.parametrize("p", [2**31 - 1, 2**61 - 1, 2**89 - 1, 2**127 - 1, 10**18 + 9])
def test_large_primes(p):
    assert is_prime(p)


def test_next_prime():
    assert [next_prime(n) for n in (-3, 0, 2, 13, 89)] == [2, 2, 3, 17, 97]


def test_factorize_roundtrip_random():
    rng = random.Random(109)
    for _ in range(200):
        n = rng.randrange(1, 10**12)
        f = factorize(n)
        assert math.prod(p**e for p, e in f.items()) == n
        assert all(is_prime(p) for p in f)


def test_factorize_semiprime_needs_rho():
    p, q = 1_000_003, 999_999_000_001
    assert factorize(p * q) == {p: 1, q: 1}
    assert factorize(2**67 - 1) == {193707721: 1, 761838257287: 1}  # Cole, 1903


def test_factorize_edge_cases():
    assert factorize(1) == {}
    assert factorize(1024) == {2: 10}
    with pytest.raises(ValueError):
        factorize(0)


def test_pollard_rho_rejects_primes():
    with pytest.raises(ValueError):
        pollard_rho(101)
    assert 10403 % pollard_rho(10403) == 0  # 101 * 103


def test_gaps_twins_goldbach():
    assert prime_gaps(13) == [(2, 1), (3, 2), (5, 2), (7, 4), (11, 2)]
    assert list(twin_primes(45)) == [(3, 5), (5, 7), (11, 13), (17, 19), (29, 31), (41, 43)]
    assert goldbach_pairs(28) == [(5, 23), (11, 17)]
    assert all(goldbach_pairs(n) for n in range(4, 3000, 2))
    with pytest.raises(ValueError):
        goldbach_pairs(9)
