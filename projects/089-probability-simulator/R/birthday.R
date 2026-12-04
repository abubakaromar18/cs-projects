# birthday.R -- the birthday problem, exactly and by simulation.
#
# In a group of n people with birthdays uniform over d days, the chance that
# all birthdays differ is d/d * (d-1)/d * ... * (d-n+1)/d. The chance of a
# shared birthday is the complement. Intuition fails because the number of
# *pairs*, n(n-1)/2, grows quadratically: 23 people already form 253 pairs.

#' Exact probability that at least two of `n` people share a birthday.
birthday_exact <- function(n, days = 365) {
  vapply(n, function(k) {
    if (k <= 1) return(0)
    if (k > days) return(1)
    # Multiply in log space so large groups don't underflow.
    1 - exp(sum(log((days - 0:(k - 1)) / days)))
  }, numeric(1))
}

#' Classic approximation 1 - exp(-n(n-1) / 2d), from treating each pair as an
#' independent rare event (Poisson approximation).
birthday_approx <- function(n, days = 365) {
  1 - exp(-n * (n - 1) / (2 * days))
}

#' One simulated group: does anyone share a birthday?
has_shared_birthday <- function(n, days = 365) {
  anyDuplicated(sample.int(days, n, replace = TRUE)) > 0
}

birthday_sim <- function(trials, n, days = 365) {
  hits <- vapply(seq_len(trials), function(i) has_shared_birthday(n, days),
                 logical(1))
  mc_summary(hits, exact = birthday_exact(n, days))
}

#' Smallest group size whose shared-birthday probability reaches `p`.
birthday_threshold <- function(p = 0.5, days = 365) {
  stopifnot(p > 0, p < 1)
  n <- 1
  while (birthday_exact(n, days) < p) n <- n + 1
  n
}

#' Table of exact, approximate and simulated probabilities for several sizes.
birthday_table <- function(sizes = c(5, 10, 20, 23, 30, 40, 50, 70),
                           trials = 5000, days = 365) {
  sim <- vapply(sizes, function(n) birthday_sim(trials, n, days)$estimate,
                numeric(1))
  data.frame(
    people = sizes,
    exact = round(birthday_exact(sizes, days), 4),
    approx = round(birthday_approx(sizes, days), 4),
    simulated = round(sim, 4)
  )
}
