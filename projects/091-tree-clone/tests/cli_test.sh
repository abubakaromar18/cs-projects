#!/bin/sh
# cli_test.sh - end-to-end tests for the tree binary.
# Usage: sh tests/cli_test.sh ./tree
set -u

TREE=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
TMP=$(mktemp -d)
trap 'chmod -R u+rwx "$TMP" 2>/dev/null; rm -rf "$TMP"' EXIT
cd "$TMP" || exit 1

pass=0
fail=0

# expect NAME EXPECTED_STATUS EXPECTED_OUTPUT -- ARGS...
expect() {
    name=$1; want_status=$2; want=$3; shift 4
    got=$("$TREE" "$@" 2>/dev/null)
    status=$?
    if [ "$got" = "$(printf '%b' "$want")" ] && [ "$status" -eq "$want_status" ]; then
        pass=$((pass + 1))
    else
        fail=$((fail + 1))
        printf 'FAIL: %s\n  args: %s\n  want (%s):\n%s\n  got  (%s):\n%s\n' \
            "$name" "$*" "$want_status" "$(printf '%b' "$want")" "$status" "$got"
    fi
}

mkdir -p proj/src/net proj/tests proj/empty
echo hi > proj/README
echo x > proj/src/main.c
echo x > proj/src/net/socket.c
echo x > proj/tests/test.py
echo x > proj/.env

expect "default" 0 'proj\n|-- README\n|-- empty\n|-- src\n|   |-- main.c\n|   `-- net\n|       `-- socket.c\n`-- tests\n    `-- test.py\n\n4 directories, 4 files' \
    -- --ascii proj
cd proj
expect "dot root" 0 '.\n`-- README\n\n0 directories, 1 file' \
    -- --ascii -L1 -P README -I 'src|tests|empty' --prune
cd ..
expect "level 1" 0 'proj\n|-- README\n|-- empty\n|-- src\n`-- tests\n\n3 directories, 1 file' \
    -- --ascii -L 1 proj
expect "hidden" 0 'proj\n|-- .env\n`-- README' \
    -- --ascii -a -L1 -I 'src|tests|empty' --noreport proj
expect "pattern + prune" 0 'proj\n`-- src\n    |-- main.c\n    `-- net\n        `-- socket.c\n\n2 directories, 2 files' \
    -- --ascii -P '*.c' --prune proj
expect "dirsfirst" 0 'proj\n|-- empty\n|-- src\n|-- tests\n`-- README' \
    -- --ascii --dirsfirst -L1 --noreport proj
expect "two roots" 0 'proj/src/net\n`-- socket.c\nproj/tests\n`-- test.py\n\n0 directories, 2 files' \
    -- --ascii proj/src/net proj/tests
expect "missing root" 1 'nope  [error opening dir]\n\n0 directories, 0 files' \
    -- nope
expect "file as root" 1 'proj/README  [error opening dir]\n\n0 directories, 0 files' \
    -- proj/README
expect "bad level" 2 '' -- -L 0 proj
expect "unknown flag" 2 '' -- -q proj
expect "help" 0 "$("$TREE" --help)" -- --help

# UTF-8 drawing (the default)
expect "utf8" 0 'proj/src\n\342\224\234\342\224\200\342\224\200 main.c\n\342\224\224\342\224\200\342\224\200 net\n    \342\224\224\342\224\200\342\224\200 socket.c' \
    -- --noreport proj/src

# Symlink cycle must not loop forever.
ln -s .. proj/src/up
expect "symlink cycle" 0 'proj/src\n|-- main.c\n|-- net\n|   `-- socket.c\n`-- up -> ..\n\n2 directories, 2 files' \
    -- --ascii proj/src
rm proj/src/up

# Unreadable directory (skipped when running as root, which ignores modes).
if [ "$(id -u)" -ne 0 ]; then
    chmod 000 proj/empty
    expect "unreadable" 0 'proj\n|-- empty  [error opening dir: Permission denied]\n`-- tests\n    `-- test.py\n\n2 directories, 1 file' \
        -- --ascii -I 'src|README' proj
    chmod 755 proj/empty
fi

printf '%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
