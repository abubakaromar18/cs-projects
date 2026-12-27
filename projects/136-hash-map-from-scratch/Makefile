CC      ?= cc
CFLAGS  ?= -std=c11 -Wall -Wextra -Wpedantic -O2 -g
CPPFLAGS = -Iinclude
AR      ?= ar

BUILD   = build
LIB     = $(BUILD)/libhashmap.a

.PHONY: all lib test bench demo valgrind sanitize clean

all: lib $(BUILD)/test_hashmap $(BUILD)/bench $(BUILD)/wordfreq

lib: $(LIB)

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/hashmap.o: src/hashmap.c include/hashmap.h | $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

$(LIB): $(BUILD)/hashmap.o
	$(AR) rcs $@ $^

$(BUILD)/test_hashmap: tests/test_hashmap.c $(LIB)
	$(CC) $(CPPFLAGS) $(CFLAGS) $< $(LIB) -o $@

$(BUILD)/bench: bench/bench.c $(LIB)
	$(CC) $(CPPFLAGS) $(CFLAGS) $< $(LIB) -o $@

$(BUILD)/wordfreq: examples/wordfreq.c $(LIB)
	$(CC) $(CPPFLAGS) $(CFLAGS) $< $(LIB) -o $@

test: $(BUILD)/test_hashmap
	./$(BUILD)/test_hashmap

# N defaults to one million keys; override with `make bench N=100000`.
N ?= 1000000
bench: $(BUILD)/bench
	./$(BUILD)/bench $(N) int
	@echo
	./$(BUILD)/bench $(N) string

demo: $(BUILD)/wordfreq
	./$(BUILD)/wordfreq 10 < README.md

valgrind: $(BUILD)/test_hashmap
	valgrind --leak-check=full --error-exitcode=1 -q ./$(BUILD)/test_hashmap

# Rebuild with AddressSanitizer + UBSan and run the tests.
sanitize: clean
	$(MAKE) test CFLAGS="-std=c11 -Wall -Wextra -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer"

clean:
	rm -rf $(BUILD)
