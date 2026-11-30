# Convenience wrapper. Maven is the real build; the `offline-*` targets compile and
# test with plain javac against a locally installed JUnit console jar (e.g. the
# Debian/Ubuntu `junit5` package) for machines without Maven Central access.
JARS  ?= /usr/share/java
JUNIT ?= $(JARS)/junit-platform-console-standalone.jar

.PHONY: build test run run-text clean offline-build offline-test offline-run offline-jar

build:
	mvn -q package -DskipTests

test:
	mvn -q test

run:
	mvn -q compile exec:java -Dexec.args="$(ARGS)"

run-text:
	mvn -q compile exec:java -Dexec.args="--text $(ARGS)"

offline-build:
	javac --release 17 -d target/classes $$(find src/main -name '*.java')

offline-test: offline-build
	javac --release 17 -cp target/classes:$(JUNIT) -d target/test-classes $$(find src/test -name '*.java')
	java -Djava.awt.headless=true -jar $(JUNIT) execute --class-path target/classes:target/test-classes \
		--scan-class-path --disable-banner

offline-jar: offline-build
	jar --create --file target/minesweeper.jar --main-class dev.csprojects.minesweeper.Main -C target/classes .

offline-run: offline-build
	java -cp target/classes dev.csprojects.minesweeper.Main $(ARGS)

clean:
	rm -rf target
