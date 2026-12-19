"""The standard library of primitive procedures."""

from __future__ import annotations

import functools
import math
import operator
from typing import Any, Callable, TextIO

from .evaluator import Promise, apply_procedure, evaluate, gensym
from .printer import to_string
from .types import (
    NIL,
    UNSPECIFIED,
    Lambda,
    Pair,
    Primitive,
    SchemeError,
    String,
    Symbol,
    from_iterable,
    is_true,
)

# --------------------------------------------------------------------------- type helpers


def is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _num(x: Any, who: str) -> int | float:
    if not is_number(x):
        raise SchemeError(f"{who}: expected a number, got {to_string(x)}")
    return x


def _int(x: Any, who: str) -> int:
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if not isinstance(x, int) or isinstance(x, bool):
        raise SchemeError(f"{who}: expected an integer, got {to_string(x)}")
    return x


def _pair(x: Any, who: str) -> Pair:
    if not isinstance(x, Pair):
        raise SchemeError(f"{who}: expected a pair, got {to_string(x)}")
    return x


def _str(x: Any, who: str) -> str:
    if not isinstance(x, String):
        raise SchemeError(f"{who}: expected a string, got {to_string(x)}")
    return x.value


def _to_list(x: Any, who: str) -> list[Any]:
    if x is NIL:
        return []
    if not isinstance(x, Pair):
        raise SchemeError(f"{who}: expected a list, got {to_string(x)}")
    return list(x)


# --------------------------------------------------------------------------- equality


def eqv(a: Any, b: Any) -> bool:
    if a is b:
        return True
    if is_number(a) and is_number(b):
        return type(a) is type(b) and a == b
    return False


def equal(a: Any, b: Any) -> bool:
    """Structural equality, iterative on the cdr so long lists don't recurse deeply."""
    while isinstance(a, Pair) and isinstance(b, Pair):
        if not equal(a.car, b.car):
            return False
        a, b = a.cdr, b.cdr
    if isinstance(a, String) and isinstance(b, String):
        return a.value == b.value
    return eqv(a, b)


# --------------------------------------------------------------------------- arithmetic


def _add(*xs: Any) -> Any:
    return sum((_num(x, "+") for x in xs), 0)


def _mul(*xs: Any) -> Any:
    return functools.reduce(operator.mul, (_num(x, "*") for x in xs), 1)


def _sub(first: Any, *rest: Any) -> Any:
    first = _num(first, "-")
    if not rest:
        return -first
    return functools.reduce(operator.sub, (_num(x, "-") for x in rest), first)


def _div(first: Any, *rest: Any) -> Any:
    """Integer division stays exact when it divides evenly (no rationals here)."""
    nums = [_num(first, "/")] + [_num(x, "/") for x in rest]
    if len(nums) == 1:
        nums.insert(0, 1)
    result = nums[0]
    for d in nums[1:]:
        if d == 0:
            raise SchemeError("/: division by zero")
        if isinstance(result, int) and isinstance(d, int) and result % d == 0:
            result //= d
        else:
            result = result / d
    return result


def _compare(op: Callable[[Any, Any], bool], name: str) -> Callable[..., bool]:
    def compare(*xs: Any) -> bool:
        nums = [_num(x, name) for x in xs]
        if len(nums) < 2:
            raise SchemeError(f"{name}: expected at least 2 arguments")
        return all(op(a, b) for a, b in zip(nums, nums[1:]))

    return compare


def _quotient(a: Any, b: Any) -> int:
    a, b = _int(a, "quotient"), _int(b, "quotient")
    if b == 0:
        raise SchemeError("quotient: division by zero")
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q  # truncate toward zero


def _remainder(a: Any, b: Any) -> int:
    return _int(a, "remainder") - _int(b, "remainder") * _quotient(a, b)


def _modulo(a: Any, b: Any) -> int:
    a, b = _int(a, "modulo"), _int(b, "modulo")
    if b == 0:
        raise SchemeError("modulo: division by zero")
    return a % b  # Python's % already takes the sign of the divisor


