# report.R — run the full analysis and render a Markdown report.
#
# The report is plain Markdown built with base R so it needs no rmarkdown,
# knitr or pandoc. Charts are rendered as Unicode bars, which keeps the
# output diff-friendly and readable on GitHub or in a terminal.

fmt_num <- function(x, digits = 2) ifelse(is.na(x), "\u2013", formatC(x, format = "f", digits = digits))

fmt_p <- function(p) {
  if (is.na(p)) return("\u2013")
  if (p < 0.001) "< .001" else sub("^0", "", formatC(p, format = "f", digits = 3))
}

#' Render a data frame as a GitHub-flavoured Markdown table.
md_table <- function(df) {
  header <- paste0("| ", paste(names(df), collapse = " | "), " |")
  sep <- paste0("|", paste(rep("---", ncol(df)), collapse = "|"), "|")
  body <- apply(df, 1, function(r) paste0("| ", paste(r, collapse = " | "), " |"))
  c(header, sep, body)
}

#' A horizontal bar of `width` cells proportional to pct (0..100).
text_bar <- function(pct, width = 20) {
  filled <- round(pct / 100 * width)
  paste0(strrep("\u2588", filled), strrep("\u2591", width - filled))
}

#' Run every analysis and return a structured result (no formatting).
analyze_survey <- function(df, alpha = 0.05) {
  items <- likert_columns(df)
  tests <- list(
    chi_square_test(df, "channel", "recommend"),
    chi_square_test(df, "region", "recommend"),
    two_group_test(df, "satisfaction", "channel"),
    anova_test(df, "satisfaction", "age_group"),
    anova_test(df, "satisfaction", "region"),
    correlation_test(df, "satisfaction", "nps")
  )
  list(
    n = nrow(df),
    items = items,
    cleaning_log = attr(df, "cleaning_log"),
    descriptives = describe(df, c(items, "satisfaction", "nps")),
    distribution = likert_distribution(df, items),
    alpha = cronbach_alpha(df[items]),
    nps = net_promoter_score(df$nps),
    demographics = lapply(c(age_group = "age_group", region = "region", channel = "channel"),
                          function(col) table(df[[col]], useNA = "no")),
    tests = adjust_results(tests),
    sig_level = alpha
  )
}

