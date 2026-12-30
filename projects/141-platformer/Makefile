.PHONY: build play demo test clean

# Build everything, including the MonoGame front end (needs nuget.org for MonoGame.Framework.DesktopGL).
build:
	dotnet build Platformer.sln

# Play the game in a window (keyboard or gamepad).
play:
	dotnet run --project src/Platformer.Game

# Headless: the autopilot bot plays a level and prints an event log + ASCII frames.
# Pass flags with ARGS, e.g. make demo ARGS="--level 2 --frames"
demo:
	dotnet run --project src/Platformer.Cli -- $(ARGS)

# Run the test suite (dependency-free console runner; exit code 1 on failure). Works offline.
test:
	dotnet run --project tests/Platformer.Tests

clean:
	dotnet clean Platformer.sln
	rm -rf src/*/bin src/*/obj tests/*/bin tests/*/obj
