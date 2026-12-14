"""ntx - a small, dependency-free number-theory toolkit that powers the notebooks.

Every function is pure Python (standard library only), so the notebooks can
focus on exploring ideas rather than on implementation details.
"""

from .arithmetic import (
    amicable_pairs,
    classify,
    divisors,
    euler_phi,
    mertens,
    mobius,
    num_divisors,
    perfect_numbers,
    phi_sieve,
    sigma,
)
from .diophantine import (
    collatz,
    collatz_length,
    continued_fraction,
    convergents,
    pell,
    pythagorean_triples,
    solve_linear,
    sqrt_continued_fraction,
)
from .interactive import explore
from .modular import (
    crt,
    discrete_log,
    extended_gcd,
    jacobi,
    legendre,
    mod_inverse,
    multiplicative_order,
    power_table,
    primitive_root,
    sqrt_mod,
)
from .primes import (
    factorize,
    goldbach_pairs,
    is_prime,
    next_prime,
    nth_prime,
    pollard_rho,
    prime_gaps,
    prime_pi,
    primes_up_to,
    sieve,
    twin_primes,
)

__version__ = "0.1.0"
__all__ = [name for name in dir() if not name.startswith("_")]
