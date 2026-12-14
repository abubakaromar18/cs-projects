"""Modular arithmetic: the algebra of remainders.

Covers the extended Euclidean algorithm, inverses, the Chinese Remainder
Theorem, multiplicative order, primitive roots, quadratic residues
(Legendre/Jacobi symbols, Tonelli-Shanks square roots) and discrete
logarithms via baby-step giant-step.
"""

from __future__ import annotations

import math
from functools import reduce

from .arithmetic import euler_phi
from .primes import factorize, is_prime

__all__ = [
    "extended_gcd",
    "mod_inverse",
    "crt",
    "multiplicative_order",
    "primitive_root",
    "legendre",
    "jacobi",
    "sqrt_mod",
    "discrete_log",
    "power_table",
]


def extended_gcd(a: int, b: int) -> tuple[int, int, int]:
    """Return (g, x, y) with a*x + b*y == g == gcd(a, b)  (Bezout's identity).

    Iterative so it never hits Python's recursion limit on large inputs.
    """
    old_r, r = a, b
    old_x, x = 1, 0
    old_y, y = 0, 1
    while r:
        q = old_r // r
        old_r, r = r, old_r - q * r
        old_x, x = x, old_x - q * x
        old_y, y = y, old_y - q * y
    if old_r < 0:  # keep the gcd non-negative
        old_r, old_x, old_y = -old_r, -old_x, -old_y
    return old_r, old_x, old_y


def mod_inverse(a: int, m: int) -> int:
    """The x in [0, m) with a*x == 1 (mod m). Raises ValueError if gcd(a, m) != 1."""
    g, x, _ = extended_gcd(a % m, m)
    if g != 1:
        raise ValueError(f"{a} has no inverse mod {m} (gcd = {g})")
    return x % m


def crt(residues: list[int], moduli: list[int]) -> tuple[int, int]:
    """Solve x == r_i (mod m_i) for all i. Returns (x, lcm) with 0 <= x < lcm.

    Moduli need not be coprime; raises ValueError if the system is inconsistent.
    Each step merges two congruences into one using the extended gcd.
    """
    if len(residues) != len(moduli) or not moduli:
        raise ValueError("need equally many residues and moduli (at least one)")

    def merge(a: tuple[int, int], b: tuple[int, int]) -> tuple[int, int]:
        r1, m1 = a
        r2, m2 = b
        g, p, _ = extended_gcd(m1, m2)
        if (r2 - r1) % g:
            raise ValueError(f"no solution: x={r1} mod {m1} contradicts x={r2} mod {m2}")
        lcm = m1 // g * m2
        # x = r1 + m1 * t where m1*t == r2-r1 (mod m2)  =>  t = p*(r2-r1)/g
        t = (r2 - r1) // g * p % (m2 // g)
        return (r1 + m1 * t) % lcm, lcm

    return reduce(merge, ((r % m, m) for r, m in zip(residues, moduli)))


