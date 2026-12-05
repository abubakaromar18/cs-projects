# Makefile for the tree clone.
#   make            build ./tree
#   make test       build and run unit + CLI tests
#   make valgrind   run unit tests under valgrind (if installed)
#   make clean

CC      ?= cc
CFLAGS  ?= -std=c11 -O2 -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion
CPPFLAGS += -D_XOPEN_SOURCE=700 -Isrc

LIB_SRC  = src/options.c src/pattern.c src/tree.c src/strbuf.c
LIB_OBJ  = $(LIB_SRC:.c=.o)

.PHONY: all test unit cli valgrind clean

all: tree

tree: src/main.o $(LIB_OBJ)
	$(CC) $(CFLAGS) -o $@ $^

tests/test_unit: tests/test_unit.o $(LIB_OBJ)
	$(CC) $(CFLAGS) -o $@ $^

%.o: %.c src/*.h
	$(CC) $(CPPFLAGS) $(CFLAGS) -c -o $@ $<

test: unit cli

unit: tests/test_unit
	./tests/test_unit

cli: tree
	sh tests/cli_test.sh ./tree

valgrind: tests/test_unit
	valgrind --error-exitcode=1 --leak-check=full -q ./tests/test_unit

clean:
	rm -f tree tests/test_unit src/*.o tests/*.o
