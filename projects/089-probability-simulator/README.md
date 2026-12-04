# 089 · Probability Simulator

A small R toolkit that runs Monte Carlo simulations of classic probability
puzzles — **dice, cards and the birthday problem** — and puts every simulated
estimate side by side with its exact answer, a Wilson confidence interval and,
where it fits, a chi-square goodness-of-fit test.

It ships as plain scripts (no package install) with a command-line front end
and two PNG charts.

## What it simulates

| Area | Problem | Exact method |
|------|---------|--------------|
| Dice | Distribution of the sum of *k* d*s* dice | Repeated discrete convolution |
| Dice | de Méré: P(≥ 1 six in 4 rolls) | Complement rule, 1 − (5/6)ⁿ |
| Dice | Coupon collector: rolls to see every face | s · Hₛ (harmonic number) |
| Cards | Frequency of each 5-card poker hand | Combinatorics with `choose()` |
| Cards | P(top two cards are aces) | Hypergeometric, C(4,2)/C(52,2) |
| Birthday | P(shared birthday) for *n* people | Product of (d−i)/d, in log space |
| Birthday | Smallest group for 50% / 99% | Search over the exact formula |

## Key CS / math concepts

- **Monte Carlo estimation** and the law of large numbers: the fraction of
  successful trials converges to the true probability.
- **Error that shrinks like 1/√n** (central limit theorem), visualised as a
  convergence funnel in `birthday_convergence.png`.
- **Wilson score interval** — a binomial confidence interval that stays
  sensible near 0 and 1, where the textbook Wald interval breaks down.
- **Chi-square goodness of fit** — the same test you'd use to check a real
  die or a random number generator for bias.
- **Convolution of probability mass functions** for sums of independent
  variables.
- **Combinatorial counting** of poker hands, cross-checked against
  simulation; hand classification via the multiset of rank counts.
- **Complement rule, harmonic numbers, the Poisson approximation**
  1 − e^(−n(n−1)/2d) to the birthday problem.
- Compact data encoding: cards are integers 1–52, so a deal is just
  `sample.int(52, k)`.

## Layout

```
R/montecarlo.R   Wilson interval, mc_summary / mc_estimate, running estimates
R/dice.R         rolling, exact sum pmf, GOF test, de Méré, coupon collector
R/cards.R        deck encoding, labels, poker classifier, exact & simulated odds
R/birthday.R     exact / approximate / simulated birthday probabilities
R/plots.R        base-graphics PNG charts
R/load.R         sources every module
bin/probsim.R    command-line interface
tests/           testthat suite (65 expectations)
```

## Build, run, test

Requires R ≥ 4.1. The only extra package is `testthat`, for the tests.

```sh
make deps            # install testthat if missing
make test            # run the test suite
make run             # every simulation, 20,000 trials, seed 42
make cards TRIALS=100000
make plots           # writes output/dice_sums.png and output/birthday_convergence.png

# or directly
Rscript bin/probsim.R birthday --people 30 --trials 50000 --seed 1
```

Options: `--trials N` (default 20,000), `--seed S`, `--people N` (birthday
group size, default 23), `--out DIR` (for `plots`).

## Example output

```
== Dice ========================================================
Chi-square goodness of fit: X^2 = 11.82, df = 10, p = 0.297

de Mere: P(at least one six in 4 rolls)
  0.51935  (95% CI 0.51242-0.52627, n=20,000)  exact 0.51775 [ok]

Coupon collector: rolls to see all six faces
  mean 14.767 (simulated) vs 14.700 (exact)

== Cards =======================================================
5-card poker over 20,000 deals:
            hand     exact simulated
  Straight flush 1.539e-05   0.00000
  Four of a kind 2.401e-04   0.00025
      Full house 1.441e-03   0.00125
           Flush 1.965e-03   0.00225
        Straight 3.925e-03   0.00400
 Three of a kind 2.113e-02   0.02250
        Two pair 4.754e-02   0.04585
        One pair 4.226e-01   0.41590
       High card 5.012e-01   0.50800

== Birthday problem ============================================
 people  exact approx simulated
     20 0.4114 0.4058    0.4154
     23 0.5073 0.5000    0.5085
     50 0.9704 0.9651    0.9683

Smallest group with P >= 50%: 23 people; P >= 99%: 57 people
```

Note the straight flush: with p ≈ 1.5 × 10⁻⁵, 20,000 deals usually see none —
a nice illustration of why rare events need either many more trials or exact
analysis.

## Possible extensions

- Vectorise the poker simulation (classify hands by matrix operations) to
  reach millions of deals.
- Importance sampling for rare events such as straight flushes.
- Monty Hall, gambler's ruin, and the "Problem of points".
- Birthday problem with non-uniform birthdays from real birth data.
- A Shiny app with sliders for trials, dice and group size.