def _sqrt(x: Any) -> Any:
    x = _num(x, "sqrt")
    if isinstance(x, int) and x >= 0:
        r = math.isqrt(x)
        if r * r == x:
            return r
    if x < 0:
        raise SchemeError("sqrt: complex numbers are not supported")
    return math.sqrt(x)


def _expt(b: Any, e: Any) -> Any:
    b, e = _num(b, "expt"), _num(e, "expt")
    if isinstance(b, int) and isinstance(e, int) and e < 0:
        return b**e  # becomes a float
    return b**e


# --------------------------------------------------------------------------- lists


def _list_tail(lst: Any, k: Any) -> Any:
    for _ in range(_int(k, "list-tail")):
        lst = _pair(lst, "list-tail").cdr
    return lst


def _append(*lists: Any) -> Any:
    if not lists:
        return NIL
    result = lists[-1]
    for lst in reversed(lists[:-1]):
        result = from_iterable(_to_list(lst, "append"), result)
    return result


def _length(lst: Any) -> int:
    return len(_to_list(lst, "length"))


def _is_list(x: Any) -> bool:
    while isinstance(x, Pair):
        x = x.cdr
    return x is NIL


def _mem(eq: Callable[[Any, Any], bool]) -> Callable[[Any, Any], Any]:
    def mem(x: Any, lst: Any) -> Any:
        while isinstance(lst, Pair):
            if eq(x, lst.car):
                return lst
            lst = lst.cdr
        return False

    return mem


def _ass(eq: Callable[[Any, Any], bool]) -> Callable[[Any, Any], Any]:
    def ass(x: Any, alist: Any) -> Any:
        for entry in _to_list(alist, "assoc"):
            if isinstance(entry, Pair) and eq(x, entry.car):
                return entry
        return False

    return ass


def _map(proc: Any, *lists: Any) -> Any:
    if not lists:
        raise SchemeError("map: expected at least one list")
    columns = zip(*(_to_list(lst, "map") for lst in lists))
    return from_iterable(apply_procedure(proc, list(col)) for col in columns)


def _for_each(proc: Any, *lists: Any) -> Any:
    for col in zip(*(_to_list(lst, "for-each") for lst in lists)):
        apply_procedure(proc, list(col))
    return UNSPECIFIED


def _filter(pred: Any, lst: Any) -> Any:
    return from_iterable(x for x in _to_list(lst, "filter") if is_true(apply_procedure(pred, [x])))


def _fold_left(proc: Any, init: Any, lst: Any) -> Any:
    acc = init
    for x in _to_list(lst, "fold-left"):
        acc = apply_procedure(proc, [acc, x])
    return acc


def _fold_right(proc: Any, init: Any, lst: Any) -> Any:
    acc = init
    for x in reversed(_to_list(lst, "fold-right")):
        acc = apply_procedure(proc, [x, acc])
    return acc


def _reduce(proc: Any, init: Any, lst: Any) -> Any:
    """SRFI-1 reduce: (reduce + 0 '(1 2 3)) => 6; returns init for the empty list."""
    items = _to_list(lst, "reduce")
    if not items:
        return init
    acc = items[0]
    for x in items[1:]:
        acc = apply_procedure(proc, [x, acc])
    return acc


def _sort(lst: Any, less: Any) -> Any:
    """Stable merge sort driven by a Scheme comparison procedure."""
    items = _to_list(lst, "sort")
    key = functools.cmp_to_key(
        lambda a, b: -1 if is_true(apply_procedure(less, [a, b])) else (1 if is_true(apply_procedure(less, [b, a])) else 0)
    )
    return from_iterable(sorted(items, key=key))


def _apply(proc: Any, *args: Any) -> Any:
    if not args:
        return apply_procedure(proc, [])
    spread = list(args[:-1]) + _to_list(args[-1], "apply")
    return apply_procedure(proc, spread)


