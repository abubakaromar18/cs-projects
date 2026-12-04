# plots.R -- base-graphics charts written to PNG files.

#' Bar chart of simulated vs exact dice-sum probabilities.
plot_dice_sums <- function(file, n_rolls = 20000, n_dice = 2, sides = 6) {
  exact <- dice_sum_exact(n_dice, sides)
  sim <- dice_sum_sim(n_rolls, n_dice, sides)
  grDevices::png(file, width = 900, height = 550)
  on.exit(grDevices::dev.off())
  mids <- graphics::barplot(sim, col = "#9ecae1", border = NA,
                            ylim = c(0, max(exact, sim) * 1.15),
                            main = sprintf("Sum of %d d%d: %s simulated rolls vs exact",
                                           n_dice, sides, format(n_rolls, big.mark = ",")),
                            xlab = "Total", ylab = "Probability")
  graphics::points(mids, exact, pch = 19, col = "#08519c")
  graphics::lines(mids, exact, col = "#08519c")
  graphics::legend("topright", c("simulated", "exact"), bty = "n",
                   fill = c("#9ecae1", NA), border = NA,
                   pch = c(NA, 19), col = c(NA, "#08519c"))
  invisible(file)
}

#' Running estimate of the birthday probability converging to the exact value,
#' with the +/- 1.96 * sqrt(p(1-p)/n) funnel that the CLT predicts.
plot_birthday_convergence <- function(file, n = 23, trials = 5000, days = 365) {
  outcomes <- vapply(seq_len(trials), function(i) has_shared_birthday(n, days),
                     logical(1))
  run <- running_estimate(outcomes)
  p <- birthday_exact(n, days)
  k <- seq_len(trials)
  band <- 1.96 * sqrt(p * (1 - p) / k)
  grDevices::png(file, width = 900, height = 550)
  on.exit(grDevices::dev.off())
  graphics::plot(k, run, type = "l", log = "x", ylim = c(0, 1), col = "#3182bd",
                 main = sprintf("Birthday problem, n = %d: running estimate", n),
                 xlab = "Trials (log scale)", ylab = "P(shared birthday)")
  graphics::lines(k, pmin(1, p + band), lty = 2, col = "grey50")
  graphics::lines(k, pmax(0, p - band), lty = 2, col = "grey50")
  graphics::abline(h = p, col = "#e6550d", lwd = 2)
  graphics::legend("bottomright", c("running estimate", "exact", "95% CLT band"),
                   col = c("#3182bd", "#e6550d", "grey50"), lty = c(1, 1, 2),
                   lwd = c(1, 2, 1), bty = "n")
  invisible(file)
}
