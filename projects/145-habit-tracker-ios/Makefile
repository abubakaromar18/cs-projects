.PHONY: build test xcode clean

# HabitCore (model, streaks, persistence, widget snapshot) — macOS or Linux.
build:
	swift build

test:
	swift test

# The SwiftUI app and widget — macOS with Xcode 15+ and XcodeGen.
xcode:
	xcodegen generate
	open HabitTracker.xcodeproj

clean:
	rm -rf .build HabitTracker.xcodeproj
