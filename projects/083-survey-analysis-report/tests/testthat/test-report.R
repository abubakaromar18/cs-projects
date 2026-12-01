test_that("formatting helpers", {
  expect_equal(fmt_p(0.0004), "< .001")
  expect_equal(fmt_p(0.0456), ".046")
  expect_equal(fmt_num(NA), "\u2013")
  expect_equal(nchar(text_bar(50, 10)), 10)
  expect_equal(text_bar(100, 4), "\u2588\u2588\u2588\u2588")
  expect_equal(alpha_label(0.85), "good")
})

test_that("md_table renders header, separator and rows", {
  lines <- md_table(data.frame(a = c(1, 2), b = c("x", "y")))
  expect_equal(lines[1], "| a | b |")
  expect_equal(lines[2], "|---|---|")
  expect_length(lines, 4)
})

test_that("generate_report writes a complete Markdown report", {
  input <- tempfile(fileext = ".csv")
  output <- file.path(tempdir(), "out", "report.md")
  write_sample_survey(input, n = 200)
  res <- generate_report(input, output)

  expect_true(file.exists(output))
  text <- readLines(output, encoding = "UTF-8")
  for (h in c("## Key findings", "## Data quality", "## Descriptive statistics",
              "## Hypothesis tests", "## Methods")) {
    expect_true(h %in% text, info = h)
  }
  expect_equal(res$n, 200)
  expect_length(res$tests, 6)
  expect_true(all(vapply(res$tests, function(t) !is.null(t$p_adjusted), logical(1))))
  expect_gt(res$alpha, 0.7)
  expect_true(any(grepl("duplicate_ids", text)))
})
