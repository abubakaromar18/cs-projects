CC       ?= cc
CFLAGS   ?= -std=c11 -O2 -g -Wall -Wextra -Wpedantic -Wshadow
CPPFLAGS += -D_XOPEN_SOURCE=700 -Isrc

SRC      := $(wildcard src/*.c)
OBJ      := $(SRC:src/%.c=build/%.o)
# Pure modules (no process or terminal handling) that the unit tests link against.
CORE_OBJ := build/util.o build/lexer.o build/expand.o build/parser.o

.PHONY: all test unit integration jobctl sanitize valgrind clean

all: msh

msh: $(OBJ)
	$(CC) $(CFLAGS) -o $@ $^

build/%.o: src/%.c $(wildcard src/*.h) | build
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

build:
	mkdir -p build

build/test_units: tests/test_units.c $(CORE_OBJ)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $^

unit: build/test_units
	./build/test_units

integration: msh
	sh tests/integration.sh ./msh

jobctl: msh
	python3 tests/test_job_control.py ./msh

test: unit integration jobctl

# Rebuild everything with AddressSanitizer + UBSan and run the whole suite.
sanitize: clean
	$(MAKE) test CFLAGS="-std=c11 -O1 -g -Wall -Wextra -fsanitize=address,undefined -fno-omit-frame-pointer"

valgrind: msh
	valgrind --leak-check=full --error-exitcode=1 ./msh -c 'echo hi | tr a-z A-Z > /dev/null; cd /tmp && pwd; X=1; echo $$X ${HOME} "$$?"'

clean:
	rm -rf build msh
