"""Generate the notebooks in notebooks/ from the cell definitions below.

Keeping notebook *source* in a plain .py file gives clean diffs and reviewable
history; the .ipynb files are build output. Run:

    python build_notebooks.py            # write unexecuted notebooks
    python build_notebooks.py --execute  # also run them and save outputs (plots, tables)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent
OUT = HERE / "notebooks"

SETUP = """\
%matplotlib inline
import sys, pathlib
sys.path.insert(0, str(pathlib.Path.cwd().parent))  # make `ntx` importable from notebooks/
import math
import matplotlib.pyplot as plt
import ntx
from ntx import explore
plt.rcParams.update({"figure.figsize": (7, 3.6), "figure.dpi": 72, "axes.grid": True, "grid.alpha": 0.3})"""

WIDGET_NOTE = (
    "> **Interactive cells** use `explore(...)`. In JupyterLab with `ipywidgets` installed they "
    "show sliders; elsewhere they run once with default values."
)

NOTEBOOKS: dict[str, list[tuple[str, str]]] = {}

# ---------------------------------------------------------------------------
NOTEBOOKS["01_primes"] = [
    ("md", """\
# 1 · Primes

Primes are the atoms of the integers: every n > 1 factors into primes in exactly one way
(the *Fundamental Theorem of Arithmetic*). This notebook asks three questions:

1. **How do we find them?** — the Sieve of Eratosthenes.
2. **How are they distributed?** — the Prime Number Theorem, gaps, Ulam's spiral.
3. **How do we test and factor huge numbers?** — Miller–Rabin and Pollard's rho.

""" + WIDGET_NOTE),
    ("code", SETUP),
    ("md", """\
## The Sieve of Eratosthenes

Write 2..n, then repeatedly circle the next uncrossed number and cross off its multiples.
Two optimisations make it fast: start crossing at p² (smaller multiples were already hit),
and stop once p² > n. Total work is O(n log log n)."""),
    ("code", """\
def show_sieve(n=100):
    flags = ntx.sieve(n)
    cols = 10
    for row in range(0, n + 1, cols):
        print(" ".join(f"{k:>4}" if flags[k] else "   ·" for k in range(row, min(row + cols, n + 1))))
    print(f"\\n{ntx.prime_pi(n)} primes up to {n}")

explore(show_sieve, n={"range": (10, 400, 10), "value": 100})"""),
    ("md", """\
## How many primes? The Prime Number Theorem

π(x) counts primes ≤ x. Gauss guessed, and Hadamard & de la Vallée Poussin proved (1896), that
π(x) ~ x / ln x. The *logarithmic integral* Li(x) = ∫₂ˣ dt / ln t is a far better fit."""),
    ("code", """\
N = 100_000
flags = ntx.sieve(N)
xs = list(range(2, N + 1, 250))
running = [0] * (N + 1)          # running[x] = π(x)
for k in range(1, N + 1):
    running[k] = running[k - 1] + flags[k]

def li(x, steps=2000):  # trapezoid rule is plenty accurate for a picture
    h = (x - 2) / steps
    return h * (sum(1 / math.log(2 + i * h) for i in range(1, steps)) + (1 / math.log(2) + 1 / math.log(x)) / 2)

plt.plot(xs, [running[x] for x in xs], label="π(x)", lw=2)
plt.plot(xs, [x / math.log(x) for x in xs], "--", label="x / ln x")
plt.plot(xs, [li(x, 200) for x in xs], ":", label="Li(x)")
plt.xlabel("x"); plt.legend(); plt.title("Counting primes"); plt.show()

for x in (10**3, 10**4, 10**5):
    print(f"x = {x:>7}:  π(x) = {running[x]:>5}   x/ln x = {x / math.log(x):8.1f}   Li(x) = {li(x):8.1f}")"""),
    ("md", """\
## Ulam's spiral

Write the integers in a square spiral and mark the primes. Diagonal streaks appear, because
many quadratic polynomials like 4n² − 2n + 41 are unusually rich in primes."""),
    ("code", """\
