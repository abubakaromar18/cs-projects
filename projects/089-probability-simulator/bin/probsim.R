#!/usr/bin/env Rscript
# probsim.R -- command-line front end for the probability simulator.
#
# Usage: Rscript bin/probsim.R <command> [--trials N] [--seed S] [options]
#
# Commands:
#   dice       dice-sum distribution, de Mere's problem, coupon collector
#   cards      poker hand frequencies and the two-aces problem
#   birthday   shared-birthday table and the 50% threshold  (--people N)
#   plots      write PNG charts into --out DIR (default: output)
#   all        dice + cards + birthday

script_dir <- function() {
  arg <- grep("^--file=", commandArgs(FALSE), value = TRUE)
  if (length(arg)) dirname(normalizePath(sub("^--file=", "", arg))) else "bin"
}
root <- normalizePath(file.path(script_dir(), ".."))
source(file.path(root, "R", "load.R"))
load_probsim(root)

parse_args <- function(args) {
  opts <- list(command = "all", trials = 20000L, seed = NA, people = 23L,
               out = "output")
  if (length(args) && !startsWith(args[1], "--")) {
    opts$command <- args[1]
    args <- args[-1]
  }
  i <- 1
  while (i <= length(args)) {
    key <- sub("^--", "", args[i])
    if (!key %in% c("trials", "seed", "people", "out") || i == length(args)) {
      stop("unknown or incomplete option: ", args[i], call. = FALSE)
    }
    val <- args[i + 1]
    opts[[key]] <- if (key == "out") val else as.integer(val)
    i <- i + 2
  }
  if (is.na(opts$trials) || opts$trials < 1) stop("--trials must be >= 1", call. = FALSE)
  opts
}

heading <- function(txt) cat("\n== ", txt, " ", strrep("=", max(0, 60 - nchar(txt))), "\n", sep = "")

run_dice <- function(o) {
  heading("Dice")
  exact <- dice_sum_exact(2, 6)
  sim <- dice_sum_sim(o$trials, 2, 6)
  cat(sprintf("Sum of two d6 over %s rolls:\n", format(o$trials, big.mark = ",")))
  print(data.frame(total = as.integer(names(exact)),
                   exact = round(exact, 4), simulated = round(sim, 4),
                   row.names = NULL), row.names = FALSE)
  gof <- dice_gof_test(o$trials, 2, 6)
  cat(sprintf("Chi-square goodness of fit: X^2 = %.2f, df = %d, p = %.3f\n",
              gof$statistic, gof$parameter, gof$p.value))
  cat("\nde Mere: P(at least one six in 4 rolls)\n  ")
  print(at_least_one_sim(o$trials, 4))
  cc <- coupon_collector_sim(min(o$trials, 5000L))
  cat(sprintf("\nCoupon collector: rolls to see all six faces\n  mean %.3f (simulated) vs %.3f (exact)\n",
              mean(cc), coupon_collector_exact(6)))
}

run_cards <- function(o) {
  heading("Cards")
  n <- min(o$trials, 50000L)
  cat("Example hand:", paste(card_label(h <- deal(1, 5)[1, ]), collapse = " "),
      "->", classify_hand(h), "\n\n")
  exact <- poker_exact()
  sim <- poker_sim(n)
  cat(sprintf("5-card poker over %s deals:\n", format(n, big.mark = ",")))
  print(data.frame(hand = names(exact), exact = signif(exact, 4),
                   simulated = signif(sim, 4), row.names = NULL),
        row.names = FALSE)
  cat("\nP(top two cards are both aces)\n  ")
  print(top_aces_sim(o$trials, 2), digits = 5)
}

run_birthday <- function(o) {
  heading("Birthday problem")
  print(birthday_table(trials = min(o$trials, 10000L)), row.names = FALSE)
  cat(sprintf("\nSmallest group with P >= 50%%: %d people; P >= 99%%: %d people\n",
              birthday_threshold(0.5), birthday_threshold(0.99)))
  cat(sprintf("\nGroup of %d:\n  ", o$people))
  print(birthday_sim(o$trials, o$people))
}

run_plots <- function(o) {
  dir.create(o$out, showWarnings = FALSE, recursive = TRUE)
  f1 <- plot_dice_sums(file.path(o$out, "dice_sums.png"), o$trials)
  f2 <- plot_birthday_convergence(file.path(o$out, "birthday_convergence.png"),
                                  o$people, min(o$trials, 10000L))
  cat("Wrote", f1, "and", f2, "\n")
}

main <- function() {
  o <- parse_args(commandArgs(trailingOnly = TRUE))
  if (!is.na(o$seed)) set.seed(o$seed)
  switch(o$command,
         dice = run_dice(o),
         cards = run_cards(o),
         birthday = run_birthday(o),
         plots = run_plots(o),
         all = { run_dice(o); run_cards(o); run_birthday(o) },
         stop("unknown command: ", o$command, call. = FALSE))
}

main()