#' Turn an analysis result into Markdown lines.
render_report <- function(res, title = "Survey Analysis Report", source = NULL) {
  out <- c(paste("#", title), "")
  out <- c(out, sprintf("_Generated %s%s. %d valid respondents._",
                        format(Sys.Date()), if (is.null(source)) "" else paste0(" from `", source, "`"),
                        res$n), "")

  # --- Key findings ---------------------------------------------------------
  sig <- Filter(function(t) t$p_adjusted < res$sig_level, res$tests)
  out <- c(out, "## Key findings", "",
           sprintf("- **Net Promoter Score:** %s", fmt_num(res$nps, 1)),
           sprintf("- **Satisfaction scale reliability (Cronbach's \u03b1):** %s (%s)",
                   fmt_num(res$alpha), alpha_label(res$alpha)))
  if (length(sig) == 0) {
    out <- c(out, "- No test was significant after FDR correction.")
  } else {
    for (t in sig) {
      out <- c(out, sprintf("- **%s** is significant (%s, adj. p %s, %s = %s, %s effect).",
                            t$label, t$test, fmt_p(t$p_adjusted), t$effect_name,
                            fmt_num(t$effect), effect_label(t$effect, t$effect_name)))
    }
  }
  out <- c(out, "")

  # --- Data quality ---------------------------------------------------------
  log <- res$cleaning_log
  log <- log[log > 0]
  out <- c(out, "## Data quality", "")
  out <- c(out, if (length(log) == 0) "No invalid values were found." else
    c("Values removed or set to missing during cleaning:", "",
      md_table(data.frame(field = names(log), count = as.integer(log)))))
  out <- c(out, "")

  # --- Respondents ----------------------------------------------------------
  out <- c(out, "## Respondents", "")
  for (name in names(res$demographics)) {
    tab <- res$demographics[[name]]
    pct <- 100 * as.numeric(tab) / sum(tab)
    out <- c(out, sprintf("**%s**", name), "", "```",
             sprintf("%-10s %s %5.1f%% (n=%d)", names(tab), vapply(pct, text_bar, ""), pct, as.integer(tab)),
             "```", "")
  }

  # --- Descriptives ---------------------------------------------------------
  d <- res$descriptives
  out <- c(out, "## Descriptive statistics", "",
           md_table(data.frame(Variable = d$variable, n = d$n, Missing = d$missing,
                               Mean = fmt_num(d$mean), SD = fmt_num(d$sd), Median = fmt_num(d$median, 1),
                               `95% CI` = sprintf("[%s, %s]", fmt_num(d$ci_lower), fmt_num(d$ci_upper)),
                               check.names = FALSE)), "")

  dist <- res$distribution
  out <- c(out, "### Likert response distribution (%)", "",
           md_table(data.frame(Item = rownames(dist), `1` = fmt_num(dist[, 1], 1), `2` = fmt_num(dist[, 2], 1),
                               `3` = fmt_num(dist[, 3], 1), `4` = fmt_num(dist[, 4], 1), `5` = fmt_num(dist[, 5], 1),
                               `Top-2 box` = fmt_num(dist[, 4] + dist[, 5], 1), check.names = FALSE)), "")

  # --- Hypothesis tests -----------------------------------------------------
  out <- c(out, "## Hypothesis tests", "",
           sprintf("Significance level \u03b1 = %s. p-values are adjusted for %d comparisons with the Benjamini\u2013Hochberg procedure.",
                   res$sig_level, length(res$tests)), "")
  rows <- lapply(res$tests, function(t) data.frame(
    Comparison = t$label, Test = t$test, Statistic = fmt_num(t$statistic), df = fmt_num(t$df, 1),
    p = fmt_p(t$p_value), `adj. p` = fmt_p(t$p_adjusted),
    Effect = sprintf("%s = %s (%s)", t$effect_name, fmt_num(t$effect), effect_label(t$effect, t$effect_name)),
    Note = t$note, check.names = FALSE))
  out <- c(out, md_table(do.call(rbind, rows)), "")

  # --- Cross-tabs for chi-square tests --------------------------------------
  for (t in Filter(function(t) !is.null(t$table), res$tests)) {
    tab <- t$table
    out <- c(out, sprintf("### Cross-tab: %s", t$label), "",
             md_table(cbind(data.frame(Group = rownames(tab)), as.data.frame.matrix(tab))), "")
  }

  out <- c(out, "## Methods", "",
           "- Likert items outside 1\u20135 and NPS outside 0\u201310 were treated as missing; duplicate respondent IDs keep the first submission.",
           "- Satisfaction = mean of answered Likert items (requires at least half answered).",
           "- Chi-square tests use a Monte Carlo p-value when any expected cell count is below 5.",
           "- Two-group comparisons use Welch's t-test (no equal-variance assumption).",
           "- Correlations use Spearman's \u03c1 because Likert data are ordinal.", "")
  out
}

#' Conventional interpretation of Cronbach's alpha.
alpha_label <- function(a) {
  if (is.na(a)) return("n/a")
  c("unacceptable", "poor", "questionable", "acceptable", "good", "excellent")[
    findInterval(a, c(0.5, 0.6, 0.7, 0.8, 0.9)) + 1]
}

#' End-to-end: read CSV, clean, analyse, write Markdown. Returns the result.
generate_report <- function(input, output) {
  df <- clean_survey(read_survey(input))
  res <- analyze_survey(df)
  dir.create(dirname(output), showWarnings = FALSE, recursive = TRUE)
  writeLines(render_report(res, source = basename(input)), output, useBytes = TRUE)
  invisible(res)
}