def ulam(size=151):
    grid = [[0] * size for _ in range(size)]
    flags = ntx.sieve(size * size)
    x = y = size // 2
    dx, dy, n, step = 1, 0, 1, 1
    while n <= size * size:
        for _ in range(2):              # each step length is used twice: right/up, left/down...
            for _ in range(step):
                if 0 <= x < size and 0 <= y < size:
                    grid[y][x] = flags[n]
                n += 1
                x, y = x + dx, y + dy
            dx, dy = -dy, dx           # turn left
        step += 1
    plt.figure(figsize=(5, 5))
    plt.imshow(grid, cmap="binary", interpolation="nearest")
    plt.axis("off"); plt.title(f"Ulam spiral, {size}×{size}"); plt.show()

explore(ulam, size={"range": (51, 301, 10), "value": 151})"""),
    ("md", """\
## Gaps and twins

Average gap near x is about ln x, but gaps fluctuate wildly. Twin primes (gap 2) seem to go on
forever — that is the **Twin Prime Conjecture**, still unproven (Zhang, 2013, showed gaps < 70 million
occur infinitely often; now < 246)."""),
    ("code", """\
gaps = ntx.prime_gaps(200_000)
plt.scatter([p for p, _ in gaps], [g for _, g in gaps], s=1, alpha=0.4)
plt.xlabel("p"); plt.ylabel("gap to next prime"); plt.title("Prime gaps up to 200,000"); plt.show()

record, maximal = 0, []
for p, g in gaps:
    if g > record:
        record = g
        maximal.append((p, g))
print("Record gaps (p, gap):", maximal)
print("Twin pairs below 200,000:", sum(1 for _ in ntx.twin_primes(200_000)))"""),
    ("md", """\
## Goldbach's comet

Every even number ≥ 4 seems to be a sum of two primes (Goldbach, 1742; verified to 4·10¹⁸).
Plotting *how many* ways gives a widening "comet"."""),
    ("code", """\
def goldbach(limit=4000):
    evens = list(range(4, limit + 1, 2))
    counts = [len(ntx.goldbach_pairs(n)) for n in evens]
    plt.scatter(evens, counts, s=2, c=[n % 3 == 0 for n in evens], cmap="coolwarm")
    plt.xlabel("n"); plt.ylabel("# of p + q = n"); plt.title("Goldbach's comet"); plt.show()
    print("Fewest representations above 100:", min(zip(counts[49:], evens[49:])))

explore(goldbach, limit={"range": (1000, 10000, 500), "value": 4000})"""),
    ("md", """\
## Testing big numbers: Fermat fails, Miller–Rabin doesn't

Fermat's little theorem says aᵖ⁻¹ ≡ 1 (mod p) for prime p. **Carmichael numbers** like
561 = 3·11·17 satisfy it for every coprime a — they lie. Miller–Rabin adds a check on square
roots of 1 that catches them; with 13 fixed prime bases it is exact below 3.3·10²⁴."""),
    ("code", """\
for n in (561, 1105, 1729, 2**61 - 1, 2**89 - 1, 3825123056546413051):
    fermat = all(pow(a, n - 1, n) == 1 for a in range(2, 50) if math.gcd(a, n) == 1)
    print(f"{n:>28}  Fermat says prime: {fermat!s:5}   Miller–Rabin: {ntx.is_prime(n)}")"""),
    ("md", """\
## Factoring with Pollard's rho

Trial division needs √n steps; Pollard's rho finds a factor p in about √p steps by waiting for the
pseudo-random walk x ↦ x² + c (mod n) to repeat *modulo p* (the birthday paradox).
In 1903 Frank Cole spent "three years of Sundays" factoring 2⁶⁷ − 1 by hand."""),
    ("code", """\
import time
for n in (600851475143, 2**64 + 1, 2**67 - 1, 1_000_003 * 999_999_000_001, 10**30 + 57):
    t = time.perf_counter()
    f = ntx.factorize(n)
    ms = (time.perf_counter() - t) * 1000
    print(f"{n} = {' × '.join(f'{p}^{e}' if e > 1 else str(p) for p, e in f.items())}   ({ms:.0f} ms)")"""),
]

# ---------------------------------------------------------------------------
NOTEBOOKS["02_modular_arithmetic"] = [
    ("md", """\
# 2 · Modular arithmetic

"Clock arithmetic" — working with remainders — is the engine behind hashing, checksums and
public-key cryptography. We'll see inverses, the Chinese Remainder Theorem, the cyclic structure
of (ℤ/nℤ)ˣ, square roots mod p and the discrete-log problem.

""" + WIDGET_NOTE),
    ("code", SETUP),
    ("md", """\
