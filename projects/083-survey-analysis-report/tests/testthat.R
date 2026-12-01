# Test runner: Rscript tests/testthat.R (run from the project root).
library(testthat)

root <- normalizePath(file.path(dirname(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])), ".."))
for (f in c("data.R", "stats.R", "sample.R", "report.R")) source(file.path(root, "R", f))

results <- test_dir(file.path(root, "tests", "testthat"), reporter = "summary", stop_on_failure = TRUE)
