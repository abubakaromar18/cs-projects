#!/usr/bin/env bash
# End-to-end tests for bin/payroll: golden-file comparison of the
# register, reject list and console summary, plus return codes.
set -uo pipefail
cd "$(dirname "$0")/.."

BIN=./bin/payroll
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
pass=0 fail=0

ok()   { echo "  PASS  $1"; pass=$((pass + 1)); }
bad()  { echo "  FAIL  $1"; fail=$((fail + 1)); }
check_rc() { # name expected actual
    if [ "$2" -eq "$3" ]; then ok "$1 (rc=$3)"; else bad "$1: expected rc $2, got $3"; fi
}
check_same() { # name expected-file actual-file
    if diff -u "$2" "$3" > "$tmp/diff"; then ok "$1"; else bad "$1"; cat "$tmp/diff"; fi
}
run_payroll() { # input register rejects console
    EMPFILE="$1" RPTFILE="$2" ERRFILE="$3" PAYROLL_DATE=2026-12-11 \
        "$BIN" > "$4" 2> "$4.err"
}

echo "payroll integration tests"

# 1. Sample data: 20 good records, 5 bad ones -> RC 4 (warning).
run_payroll data/employees.dat "$tmp/reg.txt" "$tmp/rej.txt" "$tmp/out.txt"
check_rc   "sample run returns warning" 4 $?
check_same "register matches golden file" tests/expected/register.txt "$tmp/reg.txt"
check_same "rejects match golden file"   tests/expected/rejects.txt  "$tmp/rej.txt"
check_same "console summary matches"     tests/expected/console.txt  "$tmp/out.txt"

# 2. Clean input -> RC 0 and the hand-checked net pay figures.
run_payroll tests/fixtures/clean.dat "$tmp/reg2.txt" "$tmp/rej2.txt" "$tmp/out2.txt"
check_rc "clean run returns zero" 0 $?
if grep -q "^100001 .* 719.90$" "$tmp/reg2.txt" && grep -q "^100002 .* 1,040.92$" "$tmp/reg2.txt"; then
    ok "clean run net pay 719.90 / 1,040.92"
else
    bad "clean run net pay"; cat "$tmp/reg2.txt"
fi
if grep -q "GRAND TOTAL (2 EMPLOYEES) .* 1,760.82$" "$tmp/reg2.txt"; then
    ok "clean run grand total"
else
    bad "clean run grand total"
fi

# 3. Empty input -> still a report with a zero grand total.
: > "$tmp/empty.dat"
run_payroll "$tmp/empty.dat" "$tmp/reg3.txt" "$tmp/rej3.txt" "$tmp/out3.txt"
check_rc "empty input returns zero" 0 $?
if grep -q "GRAND TOTAL (0 EMPLOYEES)" "$tmp/reg3.txt"; then ok "empty input grand total"; else bad "empty input grand total"; fi

# 4. Missing input file -> RC 12 and a message on stderr.
run_payroll "$tmp/does-not-exist.dat" "$tmp/reg4.txt" "$tmp/rej4.txt" "$tmp/out4.txt"
check_rc "missing input abends" 12 $?
if grep -q "CANNOT OPEN EMPFILE" "$tmp/out4.txt.err"; then ok "abend message on stderr"; else bad "abend message on stderr"; fi

echo
echo "$((pass + fail)) checks, $fail failed"
[ "$fail" -eq 0 ]
