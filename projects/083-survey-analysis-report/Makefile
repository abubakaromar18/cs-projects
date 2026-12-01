RSCRIPT ?= Rscript

.PHONY: all data report test clean

all: test report

data:
	$(RSCRIPT) run.R --generate data/survey.csv 300

report:
	$(RSCRIPT) run.R data/survey.csv output/report.md

test:
	$(RSCRIPT) tests/testthat.R

clean:
	rm -rf output
