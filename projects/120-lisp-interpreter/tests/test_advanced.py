"""Continuations, macros, promises and streams."""

import pytest

from schemy import Interpreter, SchemeError
from schemy.__main__ import main


@pytest.fixture
def run():
    return Interpreter().run_to_string


def test_call_cc_early_exit(run):
    run(
        """
        (define (find-first pred lst)
          (call/cc
            (lambda (return)
              (for-each (lambda (x) (if (pred x) (return x))) lst)
              #f)))
        """
    )
    assert run("(find-first even? '(1 3 4 5 6))") == "4"
    assert run("(find-first even? '(1 3 5))") == "#f"


def test_call_cc_normal_return(run):
    assert run("(+ 1 (call/cc (lambda (k) 10)))") == "11"
    assert run("(+ 1 (call/cc (lambda (k) (* 100 (k 10)))))") == "11"


def test_nested_continuations_unwind_to_right_place(run):
    assert run("(call/cc (lambda (outer) (+ 1 (call/cc (lambda (inner) (outer 5))))))") == "5"


def test_reentry_is_rejected(run):
    run("(define saved #f) (+ 1 (call/cc (lambda (k) (set! saved k) 1)))")
    with pytest.raises(SchemeError, match="escape-only"):
        run("(saved 5)")


def test_define_macro(run):
    run("(define-macro (my-unless c . body) `(if ,c #f (begin ,@body)))")
    assert run("(my-unless #f 1 2)") == "2"
    assert run("(my-unless #t (error \"never evaluated\"))") == "#f"


def test_swap_macro_uses_gensym(run):
    # The temp variable is gensym'd, so a user variable named tmp is safe.
    assert run("(let ((tmp 1) (y 2)) (swap! tmp y) (list tmp y))") == "(2 1)"


def test_macro_recursive_expansion(run):
    run(
        """
        (define-macro (my-or . xs)
          (if (null? xs) #f
              (let ((t (gensym)))
                `(let ((,t ,(car xs))) (if ,t ,t (my-or ,@(cdr xs)))))))
        """
    )
    assert run("(my-or #f #f 3)") == "3"


def test_delay_force_memoises(run):
    run("(define n 0) (define p (delay (begin (set! n (+ n 1)) n)))")
    assert run("(list (force p) (force p) n)") == "(1 1 1)"


def test_infinite_streams(run):
    run(
        """
        (define (ints-from n) (cons-stream n (ints-from (+ n 1))))
        (define (stream-filter pred s)
          (if (pred (stream-car s))
              (cons-stream (stream-car s) (stream-filter pred (stream-cdr s)))
              (stream-filter pred (stream-cdr s))))
        (define (sieve s)
          (cons-stream (stream-car s)
                       (sieve (stream-filter (lambda (x) (not (= 0 (remainder x (stream-car s)))))
                                             (stream-cdr s)))))
        """
    )
    assert run("(stream-take (sieve (ints-from 2)) 10)") == "(2 3 5 7 11 13 17 19 23 29)"


def test_cli_eval(capsys):
    assert main(["-e", "(map (lambda (x) (* x x)) '(1 2 3))"]) == 0
    assert capsys.readouterr().out.strip() == "(1 4 9)"


def test_cli_runs_example_files(capsys, tmp_path):
    src = tmp_path / "prog.scm"
    src.write_text('(display "hello") (newline)')
    assert main([str(src)]) == 0
    assert capsys.readouterr().out == "hello\n"


def test_cli_reports_errors(capsys):
    assert main(["-e", "(car 1)"]) == 1
    assert "expected a pair" in capsys.readouterr().err