## Multiplication tables mod n

Row a, column b holds a·b mod n. When n is prime every non-zero row is a permutation —
that is exactly the statement that every non-zero a has an inverse. Try a composite n."""),
    ("code", """\
def mult_table(n=13):
    table = [[a * b % n for b in range(n)] for a in range(n)]
    plt.figure(figsize=(4.5, 4.5))
    plt.imshow(table, cmap="viridis"); plt.title(f"a·b mod {n}"); plt.xlabel("b"); plt.ylabel("a"); plt.show()
    units = [a for a in range(1, n) if math.gcd(a, n) == 1]
    print(f"units mod {n}: {units}  (φ({n}) = {ntx.euler_phi(n)})")
    print("inverses:", {a: ntx.mod_inverse(a, n) for a in units})

explore(mult_table, n={"range": (2, 40), "value": 13})"""),
    ("md", """\
## Extended Euclid and Bézout

`extended_gcd(a, b)` returns g, x, y with ax + by = g. Watching the remainders shrink shows why it
takes only O(log min(a, b)) steps (worst case: consecutive Fibonacci numbers — Lamé, 1844)."""),
    ("code", """\
def euclid_trace(a, b):
    while b:
        print(f"{a:>6} = {a // b:>3} × {b:>5} + {a % b}")
        a, b = b, a % b
    return a

print("gcd =", euclid_trace(1071, 462))
g, x, y = ntx.extended_gcd(1071, 462)
print(f"1071·({x}) + 462·({y}) = {g}")
print()
print("Fibonacci worst case:", euclid_trace(89, 55))"""),
    ("md", """\
## The Chinese Remainder Theorem

*"There is an unknown number; counted by threes 2 remain, by fives 3 remain, by sevens 2 remain."*
— Sunzi Suanjing, c. 400 AD. When the moduli are coprime there is exactly one answer mod their
product. Our `crt` also handles non-coprime moduli and reports contradictions."""),
    ("code", """\
print("Sunzi:", ntx.crt([2, 3, 2], [3, 5, 7]))
print("non-coprime:", ntx.crt([2, 4], [6, 8]))
try:
    ntx.crt([1, 2], [4, 6])
except ValueError as e:
    print("inconsistent:", e)

# CRT as a coordinate system: n <-> (n mod 3, n mod 5) is a bijection on 0..14
print({n: (n % 3, n % 5) for n in range(15)})"""),
    ("md", """\
## Orders and primitive roots

The *order* of a mod n is the smallest k with aᵏ ≡ 1. A **primitive root** has order φ(n), so its
powers hit every unit — the group is cyclic. That only happens for n = 1, 2, 4, pᵏ, 2pᵏ.
The heatmap shows aᵏ mod p: rows of primitive roots contain every colour before repeating."""),
    ("code", """\
def powers(p=19):
    t = ntx.power_table(p)
    plt.figure(figsize=(5, 4.5))
    plt.imshow([row[1:] for row in t[1:]], cmap="twilight", extent=(0.5, p - 0.5, p - 0.5, 0.5))
    plt.xlabel("k"); plt.ylabel("a"); plt.title(f"a^k mod {p}"); plt.colorbar(shrink=0.8); plt.show()
    if math.gcd(2, p) == 1 or p == 2:
        orders = {a: ntx.multiplicative_order(a, p) for a in range(1, p) if math.gcd(a, p) == 1}
        print("orders:", orders)
    print("smallest primitive root:", ntx.primitive_root(p))

explore(powers, p={"range": (3, 61), "value": 19})"""),
    ("code", """\
print("n with a primitive root (≤ 60):", [n for n in range(1, 61) if ntx.primitive_root(n) is not None])"""),
    ("md", """\
## Quadratic residues

Which numbers are perfect squares mod p? Exactly half of the non-zero ones. The Legendre symbol
(a/p) records the answer, and Euler's criterion computes it with one modular power.
Tonelli–Shanks then finds the actual root."""),
    ("code", """\
p = 23
residues = sorted({x * x % p for x in range(1, p)})
print(f"squares mod {p}:", residues)
print("Legendre symbols:", [ntx.legendre(a, p) for a in range(1, p)])
for a in residues[:5]:
    r = ntx.sqrt_mod(a, p)
    print(f"√{a} ≡ ±{r} (mod {p})   check: {r}² = {r * r % p}")