def _set_car(p: Any, v: Any) -> Any:
    _pair(p, "set-car!").car = v
    return UNSPECIFIED


def _set_cdr(p: Any, v: Any) -> Any:
    _pair(p, "set-cdr!").cdr = v
    return UNSPECIFIED


# --------------------------------------------------------------------------- strings


def _number_to_string(n: Any) -> String:
    return String(to_string(_num(n, "number->string")))


def _string_to_number(s: Any) -> Any:
    from .reader import _parse_atom

    value = _parse_atom(_str(s, "string->number"))
    return value if is_number(value) else False


def _substring(s: Any, start: Any, end: Any = None) -> String:
    text = _str(s, "substring")
    stop = len(text) if end is None else _int(end, "substring")
    begin = _int(start, "substring")
    if not 0 <= begin <= stop <= len(text):
        raise SchemeError("substring: index out of range")
    return String(text[begin:stop])


# --------------------------------------------------------------------------- control


class ContinuationInvoked(Exception):
    """Raised to unwind the Python stack back to the matching call/cc."""

    def __init__(self, tag: object, value: Any) -> None:
        super().__init__("continuation invoked")
        self.tag = tag
        self.value = value


def _call_cc(proc: Any) -> Any:
    """Escape-only (one-shot, upward) continuations implemented with exceptions.

    The continuation can be used to jump *out* of a computation (early return,
    generators of a limited kind, error escapes). Re-entering a continuation
    after its call/cc has returned is not supported and raises an error.
    """
    tag = object()
    state = {"active": True}

    def k(*values: Any) -> Any:
        if not state["active"]:
            raise SchemeError("call/cc: continuation re-entry is not supported (escape-only)")
        raise ContinuationInvoked(tag, values[0] if len(values) == 1 else UNSPECIFIED)

    try:
        return apply_procedure(proc, [Primitive(k, "continuation")])
    except ContinuationInvoked as exc:
        if exc.tag is tag:
            return exc.value
        raise
    finally:
        state["active"] = False


def _error(message: Any, *irritants: Any) -> Any:
    text = message.value if isinstance(message, String) else to_string(message)
    if irritants:
        text += ": " + " ".join(to_string(i) for i in irritants)
    raise SchemeError(text)


def _force(p: Any) -> Any:
    return p.force() if isinstance(p, Promise) else p


def _stream_cdr(s: Any) -> Any:
    return _force(_pair(s, "stream-cdr").cdr)


# --------------------------------------------------------------------------- registry


