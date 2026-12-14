"""Prime numbers: sieves, primality testing and factorisation.

Three ideas live here, from simplest to cleverest:

* Sieve of Eratosthenes - cross off multiples, O(n log log n) time.
* Miller-Rabin - a probabilistic test that becomes *deterministic* for
  every n < 3.3 * 10**24 when run against a fixed set of prime bases.
* Pollard's rho - finds a factor of n in roughly O(n**(1/4)) steps using
  Floyd cycle detection on the map x -> x**2 + c (mod n).
"""

from __future__ import annotations

import math
import random
from collections import Counter
from typing import Iterator

__all__ = [
    "sieve",
    "primes_up_to",
    "prime_pi",
    "nth_prime",
    "is_prime",
    "next_prime",
    "pollard_rho",
    "factorize",
    "prime_gaps",
    "twin_primes",
    "goldbach_pairs",
]


def sieve(n: int) -> bytearray:
    """Return a bytearray ``flags`` of length n+1 where ``flags[k] == 1`` iff k is prime.

    Only odd multiples are crossed off from p*p onwards, because every smaller
    multiple of p already has a smaller prime factor.
    """
    if n < 1:
        return bytearray(max(n + 1, 0))
    flags = bytearray([1]) * (n + 1)
    flags[0] = flags[1] = 0
    for p in range(2, math.isqrt(n) + 1):
        if flags[p]:
            # Slice assignment does the crossing-off in C, which is ~50x faster
            # than a Python-level loop.
            flags[p * p :: p] = bytes(len(range(p * p, n + 1, p)))
    return flags


def primes_up_to(n: int) -> list[int]:
    """All primes p <= n, in increasing order."""
    return [i for i, flag in enumerate(sieve(n)) if flag]


def prime_pi(n: int) -> int:
    """The prime-counting function pi(n): how many primes are <= n."""
    return sum(sieve(n)) if n >= 2 else 0


def nth_prime(k: int) -> int:
    """The k-th prime, 1-indexed (nth_prime(1) == 2).

    Uses the bound p_k < k (ln k + ln ln k) for k >= 6 to size the sieve.
    """
    if k < 1:
        raise ValueError("k must be >= 1")
    if k < 6:
        return (2, 3, 5, 7, 11)[k - 1]
    limit = int(k * (math.log(k) + math.log(math.log(k)))) + 1
    return primes_up_to(limit)[k - 1]


# Deterministic Miller-Rabin bases: testing these 13 primes is proven correct
# for all n < 3,317,044,064,679,887,385,961,981 (about 3.3e24).
_MR_BASES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41)
_SMALL_PRIMES = _MR_BASES


def _is_strong_probable_prime(n: int, a: int, d: int, s: int) -> bool:
    """Single Miller-Rabin round: write n-1 = d * 2**s with d odd.

    If n is prime then either a**d == 1 or a**(d*2**r) == -1 for some r < s.
    A base a that fails both is a *witness* that n is composite.
    """
    x = pow(a, d, n)
    if x in (1, n - 1):
        return True
    for _ in range(s - 1):
        x = x * x % n
        if x == n - 1:
            return True
    return False


def is_prime(n: int, rounds: int = 20) -> bool:
    """Primality test. Exact for n < 3.3e24; above that, error < 4**-rounds."""
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    bases: tuple[int, ...] | list[int] = _MR_BASES
    if n >= 3_317_044_064_679_887_385_961_981:
        rng = random.Random(n)  # seeded: same answer every call
        bases = list(_MR_BASES) + [rng.randrange(2, n - 1) for _ in range(rounds)]
    return all(_is_strong_probable_prime(n, a, d, s) for a in bases)


def next_prime(n: int) -> int:
    """Smallest prime strictly greater than n."""
    candidate = max(n + 1, 2)
    while not is_prime(candidate):
        candidate += 1
    return candidate


def pollard_rho(n: int, seed: int = 1) -> int:
    """Return a non-trivial factor of composite n (Brent's variant of Pollard rho).

    The sequence x_{i+1} = x_i**2 + c mod n eventually cycles mod any prime
    p | n long before it cycles mod n (birthday paradox: ~sqrt(p) steps).
    When two values collide mod p, gcd(|x - y|, n) reveals p.
    """
    if n % 2 == 0:
        return 2
    if is_prime(n):
        raise ValueError(f"{n} is prime; it has no non-trivial factor")
    rng = random.Random(seed)
    while True:
        c = rng.randrange(1, n)
        y = rng.randrange(0, n)
        m, g, r, q = 128, 1, 1, 1
        x = ys = y
        while g == 1:
            x = y
            for _ in range(r):
                y = (y * y + c) % n
            k = 0
            while k < r and g == 1:
                ys = y
                # Batch m gcds into one by multiplying the differences together.
                for _ in range(min(m, r - k)):
                    y = (y * y + c) % n
                    q = q * abs(x - y) % n
                g = math.gcd(q, n)
                k += m
            r *= 2
        if g == n:
            # The batch overshot; redo it one step at a time.
            g = 1
            while g == 1:
                ys = (ys * ys + c) % n
                g = math.gcd(abs(x - ys), n)
        if g != n:
            return g
        # Unlucky c: the cycle closed mod n itself. Try another constant.


def factorize(n: int) -> dict[int, int]:
    """Prime factorisation as {prime: exponent}. factorize(1) == {}.

    Small primes are stripped by trial division, the rest is split recursively
    with Pollard rho until every piece passes Miller-Rabin.
    """
    if n < 1:
        raise ValueError("factorize expects a positive integer")
    factors: Counter[int] = Counter()
    for p in _TRIAL_PRIMES:
        if p * p > n:
            break
        while n % p == 0:
            factors[p] += 1
            n //= p
    stack = [n] if n > 1 else []
    while stack:
        m = stack.pop()
        if is_prime(m):
            factors[m] += 1
        else:
            d = pollard_rho(m)
            stack.extend((d, m // d))
    return dict(sorted(factors.items()))


# Computed once at import: re-sieving on every factorize() call dominated runtime.
_TRIAL_PRIMES = tuple(primes_up_to(1000))


def prime_gaps(n: int) -> list[tuple[int, int]]:
    """(p, gap) for each consecutive pair of primes <= n, where gap = next_p - p."""
    ps = primes_up_to(n)
    return [(a, b - a) for a, b in zip(ps, ps[1:])]


def twin_primes(n: int) -> Iterator[tuple[int, int]]:
    """Pairs (p, p+2) with both prime and p+2 <= n."""
    flags = sieve(n)
    for p in range(3, n - 1):
        if flags[p] and flags[p + 2]:
            yield (p, p + 2)


def goldbach_pairs(n: int) -> list[tuple[int, int]]:
    """All ways to write even n >= 4 as p + q with primes p <= q.

    Goldbach's conjecture (1742, still open) says this list is never empty.
    """
    if n < 4 or n % 2:
        raise ValueError("n must be an even integer >= 4")
    flags = sieve(n)
    return [(p, n - p) for p in range(2, n // 2 + 1) if flags[p] and flags[n - p]]
