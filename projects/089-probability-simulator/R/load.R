# load.R -- source every module in R/ (this project is a set of scripts, not
# an installed package, so callers source this one file).
load_probsim <- function(root = ".") {
  dir <- file.path(root, "R")
  for (f in c("montecarlo.R", "dice.R", "cards.R", "birthday.R", "plots.R")) {
    sys.source(file.path(dir, f), envir = globalenv())
  }
  invisible(TRUE)
}
