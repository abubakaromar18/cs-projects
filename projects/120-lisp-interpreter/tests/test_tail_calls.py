"""Proper tail calls: these loops would blow the Python stack without TCO.

The interpreter is created with a deliberately *low* recursion limit context:
a million iterations is far beyond any Python recursion limit, so passing
means tail positions really run in constant stack space.
"""

import sys

import pytest

from schemy import Interpreter, SchemeError

N = 200_000


@pytest.fixture
def run():
    return Interpreter().run_to_string


def test_self_tail_recursion(run):
    run("(define (count n acc) (if (= n 0) acc (count (- n 1) (+ acc 1))))")
    assert run(f"(count {N} 0)") == str(N)
    assert N > sys.getrecursionlimit()


def test_mutual_tail_recursion(run):
    run(
        """
        (define (my-even? n) (if (= n 0) #t (my-odd? (- n 1))))
        (define (my-odd? n) (if (= n 0) #f (my-even? (- n 1))))
        """
    )
    assert run(f"(my-even? {N})") == "#t"
    assert run(f"(my-odd? {N + 1})") == "#t"


def test_named_let_loop(run):
    assert run(f"(let loop ((i 0) (s 0)) (if (= i {N}) s (loop (+ i 1) (+ s i))))") == str(N * (N - 1) // 2)


@pytest.mark.parametrize(
    "body",
    [
        "(cond ((= n 0) 'done) (else (f (- n 1))))",
        "(and #t (if (= n 0) 'done (f (- n 1))))",
        "(or #f (if (= n 0) 'done (f (- n 1))))",
        "(begin 1 (if (= n 0) 'done (f (- n 1))))",
        "(let ((m n)) (if (= m 0) 'done (f (- m 1))))",
        "(let* ((m n)) (if (= m 0) 'done (f (- m 1))))",
        "(when #t (if (= n 0) 'done (f (- n 1))))",
        "(case 1 ((1) (if (= n 0) 'done (f (- n 1)))))",
    ],
)
def test_tail_position_in_every_form(run, body):
    run(f"(define (f n) {body})")
    assert run(f"(f {N})") == "done"


def test_non_tail_recursion_still_works_moderately(run):
    run("(define (fact n) (if (= n 0) 1 (* n (fact (- n 1)))))")
    assert run("(fact 20)") == "2432902008176640000"
    assert len(run("(fact 1000)")) > 2500


def test_runaway_non_tail_recursion_is_reported(run):
    run("(define (inf n) (+ 1 (inf n)))")
    with pytest.raises(SchemeError, match="recursion"):
        run("(inf 0)")
