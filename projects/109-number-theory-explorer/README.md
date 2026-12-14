# 109 · Number Theory Explorer

Four interactive **Jupyter notebooks** that explore elementary number theory: primes, modular
arithmetic, arithmetic functions, Diophantine equations and famous open problems. They are backed by
`ntx`, a small, pure-standard-library Python toolkit with 90 tests, so the notebooks can focus on
ideas and pictures rather than implementation.

| Notebook | What you explore |
|---|---|
| [`01_primes`](notebooks/01_primes.ipynb) | Sieve of Eratosthenes, π(x) vs x/ln x and Li(x), Ulam's spiral, record prime gaps, twin primes, Goldbach's comet, Carmichael numbers fooling Fermat but not Miller–Rabin, Pollard-rho factoring (2⁶⁷ − 1 in milliseconds) |
| [`02_modular_arithmetic`](notebooks/02_modular_arithmetic.ipynb) | Multiplication tables mod n, extended Euclid traces, the Chinese Remainder Theorem, orders and primitive roots, quadratic residues and reciprocity, Tonelli–Shanks, baby-step giant-step and a toy Diffie–Hellman |
| [`03_arithmetic_functions`](notebooks/03_arithmetic_functions.ipynb) | τ, σ, φ, μ; highly composite, perfect, abundant and amicable numbers; the 6/π² coprimality density; the Mertens function and its link to the Riemann Hypothesis |
| [`04_diophantine_and_sequences`](notebooks/04_diophantine_and_sequences.ipynb) | ax + by = c, continued fractions and why 355/113 ≈ π, Pell's equation (Fermat's n = 61 challenge), Pythagorean triples, the Collatz conjecture |

Cells that use `explore(...)` get **sliders** in JupyterLab when `ipywidgets` is installed. Without
widgets (on GitHub, in CI, in plain Python) the same cells run once with default values, so every
notebook is committed fully executed and renders with its plots on GitHub.

## Key CS and math concepts

- **Sieving**: Eratosthenes in O(n log log n) with C-speed slice assignment; a linear sieve for μ; an all-at-once φ sieve.
- **Probabilistic algorithms made deterministic**: Miller–Rabin with 13 fixed prime bases is exact for n < 3.3·10²⁴.
- **Randomised factoring**: Pollard's rho (Brent's variant) with batched gcds; ~√p steps by the birthday paradox.
- **Euclid's algorithm** and Bézout coefficients, iterative so it never hits the recursion limit; Lamé's Fibonacci worst case.
- **Group structure**: orders via Lagrange's theorem, primitive roots, cyclic groups (ℤ/nℤ)ˣ.
- **Quadratic residues**: Euler's criterion, the Jacobi symbol in O(log n) via reciprocity, Tonelli–Shanks square roots.
- **Time–memory trade-off**: baby-step giant-step discrete log in O(√n); why this hardness supports Diffie–Hellman.
- **Multiplicative functions** computed from factorisations; Möbius inversion and Gauss's φ identity checked numerically.
- **Exact arithmetic**: continued fractions with `fractions.Fraction`; integer-only √n expansion and Pell solver.
- **Memoisation**: Collatz stopping times for every n ≤ N, reusing known tails.
- **Reproducible notebooks**: notebook source lives in `build_notebooks.py` (clean diffs); tests check the `.ipynb` files match it and execute every one headlessly with `nbclient`.

## Layout

```
ntx/
  primes.py         sieve, prime_pi, nth_prime, Miller–Rabin, Pollard rho, factorize, gaps, twins, Goldbach
  modular.py        extended_gcd, mod_inverse, crt, order, primitive_root, legendre, jacobi, sqrt_mod, discrete_log
  arithmetic.py     divisors, tau, sigma_k, phi (+ sieve), mobius, mertens, perfect & amicable numbers
  diophantine.py    linear equations, continued fractions, convergents, Pell, Pythagorean triples, Collatz
  interactive.py    explore(): ipywidgets.interact with a headless fallback
  __main__.py       `python -m ntx` command-line interface
notebooks/          the four executed notebooks (generated)
build_notebooks.py  notebook source; regenerates and executes notebooks/
tests/              pytest: algorithms vs brute force and known values, CLI, notebook sync + execution
```

## Build, run, test

```bash
make install      # pip install -e ".[notebook,dev]"  (JupyterLab, ipywidgets, matplotlib, pytest, nbclient)
make lab          # open notebooks/ in JupyterLab with live sliders
make test         # 90 tests, including executing all four notebooks (~10 s)
make test-fast    # library tests only (<1 s)
make notebooks    # after editing build_notebooks.py: regenerate and re-execute the notebooks
```

The library itself needs only Python ≥ 3.10:

```python
>>> import ntx
>>> ntx.factorize(2**67 - 1)
{193707721: 1, 761838257287: 1}
>>> ntx.crt([2, 3, 2], [3, 5, 7])          # Sunzi's remainder problem
(23, 105)
>>> ntx.pell(61)
(1766319049, 226153980)
>>> ntx.sqrt_mod(2, 1_000_000_007) ** 2 % 1_000_000_007
2
```

## Example output

```
$ python -m ntx factor 600851475143 "2**64+1"
600851475143 = 71 * 839 * 1471 * 6857
18446744073709551617 = 274177 * 67280421310721

$ python -m ntx profile 360
n = 360 = 2^3 * 3^2 * 5
  divisors: [1, 2, 3, 4, 5, 6, 8, 9, 10, 12, 15, 18, 20, 24, 30, 36, 40, 45, 60, 72, 90, 120, 180, 360]
  tau=24 sigma=1170 phi=96 mu=0 (abundant)
```

From the notebooks:

```
x =    1000:  π(x) =   168   x/ln x =    144.8   Li(x) =    176.6
x =  100000:  π(x) =  9592   x/ln x =   8685.9   Li(x) =   9653.5

                         561  Fermat says prime: True    Miller–Rabin: False
                        1729  Fermat says prime: True    Miller–Rabin: False

π ≈ [3, 7, 15, 1, 292, 1]
         355/113  error 2.67e-07

longest below 30000: n = 26623 with 307 steps
```

The Diffie–Hellman cell is a classroom illustration with a 30-bit prime; it is not a cryptographic implementation.

## Possible extensions

- A segmented sieve to count primes up to 10¹⁰ in bounded memory, or the Meissel–Lehmer π(x) algorithm.
- Elliptic-curve arithmetic over 𝔽ₚ and Lenstra's ECM factoring; compare with Pollard rho.
- Pohlig–Hellman discrete logs when p − 1 is smooth, showing why safe primes matter.
- Gaussian integers and sums of two squares (Fermat's Christmas theorem) with a lattice plot.
- Plot the Riemann zeta function on the critical line and reconstruct π(x) from its zeros.
- A Voilà dashboard that turns the notebooks into a stand-alone web app.
