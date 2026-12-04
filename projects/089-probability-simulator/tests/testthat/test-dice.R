test_that("roll_dice has the right shape and range", {
  r <- roll_dice(100, 3, 8)
  expect_equal(dim(r), c(100, 3))
  expect_true(all(r >= 1 & r <= 8))
})

test_that("exact two-dice distribution is the familiar triangle", {
  p <- dice_sum_exact(2, 6)
  expect_equal(names(p), as.character(2:12))
  expect_equal(unname(p * 36), c(1:6, 5:1))
  expect_equal(sum(p), 1)
})

test_that("exact distribution sums to one and is symmetric for any dice", {
  p <- dice_sum_exact(4, 10)
  expect_equal(sum(p), 1)
  expect_equal(unname(p), rev(unname(p)))
  expect_equal(unname(p[["4"]]), 1 / 10^4)
})

test_that("simulated sums agree with theory", {
  set.seed(42)
  sim <- dice_sum_sim(50000, 2, 6)
  expect_lt(max(abs(sim - dice_sum_exact(2, 6))), 0.01)
  expect_gt(dice_gof_test(20000, 2, 6)$p.value, 0.001)
})

test_that("de Mere and coupon collector", {
  expect_equal(at_least_one_exact(4), 1 - (5/6)^4)
  set.seed(7)
  expect_true(covers_exact(at_least_one_sim(20000, 4)))
  expect_equal(coupon_collector_exact(6), 14.7)
  set.seed(3)
  expect_equal(mean(coupon_collector_sim(4000)), 14.7, tolerance = 0.05)
})
