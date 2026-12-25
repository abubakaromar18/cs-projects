"""symdiff: symbolic differentiation and simplification, from scratch.

>>> from symdiff import parse, derivative
>>> str(derivative(parse("x^2*sin(x)"), "x"))
'x^2*cos(x) + 2*x*sin(x)'
"""

from .diff import derivative, diff, gradient, jacobian, taylor
from .expr import (
    Add,
    Const,
    Expr,
    Func,
    Mul,
    Num,
    Pow,
    Sym,
    evaluate,
    free_symbols,
    substitute,
)
from .parser import ParseError, parse
from .printer import to_latex, to_str
from .simplify import simplify

__all__ = [
    "Add", "Const", "Expr", "Func", "Mul", "Num", "Pow", "Sym",
    "ParseError", "derivative", "diff", "evaluate", "free_symbols",
    "gradient", "jacobian", "parse", "simplify", "substitute", "taylor",
    "to_latex", "to_str",
]

__version__ = "1.0.0"
