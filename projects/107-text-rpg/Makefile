.PHONY: build run test clean

# Build everything (core library, CLI, tests).
build:
	dotnet build TextRpg.sln

# Play the game. Pass flags with ARGS, e.g. make run ARGS="--seed 7 --name Ada"
run:
	dotnet run --project src/TextRpg.Cli -- $(ARGS)

# Run the test suite (a dependency-free console runner; exit code 1 on failure).
test:
	dotnet run --project tests/TextRpg.Tests

clean:
	dotnet clean TextRpg.sln
	rm -rf src/*/bin src/*/obj tests/*/bin tests/*/obj
