# Convenience targets. Gradle targets need network access + the Android SDK;
# `make test-offline` needs only a JDK and a local Gradle install.
.PHONY: test test-offline test-app test-device build install clean

test:            ## Core domain tests via Gradle
	./gradlew :core:test

test-offline:    ## Core tests compiled with the Kotlin compiler bundled in Gradle
	./scripts/test-core-offline.sh

test-app:        ## ViewModel JVM tests (needs Android SDK)
	./gradlew :app:testDebugUnitTest

test-device:     ## Room instrumented tests on a connected device/emulator
	./gradlew :app:connectedAndroidTest

build:
	./gradlew :app:assembleDebug

install:
	./gradlew :app:installDebug

clean:
	rm -rf build core/build app/build .gradle
