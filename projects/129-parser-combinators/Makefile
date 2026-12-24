# Builds with plain GHC so it works without a Hackage index.
# With cabal available you can instead use: cabal build / cabal test / cabal run pc
GHC      ?= ghc
GHCFLAGS ?= -O1 -Wall -isrc -outputdir build

.PHONY: all build test run clean

all: build

build: bin/pc

bin/pc: app/Main.hs $(shell find src -name '*.hs')
	@mkdir -p bin build
	$(GHC) $(GHCFLAGS) -iapp app/Main.hs -o $@

bin/pc-test: test/Spec.hs $(shell find src -name '*.hs')
	@mkdir -p bin build
	$(GHC) $(GHCFLAGS) -itest test/Spec.hs -o $@

test: bin/pc-test
	./bin/pc-test

run: bin/pc
	./bin/pc $(ARGS)

clean:
	rm -rf bin build dist-newstyle
