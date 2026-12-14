"""Arithmetic functions: functions on the positive integers built from factorisations.

Most of them are *multiplicative* - f(ab) = f(a) f(b) whenever gcd(a, b) = 1 -
so each one is computed from the prime factorisation in a single pass.
"""

from __future__ import annotations

from itertools import product
from math import prod

from .primes import factorize, sieve

__all__ = [
    "divisors",
    "num_divisors",
    "sigma",
    "euler_phi",
    "mobius",
    "mertens",
    "phi_sieve",
    "classify",
    "perfect_numbers",
    "amicable_pairs",
]


def divisors(n: int) -> list[int]:
    """Every positive divisor of n, sorted. Built from the factorisation, not trial division."""
    f = factorize(n)
    powers = [[p**e for e in range(k + 1)] for p, k in f.items()]
    return sorted(prod(combo) for combo in product(*powers))


def num_divisors(n: int) -> int:
    """tau(n) = prod(e_i + 1) over n = prod(p_i ** e_i)."""
    return prod(e + 1 for e in factorize(n).values())


def sigma(n: int, k: int = 1) -> int:
    """sigma_k(n) = sum of d**k over divisors d of n. sigma(n) is the plain divisor sum."""
    if k == 0:
        return num_divisors(n)
    return prod((p ** (k * (e + 1)) - 1) // (p**k - 1) for p, e in factorize(n).items())


def euler_phi(n: int) -> int:
    """Euler's totient: how many 1 <= a <= n are coprime to n. phi(n) = n * prod(1 - 1/p)."""
    result = n
    for p in factorize(n):
        result -= result // p
    return result


def mobius(n: int) -> int:
    """Mobius mu(n): 0 if n has a squared prime factor, else (-1)**(number of primes)."""
    f = factorize(n)
    if any(e > 1 for e in f.values()):
        return 0
    return -1 if len(f) % 2 else 1


def mertens(n: int) -> list[int]:
    """Running sums M(k) = mu(1) + ... + mu(k) for k = 0..n (computed with a linear sieve)."""
    mu = [1] * (n + 1)
    if n >= 0:
        mu[0] = 0
    is_comp = bytearray(n + 1)
    primes: list[int] = []
    for i in range(2, n + 1):
        if not is_comp[i]:
            primes.append(i)
            mu[i] = -1
        for p in primes:
            if i * p > n:
                break
            is_comp[i * p] = 1
            if i % p == 0:
                mu[i * p] = 0
                break
            mu[i * p] = -mu[i]
    out, total = [], 0
    for v in mu:
        total += v
        out.append(total)
    return out


def phi_sieve(n: int) -> list[int]:
    """phi(k) for every k in 0..n at once - O(n log log n), much faster than n factorisations."""
    phi = list(range(n + 1))
    flags = sieve(n)
    for p in range(2, n + 1):
        if flags[p]:
            for m in range(p, n + 1, p):
                phi[m] -= phi[m] // p
    return phi


def classify(n: int) -> str:
    """'perfect', 'abundant' or 'deficient' by comparing the proper-divisor sum with n."""
    s = sigma(n) - n
    if s == n:
        return "perfect"
    return "abundant" if s > n else "deficient"


def perfect_numbers(limit: int) -> list[int]:
    """Perfect numbers <= limit via Euclid-Euler: 2**(p-1) * (2**p - 1) with 2**p - 1 prime."""
    from .primes import is_prime

    out, p = [], 2
    while (2 ** (p - 1)) * (2**p - 1) <= limit:
        if is_prime(2**p - 1):
            out.append(2 ** (p - 1) * (2**p - 1))
        p += 1
    return out


def amicable_pairs(limit: int) -> list[tuple[int, int]]:
    """Pairs a < b <= limit where each is the sum of the other's proper divisors."""
    s = [0] * (limit + 1)
    for d in range(1, limit // 2 + 1):
        for m in range(2 * d, limit + 1, d):
            s[m] += d
    return [(a, s[a]) for a in range(2, limit + 1) if a < s[a] <= limit and s[s[a]] == a]
