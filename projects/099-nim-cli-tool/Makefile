NIM ?= nim
NIMFLAGS ?= --hints:off

.PHONY: build release test clean

build:
	$(NIM) c $(NIMFLAGS) -o:bin/nimf src/nimf.nim

release:
	$(NIM) c $(NIMFLAGS) -d:release --opt:speed -o:bin/nimf src/nimf.nim

test: build
	$(NIM) c -r $(NIMFLAGS) tests/test_all.nim

clean:
	rm -rf bin nimcache tests/test_all