def multiplicative_order(a: int, n: int) -> int:
    """Smallest k >= 1 with a**k == 1 (mod n).

    By Lagrange's theorem the order divides phi(n), so we start at phi(n) and
    divide out prime factors while the power is still 1.
    """
    if math.gcd(a, n) != 1:
        raise ValueError(f"{a} is not a unit mod {n}")
    if n == 1:
        return 1
    order = euler_phi(n)
    for p in factorize(order):
        while order % p == 0 and pow(a, order // p, n) == 1:
            order //= p
    return order


def primitive_root(n: int) -> int | None:
    """Smallest generator of the multiplicative group mod n, or None if it isn't cyclic.

    Primitive roots exist only for n = 1, 2, 4, p**k and 2*p**k (p an odd prime).
    g is a generator iff g**(phi/q) != 1 for every prime q dividing phi(n).
    """
    if n in (1, 2):
        return n - 1 if n == 2 else 0
    if n == 4:
        return 3
    odd = n // 2 if n % 2 == 0 else n
    if n % 4 == 0 or len(factorize(odd)) != 1:
        return None
    phi = euler_phi(n)
    qs = list(factorize(phi))
    for g in range(2, n):
        if math.gcd(g, n) == 1 and all(pow(g, phi // q, n) != 1 for q in qs):
            return g
    return None  # pragma: no cover - unreachable for valid n


def legendre(a: int, p: int) -> int:
    """Legendre symbol (a/p) for odd prime p: 1 residue, -1 non-residue, 0 if p | a.

    Euler's criterion: (a/p) == a**((p-1)/2) (mod p).
    """
    if p < 3 or not is_prime(p):
        raise ValueError("p must be an odd prime")
    r = pow(a, (p - 1) // 2, p)
    return -1 if r == p - 1 else r


def jacobi(a: int, n: int) -> int:
    """Jacobi symbol (a/n) for odd n > 0, computed with quadratic reciprocity.

    Runs in O(log n) without factoring n - the same trick as Euclid's gcd.
    """
    if n <= 0 or n % 2 == 0:
        raise ValueError("n must be a positive odd integer")
    a %= n
    result = 1
    while a:
        while a % 2 == 0:
            a //= 2
            if n % 8 in (3, 5):  # (2/n) = -1 when n = +-3 mod 8
                result = -result
        a, n = n, a  # reciprocity flips the sign when both are 3 mod 4
        if a % 4 == 3 and n % 4 == 3:
            result = -result
        a %= n
    return result if n == 1 else 0


def sqrt_mod(a: int, p: int) -> int | None:
    """A square root of a modulo odd prime p (Tonelli-Shanks), or None if none exists.

    The other root is p - result.
    """
    a %= p
    if a == 0:
        return 0
    if legendre(a, p) != 1:
        return None
    if p % 4 == 3:  # the easy case: a**((p+1)/4) works directly
        return pow(a, (p + 1) // 4, p)
    # Write p-1 = q * 2**s with q odd and find a non-residue z.
    q, s = p - 1, 0
    while q % 2 == 0:
        q //= 2
        s += 1
    z = 2
    while legendre(z, p) != -1:
        z += 1
    m, c, t, r = s, pow(z, q, p), pow(a, q, p), pow(a, (q + 1) // 2, p)
    # Invariant: r*r == a*t (mod p). Shrink the order of t until t == 1.
    while t != 1:
        i, t2 = 0, t
        while t2 != 1:
            t2 = t2 * t2 % p
            i += 1
        b = pow(c, 1 << (m - i - 1), p)
        m, c, t, r = i, b * b % p, t * b * b % p, r * b % p
    return r


def discrete_log(g: int, h: int, n: int) -> int | None:
    """Smallest x >= 0 with g**x == h (mod n), via baby-step giant-step, or None.

    Time and memory O(sqrt(n)): store g**j for j < m, then step h * g**(-m*i).
    The hardness of this problem for large n underpins Diffie-Hellman.
    """
    g %= n
    h %= n
    if n == 1:
        return 0
    m = math.isqrt(n) + 1
    baby: dict[int, int] = {}
    e = 1
    for j in range(m):
        baby.setdefault(e, j)
        e = e * g % n
    # If g isn't invertible we can't take giant steps; fall back to a scan.
    if math.gcd(g, n) != 1:
        e = 1
        for x in range(2 * n):
            if e == h:
                return x
            e = e * g % n
        return None
    factor = pow(mod_inverse(g, n), m, n)
    gamma = h
    for i in range(m + 1):
        if gamma in baby:
            return i * m + baby[gamma]
        gamma = gamma * factor % n
    return None


def power_table(n: int) -> list[list[int]]:
    """Row a, column k holds a**k mod n for a in [0, n), k in [0, n). Handy for heatmaps."""
    return [[pow(a, k, n) for k in range(n)] for a in range(n)]
