# Survey Analysis Report (R)

A command-line tool that takes raw customer-survey responses (CSV), cleans them, runs a battery of statistical tests and writes a readable Markdown report with key findings, data-quality notes, descriptive statistics, effect sizes and cross-tabs.

It uses **base R only** for the analysis (no tidyverse, rmarkdown or pandoc), plus `testthat` for the tests.

## Key CS / statistics concepts

- **Data cleaning as a pipeline step**: type coercion with bounds checks, normalising free-text yes/no answers, de-duplicating respondents. Every invalidated value is counted and shown in the report rather than silently dropped.
- **Descriptive statistics**: means with t-based 95% confidence intervals, medians, Likert response distributions and "top-2 box" scores.
- **Scale reliability**: Cronbach's α for the satisfaction items.
- **Hypothesis testing**:
  - Chi-square test of independence (with a Monte Carlo p-value when expected counts are below 5)
  - Welch's two-sample t-test (no equal-variance assumption)
  - One-way ANOVA
  - Spearman rank correlation (suits ordinal Likert data)
- **Effect sizes** next to every p-value (Cramér's V, Cohen's d, η², ρ) with conventional verbal labels.
- **Multiple-comparison control**: Benjamini–Hochberg false discovery rate adjustment.
- **Net Promoter Score**: % promoters (9–10) minus % detractors (0–6).
- **Reproducible synthetic data**: a seeded generator with planted effects and planted dirty values, so the tests can check that the pipeline finds the planted effects.

## Project layout

```
083-survey-analysis-report/
├── R/
│   ├── data.R      # read, validate, clean (with a cleaning log)
│   ├── stats.R     # descriptives, alpha, NPS, tests, effect sizes, BH
│   ├── sample.R    # seeded synthetic survey generator
│   └── report.R    # analyze_survey() + Markdown rendering
├── run.R           # CLI entry point
├── data/survey.csv # sample dataset (300 respondents + dirty rows)
├── tests/
│   ├── testthat.R  # test runner
│   └── testthat/   # test-data.R, test-stats.R, test-report.R
└── Makefile
```

## Input format

One row per respondent:

| column | meaning |
|---|---|
| `id` | respondent ID (duplicates are dropped, first one kept) |
| `age_group` | `18-29`, `30-44`, `45-64`, `65+` |
| `region`, `channel` | categorical (case and whitespace are normalised) |
| `q1` … `qK` | Likert items, 1–5 (at least two) |
| `nps` | 0–10 likelihood to recommend |
| `recommend` | Yes/No (also accepts y/n, true/false, 1/0) |

## Requirements

- R ≥ 4.0
- `testthat` (only for the tests): `install.packages("testthat")`

## Build, run and test

```bash
make test        # run the test suite
make data        # regenerate data/survey.csv (seeded, reproducible)
make report      # write output/report.md
```

Or directly:

```bash
Rscript run.R                               # data/survey.csv -> output/report.md
Rscript run.R my_survey.csv my_report.md    # custom paths
Rscript run.R --generate data/big.csv 2000  # synthetic survey with 2000 rows
Rscript tests/testthat.R
```

## Example output

```
$ Rscript run.R
Analysed 300 respondents. NPS = -21.1, Cronbach's alpha = 0.86
Report written to output/report.md
```

Excerpt from `output/report.md`:

```markdown
## Key findings

- **Net Promoter Score:** -21.1
- **Satisfaction scale reliability (Cronbach's α):** 0.86 (good)
- **satisfaction by channel (In-Store vs Online)** is significant (Welch t-test, adj. p .003, Cohen's d = -0.37, small effect).
- **satisfaction by age_group** is significant (One-way ANOVA, adj. p < .001, eta^2 = 0.06, medium effect).
- **satisfaction ~ nps** is significant (Spearman correlation, adj. p < .001, rho = 0.74, large effect).

## Hypothesis tests

| Comparison | Test | Statistic | df | p | adj. p | Effect | Note |
|---|---|---|---|---|---|---|---|
| channel x recommend | Chi-square | 0.73 | 1.0 | .394 | .591 | Cramer's V = 0.05 (negligible) |  |
| satisfaction by channel (In-Store vs Online) | Welch t-test | -3.18 | 268.3 | .002 | .003 | Cohen's d = -0.37 (small) |  |
| satisfaction by region | One-way ANOVA | 0.27 | 3.0 | .849 | .849 | eta^2 = 0.00 (negligible) |  |
```

The report correctly finds the effects planted in the sample data (channel, age, satisfaction ↔ NPS) and correctly finds no region effect.

## Possible extensions

- Render charts to SVG/PNG with base graphics and embed them in the report.
- Add non-parametric alternatives (Mann–Whitney U, Kruskal–Wallis) and choose automatically after a normality check.
- Post-hoc pairwise comparisons (Tukey HSD) after a significant ANOVA.
- Factor analysis to check whether the Likert items measure one construct.
- A YAML config describing which columns and tests to run, so any survey schema works.
- Weighting responses to match population demographics.
