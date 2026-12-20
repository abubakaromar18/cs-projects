# Convenience wrapper around CMake.
BUILD ?= build

.PHONY: all build test run clean

all: build

build:
	cmake -S . -B $(BUILD) -DCMAKE_BUILD_TYPE=Release
	cmake --build $(BUILD) -j

test: build
	cd $(BUILD) && ctest --output-on-failure

run: build
	./$(BUILD)/tetris

clean:
	rm -rf $(BUILD)
