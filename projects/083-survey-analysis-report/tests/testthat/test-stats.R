test_that("mean_ci matches t.test", {
  x <- c(2, 4, 4, 5, 3, 5, 1, NA)
  ci <- mean_ci(x)
  tt <- t.test(x[!is.na(x)])
  expect_equal(ci[["mean"]], mean(x, na.rm = TRUE))
  expect_equal(unname(c(ci[["lower"]], ci[["upper"]])), as.numeric(tt$conf.int))
  expect_true(is.na(mean_ci(5)[["sd"]]))
})

test_that("likert_distribution rows sum to 100", {
  df <- data.frame(q1 = c(1, 2, 2, 5), q2 = c(3, 3, NA, 4))
  d <- likert_distribution(df, c("q1", "q2"))
  expect_equal(unname(rowSums(d)), c(100, 100))
  expect_equal(unname(d["q1", ]), c(25, 50, 0, 0, 25))
})

test_that("cronbach_alpha: perfect correlation is 1, textbook example", {
  x <- c(1, 2, 3, 4, 5)
  expect_equal(cronbach_alpha(cbind(x, x, x)), 1)
  # Hand-computed: item vars 1.3, 1.7, 1.3; total var 10.3 → 1.5 * (1 - 4.3/10.3)
  m <- cbind(c(1, 2, 3, 3, 4), c(2, 2, 4, 3, 5), c(1, 3, 3, 4, 4))
  expect_equal(cronbach_alpha(m), 1.5 * (1 - sum(apply(m, 2, var)) / var(rowSums(m))))
  expect_error(cronbach_alpha(matrix(1:3)), "Need")
})

test_that("net_promoter_score", {
  expect_equal(net_promoter_score(c(10, 9, 8, 7, 6, 0, NA)), 100 * (2 / 6 - 2 / 6))
  expect_equal(net_promoter_score(c(10, 10)), 100)
  expect_true(is.na(net_promoter_score(c(NA, NA))))
})

test_that("cramers_v is 1 for perfect association and 0 for none", {
  expect_equal(cramers_v(matrix(c(10, 0, 0, 10), 2)), 1)
  expect_equal(cramers_v(matrix(c(10, 10, 10, 10), 2)), 0)
})

test_that("cohens_d matches the pooled-SD formula", {
  a <- c(5, 6, 7, 8); b <- c(1, 2, 3, 4)
  expect_equal(cohens_d(a, b), 4 / sd(a))       # equal variances -> pooled = sd
  expect_equal(cohens_d(b, a), -cohens_d(a, b))
})

test_that("tests detect planted effects in sample data", {
  df <- clean_survey(generate_survey(n = 400, seed = 7))
  expect_lt(two_group_test(df, "satisfaction", "channel")$p_value, 0.05)
  expect_lt(correlation_test(df, "satisfaction", "nps")$p_value, 0.001)
  expect_gt(correlation_test(df, "satisfaction", "nps")$effect, 0.5)
  expect_lt(chi_square_test(df, "channel", "recommend")$p_value, 0.05)
  expect_gt(anova_test(df, "satisfaction", "region")$p_value, 0.01)
})

test_that("chi_square_test uses Monte Carlo for sparse tables", {
  df <- data.frame(a = factor(c("x", "x", "y", "y", "y")), b = factor(c("p", "q", "p", "q", "q")))
  r <- chi_square_test(df, "a", "b")
  expect_match(r$note, "Monte Carlo")
  expect_true(is.na(r$df))
})

test_that("two_group_test requires two levels", {
  df <- data.frame(y = 1:6, g = factor(c("a", "b", "c", "a", "b", "c")))
  expect_error(two_group_test(df, "y", "g"), "exactly two")
})

test_that("anova eta^2 is between 0 and 1", {
  df <- data.frame(y = c(1, 2, 3, 7, 8, 9), g = factor(rep(c("a", "b"), each = 3)))
  r <- anova_test(df, "y", "g")
  expect_equal(r$effect, 54 / 58)
})

test_that("adjust_results applies BH", {
  rs <- list(list(p_value = 0.01), list(p_value = 0.04), list(p_value = 0.03))
  adj <- vapply(adjust_results(rs), function(r) r$p_adjusted, numeric(1))
  expect_equal(adj, p.adjust(c(0.01, 0.04, 0.03), "BH"))
})

test_that("effect_label thresholds", {
  expect_equal(effect_label(0.1, "Cohen's d"), "negligible")
  expect_equal(effect_label(-0.6, "Cohen's d"), "medium")
  expect_equal(effect_label(0.2, "eta^2"), "large")
  expect_error(effect_label(1, "nope"), "Unknown")
})
