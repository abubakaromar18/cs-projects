# sample.R — reproducible synthetic survey generator.
#
# The data has deliberately planted effects so the report has something
# real to find: online customers are a bit more satisfied, satisfaction
# drives NPS and the yes/no recommendation, and region has no effect.
# A handful of dirty values are injected to exercise the cleaning step.

generate_survey <- function(n = 300, n_items = 5, seed = 42, dirty = TRUE) {
  set.seed(seed)
  age <- sample(AGE_LEVELS, n, replace = TRUE, prob = c(0.25, 0.30, 0.30, 0.15))
  region <- sample(c("North", "South", "East", "West"), n, replace = TRUE)
  channel <- sample(c("Online", "In-Store"), n, replace = TRUE, prob = c(0.55, 0.45))

  # Latent satisfaction: channel and age shift it, region does not.
  age_shift <- c("18-29" = 0.2, "30-44" = 0, "45-64" = -0.1, "65+" = -0.3)[age]
  latent <- 3.2 + 0.35 * (channel == "Online") + age_shift + stats::rnorm(n, sd = 0.7)

  # Each Likert item = latent + item noise, rounded and clamped to 1..5.
  items <- vapply(seq_len(n_items), function(i) {
    pmin(5, pmax(1, round(latent + stats::rnorm(n, sd = 0.6))))
  }, numeric(n))
  colnames(items) <- paste0("q", seq_len(n_items))

  nps <- pmin(10, pmax(0, round(2.2 * latent - 0.5 + stats::rnorm(n, sd = 1.2))))
  recommend <- ifelse(stats::runif(n) < stats::plogis(2 * (latent - 3.2)), "Yes", "No")

  df <- data.frame(id = sprintf("R%04d", seq_len(n)), age_group = age, region = region,
                   channel = channel, items, nps = nps, recommend = recommend,
                   stringsAsFactors = FALSE)
  df[] <- lapply(df, as.character)

  if (dirty) {
    df$q2[3] <- "7"            # out of range
    df$q4[10] <- "n/a"         # non-numeric
    df$nps[15] <- "11"         # out of range
    df$recommend[20] <- "y"    # alternative spelling (valid)
    df$recommend[21] <- "maybe"
    df$region[30] <- "  north "
    df$q1[40:42] <- NA         # skipped questions
    df <- rbind(df, df[5, ])   # duplicate submission
  }
  df
}

write_sample_survey <- function(path, ...) {
  dir.create(dirname(path), showWarnings = FALSE, recursive = TRUE)
  utils::write.csv(generate_survey(...), path, row.names = FALSE, na = "")
  invisible(path)
}
