test_that("card encoding round-trips through labels", {
  expect_equal(card_label(c(1, 13, 52)), c("2c", "Ac", "As"))
  expect_equal(parse_cards(card_label(1:52)), 1:52)
  expect_equal(parse_cards(c("Th", "10h")), c(35L, 35L))
  expect_error(parse_cards("Zx"), "invalid card")
})

test_that("deal draws distinct cards", {
  d <- deal(10, 5)
  expect_equal(dim(d), c(10, 5))
  expect_equal(anyDuplicated(as.vector(d)), 0)
})

test_that("classify_hand recognises every category", {
  h <- function(...) classify_hand(parse_cards(c(...)))
  expect_equal(h("Ts", "Js", "Qs", "Ks", "As"), "Straight flush")
  expect_equal(h("Ah", "2h", "3h", "4h", "5h"), "Straight flush")
  expect_equal(h("9c", "9d", "9h", "9s", "2c"), "Four of a kind")
  expect_equal(h("Kc", "Kd", "Kh", "3s", "3c"), "Full house")
  expect_equal(h("2d", "7d", "9d", "Jd", "Kd"), "Flush")
  expect_equal(h("Ac", "2d", "3h", "4s", "5c"), "Straight")
  expect_equal(h("6c", "7d", "8h", "9s", "Tc"), "Straight")
  expect_equal(h("Qc", "Kd", "Ah", "2s", "3c"), "High card")  # no wrap-around
  expect_equal(h("7c", "7d", "7h", "2s", "Kc"), "Three of a kind")
  expect_equal(h("4c", "4d", "Jh", "Js", "Ac"), "Two pair")
  expect_equal(h("8c", "8d", "2h", "5s", "Kc"), "One pair")
  expect_equal(h("2c", "5d", "8h", "Js", "Kc"), "High card")
})

test_that("exact poker probabilities match the known counts", {
  p <- poker_exact()
  expect_equal(sum(p), 1)
  counts <- round(p * choose(52, 5))
  expect_equal(unname(counts),
               c(40, 624, 3744, 5108, 10200, 54912, 123552, 1098240, 1302540))
})

test_that("simulated poker frequencies are close to exact", {
  set.seed(11)
  sim <- poker_sim(20000)
  expect_equal(sum(sim), 1)
  expect_lt(abs(sim[["One pair"]] - poker_exact()[["One pair"]]), 0.015)
  expect_lt(abs(sim[["High card"]] - poker_exact()[["High card"]]), 0.015)
})

test_that("two aces on top", {
  expect_equal(top_aces_exact(2), 1 / 221)
  set.seed(5)
  expect_true(covers_exact(top_aces_sim(30000, 2)))
})
