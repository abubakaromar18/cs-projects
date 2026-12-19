"""High-level interpreter object: owns the global environment and runs source text."""

from __future__ import annotations

import io
import sys
from typing import Any, TextIO

from .builtins import ContinuationInvoked, standard_procedures
from .environment import Environment
from .evaluator import evaluate
from .printer import to_string
from .reader import parse_all
from .types import UNSPECIFIED, Primitive, SchemeError, Symbol

# Library procedures written in Scheme itself, loaded into every interpreter.
PRELUDE = r"""
(define (iota n . start)
  (let loop ((i (- n 1)) (acc '()))
    (if (< i 0)
        acc
        (loop (- i 1) (cons (+ i (if (null? start) 0 (car start))) acc)))))

(define (assert-equal expected actual)
  (if (equal? expected actual)
      #t
      (error "assertion failed, expected" expected 'got actual)))

(define (stream-take s n)
  (if (or (= n 0) (stream-null? s))
      '()
      (cons (stream-car s) (stream-take (stream-cdr s) (- n 1)))))

(define-macro (swap! a b)
  (let ((tmp (gensym)))
    `(let ((,tmp ,a))
       (set! ,a ,b)
       (set! ,b ,tmp))))
"""


class Interpreter:
    """A Scheme interpreter instance with its own global environment.

    >>> Interpreter().run("(define (sq x) (* x x)) (sq 12)")
    144
    """

    def __init__(self, out: TextIO | None = None, recursion_limit: int = 20_000) -> None:
        self.out: TextIO = out if out is not None else sys.stdout
        self.global_env = Environment()
        for name, value in standard_procedures(self.out, self.global_env).items():
            self.global_env.define(Symbol(name), Primitive(value, name) if callable(value) else value)
        # Non-tail recursion (e.g. a naive (fact 2000)) still uses the Python
        # stack, so give it room. Tail calls never do.
        if sys.getrecursionlimit() < recursion_limit:
            sys.setrecursionlimit(recursion_limit)
        self.run(PRELUDE)

    def eval(self, expr: Any) -> Any:
        """Evaluate one already-parsed expression in the global environment."""
        try:
            return evaluate(expr, self.global_env)
        except ContinuationInvoked:
            raise SchemeError("continuation invoked outside its dynamic extent") from None
        except RecursionError:
            raise SchemeError("maximum recursion depth exceeded (non-tail recursion too deep)") from None

    def run(self, source: str) -> Any:
        """Evaluate every expression in ``source``; return the last value."""
        result: Any = UNSPECIFIED
        for expr in parse_all(source):
            result = self.eval(expr)
        return result

    def run_to_string(self, source: str) -> str:
        """Evaluate ``source`` and return its printed result (handy for tests)."""
        return to_string(self.run(source))


def capture_output(source: str) -> str:
    """Run a program and return everything it printed with display/write/newline."""
    buf = io.StringIO()
    Interpreter(out=buf).run(source)
    return buf.getvalue()
