# Builds with plain GHC so it works without a Hackage index.
# With cabal available you can instead use: cabal build / cabal test / cabal run life
GHC      ?= ghc
GHCFLAGS ?= -O2 -Wall -isrc -outputdir build

.PHONY: all build test run clean

all: build

build: bin/life

bin/life: app/Main.hs src/*.hs
	@mkdir -p bin build
	$(GHC) $(GHCFLAGS) -iapp app/Main.hs -o $@

bin/life-test: test/Spec.hs src/*.hs
	@mkdir -p bin build
	$(GHC) $(GHCFLAGS) -itest test/Spec.hs -o $@

test: bin/life-test
	./bin/life-test

run: bin/life
	./bin/life $(ARGS)

clean:
	rm -rf bin build dist-newstyle
