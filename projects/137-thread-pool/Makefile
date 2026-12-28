CXX      ?= g++
CXXFLAGS ?= -std=c++17 -Wall -Wextra -Wpedantic -O2 -g
CPPFLAGS  = -Iinclude
LDFLAGS  += -pthread

BUILD   = build
HEADERS = $(wildcard include/threadpool/*.hpp)

.PHONY: all test demo tsan asan clean

all: $(BUILD)/test_thread_pool $(BUILD)/primes

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/test_thread_pool: tests/test_thread_pool.cpp $(HEADERS) | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $< -o $@ $(LDFLAGS)

$(BUILD)/primes: examples/primes.cpp $(HEADERS) | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $< -o $@ $(LDFLAGS)

test: $(BUILD)/test_thread_pool
	./$(BUILD)/test_thread_pool

demo: $(BUILD)/primes
	./$(BUILD)/primes

# Rebuild under ThreadSanitizer to detect data races.
tsan: clean
	$(MAKE) test CXXFLAGS="-std=c++17 -Wall -Wextra -g -O1 -fsanitize=thread"

# Rebuild under AddressSanitizer + UBSan.
asan: clean
	$(MAKE) test CXXFLAGS="-std=c++17 -Wall -Wextra -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer"

clean:
	rm -rf $(BUILD)
