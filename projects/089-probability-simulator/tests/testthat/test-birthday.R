test_that("exact birthday probabilities match known values", {
  expect_equal(birthday_exact(c(0, 1)), c(0, 0))
  expect_equal(birthday_exact(23), 0.5073, tolerance = 1e-4)
  expect_equal(birthday_exact(50), 0.9704, tolerance = 1e-4)
  expect_equal(birthday_exact(366), 1)
  expect_equal(birthday_exact(2, days = 2), 0.5)
})

test_that("thresholds are 23 for 50% and 57 for 99%", {
  expect_equal(birthday_threshold(0.5), 23)
  expect_equal(birthday_threshold(0.99), 57)
})

test_that("approximation is close for moderate n", {
  expect_lt(abs(birthday_approx(23) - birthday_exact(23)), 0.01)
})

test_that("simulation agrees with exact value", {
  set.seed(2026)
  est <- birthday_sim(10000, 23)
  expect_true(covers_exact(est))
  tab <- birthday_table(sizes = c(10, 40), trials = 2000)
  expect_equal(names(tab), c("people", "exact", "approx", "simulated"))
  expect_true(all(abs(tab$simulated - tab$exact) < 0.05))
})

test_that("plots are written to disk", {
  d <- tempfile("probsim")
  dir.create(d)
  f1 <- plot_dice_sums(file.path(d, "a.png"), n_rolls = 500)
  f2 <- plot_birthday_convergence(file.path(d, "b.png"), trials = 200)
  expect_true(file.exists(f1) && file.size(f1) > 0)
  expect_true(file.exists(f2) && file.size(f2) > 0)
})