big = 1_000_000_007
r = ntx.sqrt_mod(2, big)
print(f"\\n√2 mod {big} = {r}  ({r * r % big})")"""),
    ("code", """\
# Quadratic reciprocity, visually: for odd primes p, q, (p/q)(q/p) = -1 exactly when both are 3 mod 4.
ps = ntx.primes_up_to(80)[1:]
grid = [[ntx.legendre(p, q) if p != q else 0 for p in ps] for q in ps]
plt.figure(figsize=(5, 5))
plt.imshow(grid, cmap="bwr"); plt.xticks(range(len(ps)), ps, rotation=90, fontsize=7)
plt.yticks(range(len(ps)), ps, fontsize=7); plt.title("(p / q): red = residue, blue = non-residue"); plt.show()"""),
    ("md", """\
## Discrete logarithms and a toy Diffie–Hellman

Computing gˣ mod p is fast; recovering x from gˣ is the **discrete log problem**. Baby-step
giant-step solves it in O(√p) time and memory — fine for p ≈ 10¹², hopeless for 2048-bit p.
That asymmetry lets two parties agree on a secret in public.

*Educational only: real key exchange uses vetted libraries and ~2048-bit groups or elliptic curves.*"""),
    ("code", """\
import random
p = 1_000_000_007            # prime; tiny by cryptographic standards
g = ntx.primitive_root(p)
rng = random.Random(109)
a, b = rng.randrange(2, p - 1), rng.randrange(2, p - 1)   # private keys
A, B = pow(g, a, p), pow(g, b, p)                          # public values
print(f"g = {g}, Alice sends {A}, Bob sends {B}")
print("shared secret equal:", pow(B, a, p) == pow(A, b, p))

import time
t = time.perf_counter()
recovered = ntx.discrete_log(g, A, p)
print(f"eavesdropper recovers a = {recovered} in {time.perf_counter() - t:.2f}s (correct: {recovered == a})")"""),
]

# ---------------------------------------------------------------------------
NOTEBOOKS["03_arithmetic_functions"] = [
    ("md", """\
# 3 · Arithmetic functions

