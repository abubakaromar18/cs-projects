# dice.R -- dice simulations and their exact counterparts.

#' Roll `n_dice` fair dice with `sides` faces, `n_rolls` times.
#' @return integer matrix with one row per roll and one column per die
roll_dice <- function(n_rolls, n_dice = 1, sides = 6) {
  stopifnot(n_rolls >= 1, n_dice >= 1, sides >= 2)
  matrix(sample.int(sides, n_rolls * n_dice, replace = TRUE),
         nrow = n_rolls, ncol = n_dice)
}

#' Exact distribution of the sum of `n_dice` fair `sides`-sided dice.
#'
#' Computed by repeated discrete convolution: the pmf of X1 + ... + Xk is the
#' pmf of X1 + ... + X(k-1) convolved with a single die's uniform pmf. This is
#' O(k^2 * s^2) and exact (up to floating point), unlike simulation.
#'
#' @return named numeric vector; names are the possible totals
dice_sum_exact <- function(n_dice = 2, sides = 6) {
  stopifnot(n_dice >= 1, sides >= 2)
  one <- rep(1 / sides, sides)
  pmf <- one
  if (n_dice > 1) {
    for (i in 2:n_dice) {
      out <- numeric(length(pmf) + sides - 1)
      for (j in seq_along(pmf)) {
        idx <- j:(j + sides - 1)
        out[idx] <- out[idx] + pmf[j] * one
      }
      pmf <- out
    }
  }
  names(pmf) <- as.character(n_dice:(n_dice * sides))
  pmf
}

#' Simulated relative frequencies of dice totals, aligned with the exact pmf.
dice_sum_sim <- function(n_rolls, n_dice = 2, sides = 6) {
  totals <- rowSums(roll_dice(n_rolls, n_dice, sides))
  levels <- n_dice:(n_dice * sides)
  freq <- tabulate(totals - n_dice + 1, nbins = length(levels)) / n_rolls
  names(freq) <- as.character(levels)
  freq
}

#' Chi-square goodness-of-fit of simulated totals against the exact pmf.
#'
#' A large p-value means the simulation is consistent with theory; this is how
#' you would test a real die (or a random number generator) for bias.
dice_gof_test <- function(n_rolls, n_dice = 2, sides = 6) {
  totals <- rowSums(roll_dice(n_rolls, n_dice, sides))
  levels <- n_dice:(n_dice * sides)
  observed <- tabulate(totals - n_dice + 1, nbins = length(levels))
  suppressWarnings(stats::chisq.test(observed, p = dice_sum_exact(n_dice, sides)))
}

#' P(at least one six in n rolls) -- the de Mere problem.
#' Complement rule: 1 - P(no six) = 1 - (5/6)^n.
at_least_one_exact <- function(n_rolls, sides = 6) {
  1 - ((sides - 1) / sides)^n_rolls
}

at_least_one_sim <- function(trials, n_rolls, sides = 6) {
  rolls <- roll_dice(trials, n_rolls, sides)
  mc_summary(rowSums(rolls == sides) > 0,
             exact = at_least_one_exact(n_rolls, sides))
}

#' Expected number of rolls of one die until every face has appeared
#' (coupon collector): s * H_s, where H_s is the s-th harmonic number.
coupon_collector_exact <- function(sides = 6) {
  sides * sum(1 / seq_len(sides))
}

coupon_collector_sim <- function(trials, sides = 6) {
  one_run <- function() {
    seen <- logical(sides)
    rolls <- 0L
    while (!all(seen)) {
      seen[sample.int(sides, 1)] <- TRUE
      rolls <- rolls + 1L
    }
    rolls
  }
  vapply(seq_len(trials), function(i) one_run(), integer(1))
}
