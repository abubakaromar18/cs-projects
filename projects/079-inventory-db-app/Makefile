# Convenience wrapper. Maven is the real build; the `offline-*` targets compile and
# test with plain javac against locally installed jars (e.g. Debian/Ubuntu
# packages junit5 + libh2-java) for machines without Maven Central access.
JARS ?= /usr/share/java
H2   ?= $(JARS)/h2.jar
JUNIT ?= $(JARS)/junit-platform-console-standalone.jar
DB   ?= jdbc:h2:./inventory

.PHONY: build test run clean offline-build offline-test offline-run

build:
	mvn -q package -DskipTests

test:
	mvn -q test

run:
	mvn -q compile exec:java -Dexec.args="--db $(DB) $(ARGS)"

offline-build:
	javac --release 17 -d target/classes $$(find src/main -name '*.java')

offline-test: offline-build
	javac --release 17 -cp target/classes:$(JUNIT) -d target/test-classes $$(find src/test -name '*.java')
	java -jar $(JUNIT) execute -cp target/classes:target/test-classes:$(H2) --scan-classpath --disable-banner

offline-run: offline-build
	java -cp target/classes:$(H2) dev.csprojects.inventory.Main --db $(DB) $(ARGS)

clean:
	rm -rf target inventory.mv.db inventory.trace.db
