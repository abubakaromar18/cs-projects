# montecarlo.R -- generic Monte Carlo helpers shared by every simulator.
#
# A Monte Carlo estimate of a probability p is just the fraction of independent
# trials in which an event happened. By the law of large numbers that fraction
# converges to p, and by the central limit theorem its error shrinks like
# 1 / sqrt(n). The helpers here attach an honest confidence interval to each
# estimate so the CLI can show how far a simulation can be trusted.

#' Wilson score confidence interval for a binomial proportion.
#'
#' The Wilson interval behaves far better than the textbook "p +/- z*se"
#' (Wald) interval when p is close to 0 or 1 or n is small -- both common in
#' card-game probabilities such as a straight flush (p ~ 1.5e-5).
#'
#' @param successes number of trials where the event occurred
#' @param n         total number of trials
#' @param level     confidence level, e.g. 0.95
#' @return named numeric vector c(lower, upper)
wilson_interval <- function(successes, n, level = 0.95) {
  stopifnot(n > 0, successes >= 0, successes <= n, level > 0, level < 1)
  z <- stats::qnorm(1 - (1 - level) / 2)
  p_hat <- successes / n
  denom <- 1 + z^2 / n
  centre <- (p_hat + z^2 / (2 * n)) / denom
  half <- z * sqrt(p_hat * (1 - p_hat) / n + z^2 / (4 * n^2)) / denom
  c(lower = max(0, centre - half), upper = min(1, centre + half))
}

#' Summarise a logical vector of trial outcomes as a probability estimate.
#'
#' @param outcomes logical vector, TRUE where the event happened
#' @param exact    optional known exact probability, for comparison
#' @param level    confidence level for the interval
#' @return an object of class "mc_estimate"
mc_summary <- function(outcomes, exact = NA_real_, level = 0.95) {
  outcomes <- as.logical(outcomes)
  stopifnot(length(outcomes) > 0, !anyNA(outcomes))
  n <- length(outcomes)
  k <- sum(outcomes)
  ci <- wilson_interval(k, n, level)
  structure(
    list(
      estimate = k / n,
      successes = k,
      trials = n,
      std_error = sqrt((k / n) * (1 - k / n) / n),
      ci = ci,
      level = level,
      exact = exact
    ),
    class = "mc_estimate"
  )
}

#' Run `trial_fn` `n` times and summarise the TRUE/FALSE results.
#'
#' @param trial_fn function of no arguments returning a single logical
#' @param n        number of trials
#' @param exact    optional exact probability for comparison
mc_estimate <- function(trial_fn, n, exact = NA_real_, level = 0.95) {
  stopifnot(is.function(trial_fn), n >= 1)
  outcomes <- vapply(seq_len(n), function(i) isTRUE(trial_fn()), logical(1))
  mc_summary(outcomes, exact = exact, level = level)
}

#' Running estimate after each trial -- useful for convergence plots.
running_estimate <- function(outcomes) {
  cumsum(as.numeric(outcomes)) / seq_along(outcomes)
}

#' Does the confidence interval contain the exact value?
covers_exact <- function(est) {
  stopifnot(inherits(est, "mc_estimate"))
  !is.na(est$exact) && est$exact >= est$ci[["lower"]] && est$exact <= est$ci[["upper"]]
}

format.mc_estimate <- function(x, digits = 5, ...) {
  s <- sprintf(
    "%.*f  (%d%% CI %.*f-%.*f, n=%s)",
    digits, x$estimate, round(100 * x$level),
    digits, x$ci[["lower"]], digits, x$ci[["upper"]],
    format(x$trials, big.mark = ",")
  )
  if (!is.na(x$exact)) {
    s <- paste0(s, sprintf("  exact %.*f %s", digits, x$exact,
                           if (covers_exact(x)) "[ok]" else "[outside CI]"))
  }
  s
}

print.mc_estimate <- function(x, ...) {
  cat(format(x, ...), "\n")
  invisible(x)
}
