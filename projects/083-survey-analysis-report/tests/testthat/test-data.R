raw <- function() data.frame(
  id = c("a", "b", "c", "c", "d"),
  age_group = c("18-29", "30-44", " 65+", "65+", "bogus"),
  region = c("north", " SOUTH ", "East", "East", "West"),
  channel = c("Online", "online", "In-store", "In-store", "Online"),
  q1 = c("5", "4", "9", "1", "x"),
  q2 = c("4", NA, "3", "1", "2"),
  nps = c("10", "-1", "7", "0", "6.5"),
  recommend = c("Yes", "n", "TRUE", "No", "maybe"),
  stringsAsFactors = FALSE)

test_that("validate_survey reports missing columns", {
  df <- raw(); df$nps <- NULL
  expect_error(validate_survey(df), "nps")
  df <- raw(); df$q2 <- NULL
  expect_error(validate_survey(df), "two Likert")
})

test_that("likert_columns sorts numerically", {
  df <- data.frame(q10 = 1, q2 = 1, q1 = 1, other = 1)
  expect_equal(likert_columns(df), c("q1", "q2", "q10"))
})

test_that("to_bounded_int rejects out-of-range, fractional and non-numeric", {
  r <- to_bounded_int(c("1", "5", "6", "2.5", "abc", NA), 1, 5)
  expect_equal(r$values, c(1L, 5L, NA, NA, NA, NA))
  expect_equal(r$n_invalid, 3)
})

test_that("to_yes_no normalises spellings", {
  expect_equal(as.character(to_yes_no(c("YES", "y", "0", "no", "?"))), c("Yes", "Yes", "No", "No", NA))
})

test_that("clean_survey cleans and logs", {
  df <- clean_survey(raw())
  log <- attr(df, "cleaning_log")
  expect_equal(nrow(df), 4)                      # duplicate "c" dropped
  expect_equal(log[["duplicate_ids"]], 1)
  expect_equal(df$q1, c(5L, 4L, NA, NA))
  expect_equal(log[["q1"]], 2)                   # "9" and "x"
  expect_equal(df$nps, c(10L, NA, 7L, NA))
  expect_equal(log[["recommend"]], 1)            # "maybe"
  expect_equal(levels(df$region), c("East", "North", "South", "West"))
  expect_true(is.na(df$age_group[4]))            # "bogus" not a level
  expect_equal(as.character(df$age_group[3]), "65+")
  # satisfaction requires at least half of items answered
  expect_equal(df$satisfaction, c(4.5, 4, 3, 2))
})

test_that("read_survey errors on missing file and round-trips a sample", {
  expect_error(read_survey(tempfile()), "not found")
  path <- tempfile(fileext = ".csv")
  write_sample_survey(path, n = 50)
  df <- read_survey(path)
  expect_equal(nrow(df), 51)                     # 50 + one injected duplicate
  expect_true(all(c("q1", "q5", "nps") %in% names(df)))
})
