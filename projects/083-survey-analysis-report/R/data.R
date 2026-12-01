# data.R — loading, validating and cleaning survey responses.
#
# A survey CSV is expected to have one row per respondent with:
#   id, age_group, region, channel  (categorical demographics)
#   q1..qK                          (Likert items scored 1..5)
#   nps                             (0..10 "how likely to recommend")
#   recommend                       (Yes / No)
#
# Real survey exports are messy, so cleaning is explicit and reported:
# every value that is coerced to NA is counted so the report can show it.

LIKERT_MIN <- 1L
LIKERT_MAX <- 5L
AGE_LEVELS <- c("18-29", "30-44", "45-64", "65+")
REQUIRED_COLUMNS <- c("id", "age_group", "region", "channel", "nps", "recommend")

#' Names of the Likert item columns (q1, q2, ...), in numeric order.
likert_columns <- function(df) {
  cols <- grep("^q[0-9]+$", names(df), value = TRUE)
  cols[order(as.integer(sub("^q", "", cols)))]
}

#' Read a survey CSV from disk. All columns are read as character so that
#' cleaning (not read.csv's guessing) decides how each field is typed.
read_survey <- function(path) {
  if (!file.exists(path)) stop("Survey file not found: ", path, call. = FALSE)
  df <- utils::read.csv(path, colClasses = "character", na.strings = c("", "NA", "N/A"),
                        strip.white = TRUE, check.names = FALSE)
  validate_survey(df)
  df
}

#' Stop with a clear message if required columns are missing.
validate_survey <- function(df) {
  missing <- setdiff(REQUIRED_COLUMNS, names(df))
  if (length(missing) > 0) {
    stop("Survey is missing required column(s): ", paste(missing, collapse = ", "), call. = FALSE)
  }
  if (length(likert_columns(df)) < 2) {
    stop("Survey needs at least two Likert columns named q1, q2, ...", call. = FALSE)
  }
  invisible(TRUE)
}

#' Convert a character vector to integers, setting anything non-numeric or
#' outside [lo, hi] to NA. Returns list(values, n_invalid).
to_bounded_int <- function(x, lo, hi) {
  num <- suppressWarnings(as.numeric(x))
  bad <- !is.na(x) & (is.na(num) | num < lo | num > hi | num != round(num))
  num[bad] <- NA
  list(values = as.integer(num), n_invalid = sum(bad))
}

#' Normalise yes/no style answers ("y", "YES", "true", "1") to a factor.
to_yes_no <- function(x) {
  v <- tolower(trimws(x))
  out <- rep(NA_character_, length(v))
  out[v %in% c("yes", "y", "true", "1")] <- "Yes"
  out[v %in% c("no", "n", "false", "0")] <- "No"
  factor(out, levels = c("No", "Yes"))
}

#' Clean a raw survey data frame.
#'
#' Returns the cleaned data frame with a "cleaning_log" attribute: a named
#' integer vector of how many values were invalidated per column, plus how
#' many duplicate respondent ids were dropped.
clean_survey <- function(df) {
  validate_survey(df)
  log <- integer(0)

  # Drop duplicate respondents, keeping the first submission.
  dup <- duplicated(df$id)
  log["duplicate_ids"] <- sum(dup)
  df <- df[!dup, , drop = FALSE]

  # Categorical demographics: tidy case/whitespace, fix factor levels.
  df$age_group <- factor(trimws(df$age_group), levels = AGE_LEVELS)
  df$region <- factor(tools::toTitleCase(tolower(trimws(df$region))))
  df$channel <- factor(tools::toTitleCase(tolower(trimws(df$channel))))

  for (col in likert_columns(df)) {
    r <- to_bounded_int(df[[col]], LIKERT_MIN, LIKERT_MAX)
    df[[col]] <- r$values
    log[col] <- r$n_invalid
  }

  r <- to_bounded_int(df$nps, 0, 10)
  df$nps <- r$values
  log["nps"] <- r$n_invalid

  raw_rec <- df$recommend
  df$recommend <- to_yes_no(raw_rec)
  log["recommend"] <- sum(!is.na(raw_rec) & is.na(df$recommend))

  # Composite satisfaction score: mean of answered Likert items, but only
  # when at least half of the items were answered.
  items <- as.matrix(df[likert_columns(df)])
  answered <- rowSums(!is.na(items))
  df$satisfaction <- ifelse(answered >= ncol(items) / 2, rowMeans(items, na.rm = TRUE), NA_real_)

  rownames(df) <- NULL
  attr(df, "cleaning_log") <- log
  df
}
