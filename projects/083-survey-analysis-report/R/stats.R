# stats.R — descriptive statistics, reliability and hypothesis tests.
#
# Each test function returns a small named list (a "result") so that the
# report layer can format it uniformly and unit tests can inspect values.
# Effect sizes are always reported alongside p-values: with enough
# respondents almost any difference is "significant", so magnitude matters.

#' Mean with a t-based confidence interval.
mean_ci <- function(x, conf = 0.95) {
  x <- x[!is.na(x)]
  n <- length(x)
  if (n < 2) return(c(n = n, mean = if (n) mean(x) else NA, sd = NA, lower = NA, upper = NA))
  m <- mean(x)
  s <- stats::sd(x)
  half <- stats::qt(1 - (1 - conf) / 2, df = n - 1) * s / sqrt(n)
  c(n = n, mean = m, sd = s, lower = m - half, upper = m + half)
}

#' Descriptive table for several numeric columns.
describe <- function(df, cols) {
  rows <- lapply(cols, function(col) {
    x <- df[[col]]
    ci <- mean_ci(x)
    data.frame(variable = col, n = ci[["n"]], missing = sum(is.na(x)),
               mean = ci[["mean"]], sd = ci[["sd"]], median = stats::median(x, na.rm = TRUE),
               ci_lower = ci[["lower"]], ci_upper = ci[["upper"]], stringsAsFactors = FALSE)
  })
  do.call(rbind, rows)
}

#' Percentage distribution of responses for each Likert item (rows = items,
#' columns = scale points 1..5). Missing responses are excluded.
likert_distribution <- function(df, cols, levels = LIKERT_MIN:LIKERT_MAX) {
  t(vapply(cols, function(col) {
    tab <- table(factor(df[[col]], levels = levels))
    100 * as.numeric(tab) / max(sum(tab), 1)
  }, numeric(length(levels))))
}

#' Cronbach's alpha for internal consistency of a set of items:
#'   alpha = k/(k-1) * (1 - sum(item variances) / variance(total score))
#' Uses complete cases only.
cronbach_alpha <- function(items) {
  items <- as.matrix(items)
  items <- items[stats::complete.cases(items), , drop = FALSE]
  k <- ncol(items)
  if (k < 2 || nrow(items) < 2) stop("Need >= 2 items and >= 2 complete rows", call. = FALSE)
  item_var <- apply(items, 2, stats::var)
  total_var <- stats::var(rowSums(items))
  (k / (k - 1)) * (1 - sum(item_var) / total_var)
}

#' Net Promoter Score: % promoters (9-10) minus % detractors (0-6).
net_promoter_score <- function(nps) {
  nps <- nps[!is.na(nps)]
  if (!length(nps)) return(NA_real_)
  100 * (mean(nps >= 9) - mean(nps <= 6))
}

#' Cramér's V effect size for a contingency table.
cramers_v <- function(tab, chi2 = NULL) {
  if (is.null(chi2)) chi2 <- suppressWarnings(stats::chisq.test(tab, correct = FALSE)$statistic)
  n <- sum(tab)
  k <- min(nrow(tab), ncol(tab))
  unname(sqrt(chi2 / (n * (k - 1))))
}

#' Chi-square test of independence between two categorical variables.
#' Falls back to a Monte Carlo p-value when expected counts are small
#' (any cell < 5), where the asymptotic approximation is unreliable.
chi_square_test <- function(df, x, y, seed = 1) {
  ok <- !is.na(df[[x]]) & !is.na(df[[y]])
  tab <- table(droplevels(df[[x]][ok]), droplevels(df[[y]][ok]))
  expected <- suppressWarnings(stats::chisq.test(tab, correct = FALSE)$expected)
  small <- any(expected < 5)
  set.seed(seed)
  test <- suppressWarnings(stats::chisq.test(tab, correct = FALSE, simulate.p.value = small, B = 5000))
  list(test = "Chi-square", label = sprintf("%s x %s", x, y),
       statistic = unname(test$statistic), df = if (small) NA else unname(test$parameter),
       p_value = test$p.value, effect = cramers_v(tab, test$statistic),
       effect_name = "Cramer's V", note = if (small) "Monte Carlo p (small expected counts)" else "",
       table = tab)
}

#' Cohen's d using the pooled standard deviation.
cohens_d <- function(a, b) {
  a <- a[!is.na(a)]; b <- b[!is.na(b)]
  na <- length(a); nb <- length(b)
  pooled <- sqrt(((na - 1) * stats::var(a) + (nb - 1) * stats::var(b)) / (na + nb - 2))
  (mean(a) - mean(b)) / pooled
}

#' Welch two-sample t-test of a numeric outcome across a 2-level grouping.
two_group_test <- function(df, outcome, group) {
  g <- droplevels(factor(df[[group]]))
  if (nlevels(g) != 2) stop(group, " must have exactly two levels", call. = FALSE)
  lv <- levels(g)
  a <- df[[outcome]][g == lv[1]]
  b <- df[[outcome]][g == lv[2]]
  test <- stats::t.test(a, b)  # Welch by default: no equal-variance assumption
  list(test = "Welch t-test", label = sprintf("%s by %s (%s vs %s)", outcome, group, lv[1], lv[2]),
       statistic = unname(test$statistic), df = unname(test$parameter), p_value = test$p.value,
       effect = cohens_d(a, b), effect_name = "Cohen's d", note = "")
}

#' One-way ANOVA with eta-squared (share of variance explained by group).
anova_test <- function(df, outcome, group) {
  d <- df[!is.na(df[[outcome]]) & !is.na(df[[group]]), c(outcome, group)]
  names(d) <- c("y", "g")
  d$g <- droplevels(d$g)
  fit <- stats::aov(y ~ g, data = d)
  tab <- summary(fit)[[1]]
  ss <- tab[["Sum Sq"]]
  list(test = "One-way ANOVA", label = sprintf("%s by %s", outcome, group),
       statistic = tab[["F value"]][1], df = tab[["Df"]][1], p_value = tab[["Pr(>F)"]][1],
       effect = ss[1] / sum(ss), effect_name = "eta^2", note = "")
}

#' Spearman rank correlation (appropriate for ordinal survey data).
correlation_test <- function(df, x, y) {
  test <- suppressWarnings(stats::cor.test(df[[x]], df[[y]], method = "spearman", exact = FALSE))
  list(test = "Spearman correlation", label = sprintf("%s ~ %s", x, y),
       statistic = unname(test$statistic), df = NA, p_value = test$p.value,
       effect = unname(test$estimate), effect_name = "rho", note = "")
}

#' Apply Benjamini-Hochberg false-discovery-rate correction to a list of
#' test results, adding an `p_adjusted` field to each.
adjust_results <- function(results, method = "BH") {
  p <- vapply(results, function(r) r$p_value, numeric(1))
  adj <- stats::p.adjust(p, method = method)
  Map(function(r, a) { r$p_adjusted <- a; r }, results, adj)
}

#' Conventional verbal label for an effect size.
effect_label <- function(value, name) {
  v <- abs(value)
  cuts <- switch(name,
    "Cohen's d"  = c(0.2, 0.5, 0.8),
    "Cramer's V" = c(0.1, 0.3, 0.5),
    "rho"        = c(0.1, 0.3, 0.5),
    "eta^2"      = c(0.01, 0.06, 0.14),
    stop("Unknown effect size: ", name))
  c("negligible", "small", "medium", "large")[findInterval(v, cuts) + 1]
}