Functions like τ(n) (number of divisors), σ(n) (sum of divisors), φ(n) (Euler's totient) and
μ(n) (Möbius) are **multiplicative**: f(ab) = f(a)f(b) when gcd(a, b) = 1. So each is computed
straight from the prime factorisation — and their plots are full of structure.

""" + WIDGET_NOTE),
    ("code", SETUP),
    ("code", """\
def profile(n=360):
    print(f"n = {n} = " + " · ".join(f"{p}^{e}" if e > 1 else str(p) for p, e in ntx.factorize(n).items()))
    print("divisors:", ntx.divisors(n))
    print(f"τ = {ntx.num_divisors(n)},  σ = {ntx.sigma(n)},  φ = {ntx.euler_phi(n)},  μ = {ntx.mobius(n)},  {ntx.classify(n)}")

explore(profile, n={"range": (1, 5000), "value": 360})"""),
    ("md", """\
## Euler's totient

φ(n) counts 1 ≤ a ≤ n with gcd(a, n) = 1. Primes sit on the top line φ(p) = p − 1; other rays are
n·(1 − 1/p)(1 − 1/q)… for fixed sets of prime factors. `phi_sieve` computes all values at once."""),
    ("code", """\
N = 3000
phi = ntx.phi_sieve(N)
plt.scatter(range(1, N + 1), phi[1:], s=1)
plt.xlabel("n"); plt.ylabel("φ(n)"); plt.title("Euler's totient"); plt.show()

# The probability two random integers are coprime is 6/π² ≈ 0.6079:
print("Σφ(k) / (N²/2) =", round(sum(phi[1:]) / (N * N / 2), 4), "  6/π² =", round(6 / math.pi**2, 4))"""),
    ("md", """\
## Divisors, abundance and perfect numbers

A number is **perfect** when its proper divisors sum to itself (6 = 1 + 2 + 3), **abundant** when the
sum exceeds it. Euclid showed 2ᵖ⁻¹(2ᵖ − 1) is perfect whenever 2ᵖ − 1 is prime; Euler showed every even
perfect number has this form. Whether an odd one exists is open."""),
    ("code", """\
def divisor_plot(limit=1000):
    ns = range(1, limit + 1)
    taus = [ntx.num_divisors(n) for n in ns]
    plt.scatter(ns, taus, s=2)
    plt.xlabel("n"); plt.ylabel("τ(n)"); plt.title("Number of divisors"); plt.show()
    champs, best = [], 0
    for n, t in zip(ns, taus):
        if t > best:
            best = t; champs.append(n)
    print("highly composite numbers:", champs)
    kinds = [ntx.classify(n) for n in ns]
    print({k: kinds.count(k) for k in ("deficient", "abundant", "perfect")})

explore(divisor_plot, limit={"range": (100, 5000, 100), "value": 1000})"""),
    ("code", """\
print("perfect numbers below 10^12:", ntx.perfect_numbers(10**12))
print("amicable pairs below 20,000:", ntx.amicable_pairs(20_000))"""),
    ("md", """\
## Möbius function and the Mertens function

μ(n) is 0 if n has a repeated prime factor, else ±1 by the parity of its prime count. Its running sum
M(x) wanders like a random walk. The **Riemann Hypothesis** is equivalent to M(x) = O(x^{1/2+ε}).
(Mertens conjectured |M(x)| < √x; Odlyzko and te Riele disproved it in 1985 — no explicit counterexample is known.)"""),
    ("code", """\
N = 50_000
M = ntx.mertens(N)
xs = range(1, N + 1)
plt.plot(xs, M[1:], lw=0.6, label="M(x)")
plt.plot(xs, [math.sqrt(x) for x in xs], "k--", lw=0.8, label="±√x")
plt.plot(xs, [-math.sqrt(x) for x in xs], "k--", lw=0.8)
plt.xlabel("x"); plt.legend(); plt.title("Mertens function"); plt.show()
print("μ(1..20):", [ntx.mobius(n) for n in range(1, 21)])
print("square-free density:", round(sum(1 for n in range(1, N + 1) if ntx.mobius(n)) / N, 4), "  6/π² =", round(6 / math.pi**2, 4))"""),
    ("md", """\
## Two identities you can check numerically

* Gauss: Σ_{d|n} φ(d) = n
* Möbius: Σ_{d|n} μ(d) = 1 if n = 1, else 0 — the key to **Möbius inversion**."""),
    ("code", """\
print(all(sum(ntx.euler_phi(d) for d in ntx.divisors(n)) == n for n in range(1, 2000)))
print(all(sum(ntx.mobius(d) for d in ntx.divisors(n)) == (n == 1) for n in range(1, 2000)))"""),
]

# ---------------------------------------------------------------------------
NOTEBOOKS["04_diophantine_and_sequences"] = [
    ("md", """\
# 4 · Diophantine equations and famous sequences

Diophantine equations ask for **integer** solutions. Linear ones are solved by extended Euclid,
Pell's equation by continued fractions, Pythagorean triples by a 2,000-year-old parametrisation.
We end with the Collatz problem — easy to state, still unsolved.

""" + WIDGET_NOTE),
    ("code", SETUP + "\nfrom fractions import Fraction"),
    ("md", """\
## Linear equations ax + by = c

Solvable iff gcd(a, b) | c, and then all solutions form a line of lattice points spaced by
(b/g, −a/g). Example: with 12¢ and 18¢ stamps, which postages are possible?"""),
    ("code", """\
def linear(a=12, b=18, c=30):
    sol = ntx.solve_linear(a, b, c)
    if sol is None:
        print(f"{a}x + {b}y = {c} has no integer solutions (gcd = {math.gcd(a, b)})"); return
    x0, y0, dx, dy = sol
    pts = [(x0 + t * dx, y0 - t * dy) for t in range(-6, 7)]
    print(f"x = {x0} + {dx}t,  y = {y0} − {dy}t")
    print("non-negative solutions:", [p for p in pts if p[0] >= 0 and p[1] >= 0])
    plt.plot(*zip(*pts), "o-"); plt.title(f"{a}x + {b}y = {c}"); plt.xlabel("x"); plt.ylabel("y"); plt.show()

explore(linear, a={"range": (1, 50), "value": 12}, b={"range": (1, 50), "value": 18}, c={"range": (0, 200), "value": 30})"""),
    ("md", """\
## Continued fractions: the best rational approximations

Every real number is a₀ + 1/(a₁ + 1/(a₂ + …)). Truncating gives **convergents**, the best
approximations for their denominator size. A big term (like 292 for π) means a superb convergent just
before it — hence 355/113. √n always has a periodic expansion (Lagrange)."""),
    ("code", """\
pi_approx = Fraction(314159265358979323846, 10**20)
terms = ntx.continued_fraction(pi_approx, max_terms=6)
print("π ≈", terms)
for c in ntx.convergents(terms):
    print(f"  {str(c):>14}  error {abs(float(c) - math.pi):.2e}")

print()
for n in (2, 3, 7, 13, 19, 61, 94):
    a0, period = ntx.sqrt_continued_fraction(n)
    print(f"√{n} = [{a0}; ({', '.join(map(str, period))})]")"""),
    ("md", """\
## Pell's equation x² − ny² = 1

Fermat challenged his contemporaries with n = 61 in 1657; the smallest solution has a 10-digit x.
The answer sits in the continued fraction of √61, so our solver is instant."""),
    ("code", """\
for n in (2, 3, 13, 29, 61, 109, 181, 991):
    x, y = ntx.pell(n)
    print(f"n = {n:>3}: x = {x}, y = {y}")

# Solution size jumps when the period of √n is long:
ns = [n for n in range(2, 400) if math.isqrt(n) ** 2 != n]
plt.semilogy(ns, [ntx.pell(n)[0] for n in ns], ".", ms=3)
plt.xlabel("n"); plt.ylabel("fundamental x"); plt.title("Pell's equation: size of smallest solution"); plt.show()"""),
    ("md", """\
## Pythagorean triples

Every primitive triple is (m² − n², 2mn, m² + n²) for coprime m > n of opposite parity.
Plotting (a, b) — and the reflections — shows parabolic families radiating from the origin."""),
    ("code", """\
def triples(limit=2000):
    ts = ntx.pythagorean_triples(limit)
    xs = [a for a, b, _ in ts] + [b for a, b, _ in ts]
    ys = [b for a, b, _ in ts] + [a for a, b, _ in ts]
    plt.figure(figsize=(5, 5)); plt.scatter(xs, ys, s=2); plt.xlim(0, limit); plt.ylim(0, limit)
    plt.title(f"{len(ts)} primitive triples with c ≤ {limit}"); plt.show()
    print(ts[:10])

explore(triples, limit={"range": (100, 5000, 100), "value": 2000})"""),
    ("md", """\
## The Collatz conjecture

Halve if even, otherwise 3n + 1. Does every start reach 1? Checked past 2⁶⁸, unproven.
Erdős: "Mathematics may not be ready for such problems." Trajectories are wildly erratic —
27 climbs to 9,232 before falling."""),
    ("code", """\
def trajectory(n=27):
    seq = ntx.collatz(n)
    plt.plot(seq, lw=1); plt.yscale("log"); plt.xlabel("step"); plt.ylabel("value")
    plt.title(f"Collatz trajectory of {n}: {len(seq) - 1} steps, peak {max(seq)}"); plt.show()

explore(trajectory, n={"range": (1, 10000), "value": 27})"""),
    ("code", """\
N = 30_000
steps = ntx.collatz_length(N)
plt.scatter(range(1, N + 1), steps[1:], s=0.3, alpha=0.5)
plt.xlabel("n"); plt.ylabel("steps to reach 1"); plt.title("Collatz stopping times"); plt.show()
best = max(range(1, N + 1), key=steps.__getitem__)
print(f"longest below {N}: n = {best} with {steps[best]} steps")"""),
]


def build(name: str, cells: list[tuple[str, str]]) -> nbf.NotebookNode:
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    nb.metadata["language_info"] = {"name": "python"}
    for kind, src in cells:
        nb.cells.append(nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src))
    return nb


def execute(nb: nbf.NotebookNode) -> None:
    from nbclient import NotebookClient

    # Saved outputs should be static images that render on GitHub, not widget stubs.
    os.environ["NTX_NO_WIDGETS"] = "1"
    NotebookClient(nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(OUT)}}).execute()


def main(argv: list[str]) -> int:
    OUT.mkdir(exist_ok=True)
    run = "--execute" in argv
    for name, cells in NOTEBOOKS.items():
        nb = build(name, cells)
        if run:
            print(f"executing {name} ...", flush=True)
            execute(nb)
        nbf.write(nb, OUT / f"{name}.ipynb")
        print(f"wrote notebooks/{name}.ipynb")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