def standard_procedures(out: TextIO, global_env: Any) -> dict[str, Callable[..., Any]]:
    """Return the name -> Python callable table. ``out`` receives display/write output."""

    def display(x: Any) -> Any:
        out.write(to_string(x, display=True))
        return UNSPECIFIED

    def write(x: Any) -> Any:
        out.write(to_string(x))
        return UNSPECIFIED

    def newline() -> Any:
        out.write("\n")
        return UNSPECIFIED

    def scheme_eval(expr: Any, env: Any = None) -> Any:
        return evaluate(expr, global_env if env is None else env)

    return {
        # numbers
        "+": _add,
        "-": _sub,
        "*": _mul,
        "/": _div,
        "=": _compare(operator.eq, "="),
        "<": _compare(operator.lt, "<"),
        ">": _compare(operator.gt, ">"),
        "<=": _compare(operator.le, "<="),
        ">=": _compare(operator.ge, ">="),
        "quotient": _quotient,
        "remainder": _remainder,
        "modulo": _modulo,
        "abs": lambda x: abs(_num(x, "abs")),
        "min": lambda *xs: min(_num(x, "min") for x in xs),
        "max": lambda *xs: max(_num(x, "max") for x in xs),
        "expt": _expt,
        "sqrt": _sqrt,
        "exact->inexact": lambda x: float(_num(x, "exact->inexact")),
        "inexact->exact": lambda x: int(_num(x, "inexact->exact")),
        "floor": lambda x: math.floor(_num(x, "floor")),
        "ceiling": lambda x: math.ceil(_num(x, "ceiling")),
        "round": lambda x: round(_num(x, "round")),
        "number?": is_number,
        "integer?": lambda x: isinstance(x, int) and not isinstance(x, bool) or (isinstance(x, float) and x.is_integer()),
        "zero?": lambda x: _num(x, "zero?") == 0,
        "positive?": lambda x: _num(x, "positive?") > 0,
        "negative?": lambda x: _num(x, "negative?") < 0,
        "even?": lambda x: _int(x, "even?") % 2 == 0,
        "odd?": lambda x: _int(x, "odd?") % 2 == 1,
        # pairs and lists
        "cons": lambda a, b: Pair(a, b),
        "car": lambda p: _pair(p, "car").car,
        "cdr": lambda p: _pair(p, "cdr").cdr,
        "cadr": lambda p: _pair(_pair(p, "cadr").cdr, "cadr").car,
        "cddr": lambda p: _pair(_pair(p, "cddr").cdr, "cddr").cdr,
        "caar": lambda p: _pair(_pair(p, "caar").car, "caar").car,
        "caddr": lambda p: _pair(_pair(_pair(p, "caddr").cdr, "caddr").cdr, "caddr").car,
        "set-car!": _set_car,
        "set-cdr!": _set_cdr,
        "list": lambda *xs: from_iterable(xs),
        "length": _length,
        "append": _append,
        "reverse": lambda lst: from_iterable(reversed(_to_list(lst, "reverse"))),
        "list-ref": lambda lst, k: _pair(_list_tail(lst, k), "list-ref").car,
        "list-tail": _list_tail,
        "memq": _mem(lambda a, b: a is b),
        "memv": _mem(eqv),
        "member": _mem(equal),
        "assq": _ass(lambda a, b: a is b),
        "assv": _ass(eqv),
        "assoc": _ass(equal),
        "null?": lambda x: x is NIL,
        "pair?": lambda x: isinstance(x, Pair),
        "list?": _is_list,
        "map": _map,
        "for-each": _for_each,
        "filter": _filter,
        "fold-left": _fold_left,
        "fold-right": _fold_right,
        "reduce": _reduce,
        "sort": _sort,
        "apply": _apply,
        # predicates / equality
        "eq?": eqv,  # small ints are shared, so eqv is a faithful stand-in
        "eqv?": eqv,
        "equal?": equal,
        "not": lambda x: x is False,
        "boolean?": lambda x: isinstance(x, bool),
        "symbol?": lambda x: isinstance(x, Symbol),
        "string?": lambda x: isinstance(x, String),
        "procedure?": lambda x: isinstance(x, (Lambda, Primitive)),
        # strings and symbols
        "string-length": lambda s: len(_str(s, "string-length")),
        "string-append": lambda *ss: String("".join(_str(s, "string-append") for s in ss)),
        "substring": _substring,
        "string=?": lambda a, b: _str(a, "string=?") == _str(b, "string=?"),
        "string<?": lambda a, b: _str(a, "string<?") < _str(b, "string<?"),
        "string-upcase": lambda s: String(_str(s, "string-upcase").upper()),
        "string->symbol": lambda s: Symbol(_str(s, "string->symbol")),
        "symbol->string": lambda s: String(str(s)) if isinstance(s, Symbol) else _error(String("symbol->string: expected a symbol")),
        "number->string": _number_to_string,
        "string->number": _string_to_number,
        "gensym": gensym,
        # I/O
        "display": display,
        "write": write,
        "newline": newline,
        # control
        "call-with-current-continuation": _call_cc,
        "call/cc": _call_cc,
        "error": _error,
        "force": _force,
        "eval": scheme_eval,
        "void": lambda *_: UNSPECIFIED,
        # streams (SICP)
        "stream-car": lambda s: _pair(s, "stream-car").car,
        "stream-cdr": _stream_cdr,
        "stream-null?": lambda x: x is NIL,
        "the-empty-stream": NIL,
    }
