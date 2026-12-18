#!/bin/sh
# End-to-end tests: run msh non-interactively and compare stdout (+ exit code).
# Usage: sh tests/integration.sh ./msh

MSH=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$WORK" || exit 1

pass=0
fail=0

# check NAME SCRIPT EXPECTED_STDOUT [EXPECTED_STATUS]
check() {
    name=$1 script=$2 want=$3 want_status=${4:-0}
    got=$("$MSH" -c "$script" 2>"$WORK/.stderr")
    status=$?
    if [ "$got" = "$want" ] && [ "$status" = "$want_status" ]; then
        pass=$((pass + 1))
    else
        fail=$((fail + 1))
        printf 'FAIL: %s\n  script:   %s\n  expected: [%s] status %s\n  got:      [%s] status %s\n  stderr:   %s\n' \
            "$name" "$script" "$want" "$want_status" "$got" "$status" "$(cat "$WORK/.stderr")"
    fi
}

# check_err NAME SCRIPT STDERR_FRAGMENT EXPECTED_STATUS
check_err() {
    name=$1 script=$2 frag=$3 want_status=$4
    "$MSH" -c "$script" >/dev/null 2>"$WORK/.stderr"
    status=$?
    if grep -qF -- "$frag" "$WORK/.stderr" && [ "$status" = "$want_status" ]; then
        pass=$((pass + 1))
    else
        fail=$((fail + 1))
        printf 'FAIL: %s\n  stderr: %s (status %s, wanted "%s" status %s)\n' \
            "$name" "$(cat "$WORK/.stderr")" "$status" "$frag" "$want_status"
    fi
}

nl='
'

# --- simple commands and quoting ---------------------------------------------
check "echo"                 'echo hello world'                 'hello world'
check "single quotes"        "echo 'a  |  b'"                   'a  |  b'
check "double quotes"        'echo "x;y && z"'                  'x;y && z'
check "backslash escape"     'echo a\ \ b'                      'a  b'
check "adjacent quoting"     "echo 'a'\"b\"c"                   'abc'
check "comment"              'echo hi # not printed'            'hi'
check "empty arg kept"       'printf "[%s]" "" x'               '[][x]'

# --- variables -----------------------------------------------------------------
check "assignment"           'X=42; echo $X'                    '42'
check "braces"               'X=ab; echo ${X}cd'                'abcd'
check "single quotes no exp" "X=1; echo '\$X'"                  '$X'
check "unset var vanishes"   'printf "[%s]" $NOPE x'            '[x]'
check "export to child"      'export GREETING=hey; sh -c "echo \$GREETING"' 'hey'
check "prefix assignment"    'FOO=bar sh -c "echo \$FOO"; echo "[$FOO]"' "bar$nl[]"
check "unset"                'X=1; unset X; echo "[$X]"'        '[]'
check "tilde"                'HOME=/h; echo ~ ~/x'              '/h /h/x'
check "dollar dollar"        'test $$ -gt 0 && echo ok'         'ok'
check "late expansion"       'cd /; echo $PWD'                  '/'

# --- exit status and && || -----------------------------------------------------
check "status of false"      'false; echo $?'                   '1'
check "and success"          'true && echo yes'                 'yes'
check "and failure"          'false && echo yes'                ''                 1
check "or"                   'false || echo fallback'           'fallback'
check "left-assoc chain"     'false && echo a || echo b'        'b'
check "chain skip"           'true || echo a && echo b'         'b'
check "not found = 127"      'definitely-not-a-cmd; echo $?'    '127'
check "exit code"            'exit 7'                           ''                 7
check "exit stops line"      'echo a; exit 3; echo b'           'a'                3
check "exit default status"  'false; exit'                      ''                 1

# --- pipes -----------------------------------------------------------------------
check "pipe"                 'echo hello | tr a-z A-Z'          'HELLO'
check "three stage pipe"     'printf "b\na\nb\n" | sort | uniq -c | wc -l' '2'
check "pipe status = last"   'false | true; echo $?'            '0'
check "pipe status fail"     'true | false; echo $?'            '1'
check "builtin in pipeline"  'pwd | cat'                        "$WORK"
check "cd in pipe is local"  'cd / | true; pwd'                 "$WORK"
check "large pipe"           'seq 1 100000 | tail -n 1'         '100000'

# --- redirection -------------------------------------------------------------
check "out + in"             'echo data > f1; cat < f1'          'data'
check "append"               'echo 1 > f2; echo 2 >> f2; cat f2' "1${nl}2"
check "truncate"             'echo long > f3; echo s > f3; cat f3' 's'
check "stderr to file"       'ls /nope 2> err; test -s err && echo has-err' 'has-err'
check "2>&1 into pipe"       'ls /nope 2>&1 | grep -c nope'     '1'
check "order matters"        'ls /nope 2>&1 > f4 | wc -l | tr -d " "' '1'
check "redirect only"        '> empty; test -f empty && test ! -s empty && echo ok' 'ok'
check "builtin redirect"     'pwd > p.txt; cat p.txt'           "$WORK"
check "builtin restores fd"  'pwd > /dev/null; echo visible'    'visible'
check "quoted file name"     'echo x > "my file"; cat my\ file' 'x'
check "redirect mid-args"    'echo > f5 a b; cat f5'            'a b'
check_err "missing input"    'cat < /no/such/file'              'No such file'     1
check_err "bad fd"           'echo x >&9'                       'bad file descriptor' 1

# --- builtins -------------------------------------------------------------------
check "cd and pwd"           'cd /tmp && pwd'                   '/tmp'
check "cd -"                 'cd /; cd /tmp; cd - >/dev/null; pwd' '/'
check "cd HOME"              'HOME=/; cd; pwd'                  '/'
check_err "cd missing"       'cd /no/such/dir'                  'No such file'     1
check "help"                 'help | head -1'                   'msh builtins:'
check_err "export invalid"   'export 1abc=x'                    'not a valid identifier' 1

# --- background jobs (non-interactive) -------------------------------------------
check "background + wait"    'sleep 0.2 & echo started; wait; echo finished' "started${nl}finished"
check "jobs lists running"   'sleep 1 & jobs'                   '[1]+  Running                sleep 1 &'
check "two jobs"             'sleep 1 & sleep 1 & jobs | wc -l' '2'
check "wait status"          'sh -c "exit 5" & wait %1; echo $?' '5'
check "bg output order"      'sh -c "sleep 0.1; echo late" & echo early; wait' "early${nl}late"
check_err "fg no job"        'fg'                               'no such job'      1

# --- syntax errors -----------------------------------------------------------
check_err "pipe at start"    '| ls'                             "unexpected token \`|'" 2
check_err "unterminated"     "echo 'oops"                       'unterminated'     2
check_err "dangling &&"      'ls &&'                            'end of input'     2

# --- script and stdin modes --------------------------------------------------
printf 'echo from script\nX=5\necho $X\nexit 4\necho never\n' > script.msh
got=$("$MSH" script.msh); status=$?
if [ "$got" = "from script${nl}5" ] && [ $status -eq 4 ]; then pass=$((pass + 1)); else
    fail=$((fail + 1)); echo "FAIL: script file: [$got] status $status"; fi

got=$(printf 'echo one\necho two | tr o 0\n' | "$MSH"); status=$?
if [ "$got" = "one${nl}tw0" ] && [ $status -eq 0 ]; then pass=$((pass + 1)); else
    fail=$((fail + 1)); echo "FAIL: stdin mode: [$got] status $status"; fi

echo "integration tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
