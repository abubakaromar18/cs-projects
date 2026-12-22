#!/usr/bin/env bash
# Compiles and runs the :core unit tests WITHOUT network access or an Android SDK.
#
# A Gradle distribution already ships the Kotlin compiler, the Kotlin stdlib,
# kotlinx-coroutines and JUnit 4 in its lib/ folder (Gradle uses them for its
# own Kotlin DSL). This script borrows those jars, so it works on machines where
# Maven Central / Google Maven are unreachable. With network access, prefer:
#     ./gradlew :core:test
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GRADLE_HOME="${GRADLE_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v gradle)")")")}"
LIB="$GRADLE_HOME/lib"
[[ -d "$LIB" ]] || { echo "Gradle lib dir not found (set GRADLE_HOME)" >&2; exit 1; }

jar() {
  local f
  for f in "$LIB"/$1 "$LIB"/plugins/$1; do [[ -f "$f" ]] && { echo "$f"; return; }; done
  echo "Missing jar matching $1 in $LIB" >&2; exit 1
}
STDLIB=$(jar 'kotlin-stdlib-[0-9]*.jar')
COROUTINES=$(jar 'kotlinx-coroutines-core-jvm-*.jar')
JUNIT=$(jar 'junit-4*.jar')
HAMCREST=$(jar 'hamcrest-core-*.jar')
COMPILER_CP=$(printf '%s:' \
  "$(jar 'kotlin-compiler-embeddable-*.jar')" "$STDLIB" \
  "$(jar 'kotlin-script-runtime-*.jar')" "$(jar 'kotlin-reflect-*.jar')" \
  "$(jar 'kotlin-daemon-embeddable-*.jar')" "$(jar 'trove4j-*.jar')" \
  "$(jar 'annotations-[0-9]*.jar')" "$COROUTINES")

OUT="$ROOT/core/build/offline"
rm -rf "$OUT" && mkdir -p "$OUT/main" "$OUT/test"

kotlinc() { java -Xss8m -cp "$COMPILER_CP" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -nowarn -no-stdlib -no-reflect -jvm-target 17 "$@"; }

echo "==> Compiling core/src/main"
kotlinc -cp "$STDLIB:$COROUTINES" -d "$OUT/main" "$ROOT/core/src/main/kotlin"

echo "==> Compiling core/src/test"
kotlinc -cp "$STDLIB:$COROUTINES:$JUNIT:$HAMCREST:$OUT/main" -Xfriend-paths="$OUT/main" \
  -d "$OUT/test" "$ROOT/core/src/test/kotlin"

TESTS=$(cd "$OUT/test" && find . -name '*Test.class' | sed 's|^\./||; s|\.class$||; s|/|.|g' | sort)
echo "==> Running: $(echo $TESTS)"
java -cp "$STDLIB:$COROUTINES:$JUNIT:$HAMCREST:$OUT/main:$OUT/test" org.junit.runner.JUnitCore $TESTS
