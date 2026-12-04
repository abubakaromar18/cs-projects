R ?= Rscript
TRIALS ?= 20000

.PHONY: run dice cards birthday plots deps test clean

run:        ## every simulation with a fixed seed
	$(R) bin/probsim.R all --trials $(TRIALS) --seed 42

dice cards birthday:
	$(R) bin/probsim.R $@ --trials $(TRIALS) --seed 42

plots:      ## PNG charts into ./output
	$(R) bin/probsim.R plots --trials $(TRIALS) --seed 42 --out output

deps:       ## install the only dependency (tests)
	$(R) -e 'if (!requireNamespace("testthat", quietly = TRUE)) install.packages("testthat", repos = "https://cloud.r-project.org")'

test:
	$(R) tests/testthat.R

clean:
	rm -rf output Rplots.pdf
