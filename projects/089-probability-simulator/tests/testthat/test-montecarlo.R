test_that("wilson interval brackets the point estimate and stays in [0, 1]", {
  ci <- wilson_interval(50, 100)
  expect_true(ci[["lower"]] < 0.5 && ci[["upper"]] > 0.5)
  expect_equal(unname(ci), c(0.4038, 0.5962), tolerance = 1e-3)
  expect_equal(wilson_interval(0, 10)[["lower"]], 0)
  expect_equal(wilson_interval(10, 10)[["upper"]], 1)
  expect_gt(wilson_interval(0, 10)[["upper"]], 0)  # unlike the Wald interval
})

test_that("mc_summary counts successes and reports coverage", {
  est <- mc_summary(c(TRUE, FALSE, TRUE, TRUE), exact = 0.75)
  expect_equal(est$estimate, 0.75)
  expect_equal(est$successes, 3)
  expect_true(covers_exact(est))
  expect_false(covers_exact(mc_summary(rep(TRUE, 1000), exact = 0.1)))
  expect_match(format(est), "exact 0.75000 \\[ok\\]")
})

test_that("mc_estimate runs a trial function n times", {
  set.seed(1)
  est <- mc_estimate(function() runif(1) < 0.3, 4000, exact = 0.3)
  expect_equal(est$trials, 4000)
  expect_true(covers_exact(est))
})

test_that("running_estimate is the cumulative mean", {
  expect_equal(running_estimate(c(TRUE, FALSE, TRUE, TRUE)), c(1, 0.5, 2/3, 0.75))
})
