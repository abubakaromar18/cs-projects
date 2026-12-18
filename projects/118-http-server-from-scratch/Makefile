CC       ?= cc
CFLAGS   ?= -std=c11 -O2 -g -Wall -Wextra -Wpedantic -Wshadow
CPPFLAGS += -D_XOPEN_SOURCE=700 -D_DEFAULT_SOURCE -D_DARWIN_C_SOURCE -Isrc
LDLIBS   += -pthread

SRC      := $(wildcard src/*.c)
OBJ      := $(SRC:src/%.c=build/%.o)
# Pure modules (no sockets) that the unit tests link against.
CORE_OBJ := build/http.o build/mime.o build/path.o build/strbuf.o build/listing.o

.PHONY: all test unit integration sanitize run clean

all: tinyhttpd

tinyhttpd: $(OBJ)
	$(CC) $(CFLAGS) -o $@ $^ $(LDLIBS)

build/%.o: src/%.c $(wildcard src/*.h) | build
	$(CC) $(CPPFLAGS) $(CFLAGS) -pthread -c $< -o $@

build:
	mkdir -p build

build/test_units: tests/test_units.c $(CORE_OBJ)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $^ $(LDLIBS)

unit: build/test_units
	./build/test_units

integration: tinyhttpd
	python3 tests/test_integration.py ./tinyhttpd

test: unit integration

# Rebuild with AddressSanitizer + UBSan and run the whole suite.
sanitize: clean
	$(MAKE) test CFLAGS="-std=c11 -O1 -g -Wall -Wextra -fsanitize=address,undefined -fno-omit-frame-pointer"

run: tinyhttpd
	./tinyhttpd -r examples/site -p 8080

clean:
	rm -rf build tinyhttpd
