#!/usr/bin/env Rscript
# Command-line entry point.
#
#   Rscript run.R                       # analyse data/survey.csv -> output/report.md
#   Rscript run.R in.csv out.md         # custom paths
#   Rscript run.R --generate [path] [n] # write a synthetic sample survey

get_script_dir <- function() {
  arg <- grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)
  if (length(arg)) dirname(normalizePath(sub("^--file=", "", arg[1]))) else getwd()
}

root <- get_script_dir()
for (f in c("data.R", "stats.R", "sample.R", "report.R")) source(file.path(root, "R", f))

args <- commandArgs(trailingOnly = TRUE)

if (length(args) && args[1] == "--generate") {
  path <- if (length(args) >= 2) args[2] else file.path(root, "data", "survey.csv")
  n <- if (length(args) >= 3) as.integer(args[3]) else 300L
  write_sample_survey(path, n = n)
  cat("Wrote sample survey to", path, "\n")
  quit(status = 0)
}

input <- if (length(args) >= 1) args[1] else file.path(root, "data", "survey.csv")
output <- if (length(args) >= 2) args[2] else file.path(root, "output", "report.md")

res <- tryCatch(generate_report(input, output), error = function(e) {
  message("Error: ", conditionMessage(e))
  quit(status = 1)
})

cat(sprintf("Analysed %d respondents. NPS = %.1f, Cronbach's alpha = %.2f\n", res$n, res$nps, res$alpha))
cat("Report written to", output, "\n")
