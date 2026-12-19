"""The evaluator: special forms, procedure application and proper tail calls.

Tail-call optimisation
----------------------
A naive recursive evaluator grows the Python stack on every Scheme call, so a
loop written as tail recursion would overflow after ~1000 iterations. Here
``evaluate`` is a *trampoline*: whenever an expression is in tail position
(the branch of an ``if``, the last expression of a body, the chosen ``cond``
clause, a procedure body, ...) we do not recurse — we replace ``expr`` and
``env`` and go round the ``while`` loop again. Special-form handlers signal
this by returning a ``TailCall`` instead of a value. Only *non*-tail
sub-expressions (operands, ``if`` tests, ...) use real recursion.
"""

from __future__ import annotations

import itertools
from typing import Any, Callable

from .environment import Environment
from .types import (
    NIL,
    UNSPECIFIED,
    Lambda,
    Pair,
    Primitive,
    SchemeError,
    Symbol,
    from_iterable,
    is_true,
)


class TailCall:
    """Instruction to the trampoline: continue by evaluating ``expr`` in ``env``."""

    __slots__ = ("expr", "env")

    def __init__(self, expr: Any, env: Environment) -> None:
        self.expr = expr
        self.env = env


class Macro:
    """A non-hygienic macro: a procedure from unevaluated forms to a new form."""

    def __init__(self, proc: Lambda, name: str) -> None:
        self.proc = proc
        self.name = name

    def __repr__(self) -> str:
        return f"#<macro {self.name}>"


class Promise:
    """Result of ``delay``: evaluated at most once by ``force`` (memoised)."""

    def __init__(self, expr: Any, env: Environment) -> None:
        self.expr: Any = expr
        self.env: Environment | None = env
        self.done = False
        self.value: Any = None

    def force(self) -> Any:
        if not self.done:
            value = evaluate(self.expr, self.env)  # type: ignore[arg-type]
            if not self.done:  # a re-entrant force may have finished first
                self.value, self.done = value, True
                self.expr = self.env = None  # release captured environment
        return self.value

    def __repr__(self) -> str:
        return "#<promise>"


SpecialForm = Callable[[Any, Environment], Any]
SPECIAL_FORMS: dict[Symbol, SpecialForm] = {}


def special(name: str) -> Callable[[SpecialForm], SpecialForm]:
    def register(fn: SpecialForm) -> SpecialForm:
        SPECIAL_FORMS[Symbol(name)] = fn
        return fn

    return register


# --------------------------------------------------------------------------- helpers


def _list(form: Any, what: str) -> list[Any]:
    try:
        return list(form) if form is not NIL else []
    except SchemeError:
        raise SchemeError(f"malformed {what}") from None


def _expect(args: list[Any], lo: int, hi: int | None, what: str) -> None:
    if len(args) < lo or (hi is not None and len(args) > hi):
        raise SchemeError(f"bad syntax in {what}")


def _body_tail(body: Any, env: Environment) -> Any:
    """Evaluate all but the last body form; return the last as a TailCall."""
    if body is NIL:
        return UNSPECIFIED
    while body.cdr is not NIL:
        evaluate(body.car, env)
        body = body.cdr
    return TailCall(body.car, env)


def _parse_params(spec: Any) -> tuple[list[Symbol], Symbol | None]:
    """Parse ``(a b)``, ``(a . rest)`` or ``args`` into fixed params and a rest name."""
    params: list[Symbol] = []
    while isinstance(spec, Pair):
        if not isinstance(spec.car, Symbol):
            raise SchemeError(f"parameter must be a symbol, got {spec.car!r}")
        params.append(spec.car)
        spec = spec.cdr
    if spec is NIL:
        return params, None
    if isinstance(spec, Symbol):
        return params, spec
    raise SchemeError("malformed parameter list")


def make_lambda(spec: Any, body: Any, env: Environment, name: str = "lambda") -> Lambda:
    params, rest = _parse_params(spec)
    if len(set(params) | ({rest} if rest else set())) != len(params) + (1 if rest else 0):
        raise SchemeError("duplicate parameter name")
    if body is NIL:
        raise SchemeError("lambda body must not be empty")
    return Lambda(params, rest, body, env, name)


def bind_arguments(proc: Lambda, args: list[Any]) -> Environment:
    """Create the call frame for ``proc`` applied to ``args``."""
    n = len(proc.params)
    if len(args) < n or (proc.rest is None and len(args) > n):
        expected = f"{n}" if proc.rest is None else f"at least {n}"
        raise SchemeError(f"{proc.name}: expected {expected} argument(s), got {len(args)}")
    frame: dict[Symbol, Any] = dict(zip(proc.params, args))
    if proc.rest is not None:
        frame[proc.rest] = from_iterable(args[n:])
    return Environment(frame, proc.env)


# --------------------------------------------------------------------------- special forms


@special("quote")
def _quote(args: Any, env: Environment) -> Any:
    parts = _list(args, "quote")
    _expect(parts, 1, 1, "quote")
    return parts[0]


@special("if")
def _if(args: Any, env: Environment) -> Any:
    parts = _list(args, "if")
    _expect(parts, 2, 3, "if")
    if is_true(evaluate(parts[0], env)):
        return TailCall(parts[1], env)
    return TailCall(parts[2], env) if len(parts) == 3 else UNSPECIFIED


@special("define")
def _define(args: Any, env: Environment) -> Any:
    if not isinstance(args, Pair):
        raise SchemeError("bad syntax in define")
    target = args.car
    if isinstance(target, Pair):  # (define (name . params) body...)
        name = target.car
        if not isinstance(name, Symbol):
            raise SchemeError("define: procedure name must be a symbol")
        env.define(name, make_lambda(target.cdr, args.cdr, env, str(name)))
        return UNSPECIFIED
    if not isinstance(target, Symbol):
        raise SchemeError("define: expected a symbol")
    parts = _list(args.cdr, "define")
    _expect(parts, 0, 1, "define")
    value = evaluate(parts[0], env) if parts else UNSPECIFIED
    if isinstance(value, Lambda) and value.name == "lambda":
        value.name = str(target)  # nicer error messages and printing
    env.define(target, value)
    return UNSPECIFIED


@special("set!")
def _set(args: Any, env: Environment) -> Any:
    parts = _list(args, "set!")
    _expect(parts, 2, 2, "set!")
    if not isinstance(parts[0], Symbol):
        raise SchemeError("set!: expected a symbol")
    env.assign(parts[0], evaluate(parts[1], env))
    return UNSPECIFIED


@special("lambda")
def _lambda(args: Any, env: Environment) -> Any:
    if not isinstance(args, Pair):
        raise SchemeError("bad syntax in lambda")
    return make_lambda(args.car, args.cdr, env)


@special("begin")
def _begin(args: Any, env: Environment) -> Any:
    return _body_tail(args, env)


def _bindings(form: Any, what: str) -> list[tuple[Symbol, Any]]:
    out = []
    for binding in _list(form, what):
        parts = _list(binding, what)
        if len(parts) not in (1, 2) or not isinstance(parts[0], Symbol):
            raise SchemeError(f"malformed binding in {what}")
        out.append((parts[0], parts[1] if len(parts) == 2 else UNSPECIFIED))
    return out


@special("let")
def _let(args: Any, env: Environment) -> Any:
    if not isinstance(args, Pair):
        raise SchemeError("bad syntax in let")
    if isinstance(args.car, Symbol):  # named let: (let loop ((i 0)) body...)
        name, rest = args.car, args.cdr
        if not isinstance(rest, Pair):
            raise SchemeError("bad syntax in named let")
        bindings = _bindings(rest.car, "let")
        loop_env = Environment({}, env)
        proc = make_lambda(from_iterable(n for n, _ in bindings), rest.cdr, loop_env, str(name))
        loop_env.define(name, proc)
        values = [evaluate(e, env) for _, e in bindings]
        return _body_tail(proc.body, bind_arguments(proc, values))
    bindings = _bindings(args.car, "let")
    frame = {name: evaluate(e, env) for name, e in bindings}
    return _body_tail(args.cdr, Environment(frame, env))


@special("let*")
def _let_star(args: Any, env: Environment) -> Any:
    if not isinstance(args, Pair):
        raise SchemeError("bad syntax in let*")
    for name, e in _bindings(args.car, "let*"):
        env = Environment({name: evaluate(e, env)}, env)
    return _body_tail(args.cdr, Environment({}, env))


@special("letrec")
@special("letrec*")
def _letrec(args: Any, env: Environment) -> Any:
    if not isinstance(args, Pair):
        raise SchemeError("bad syntax in letrec")
    new_env = Environment({}, env)
    bindings = _bindings(args.car, "letrec")
    for name, _ in bindings:
        new_env.define(name, UNSPECIFIED)
    for name, e in bindings:
        value = evaluate(e, new_env)
        if isinstance(value, Lambda) and value.name == "lambda":
            value.name = str(name)
        new_env.define(name, value)
    return _body_tail(args.cdr, new_env)


_ELSE = Symbol("else")
_ARROW = Symbol("=>")


@special("cond")
def _cond(args: Any, env: Environment) -> Any:
    for clause in _list(args, "cond"):
        if not isinstance(clause, Pair):
            raise SchemeError("malformed cond clause")
        if clause.car is _ELSE:
            return _body_tail(clause.cdr, env)
        test = evaluate(clause.car, env)
        if is_true(test):
            if clause.cdr is NIL:
                return test
            if isinstance(clause.cdr, Pair) and clause.cdr.car is _ARROW:  # (test => proc)
                proc = evaluate(clause.cdr.cdr.car, env)
                return apply_procedure(proc, [test])
            return _body_tail(clause.cdr, env)
    return UNSPECIFIED


@special("case")
def _case(args: Any, env: Environment) -> Any:
    if not isinstance(args, Pair):
        raise SchemeError("bad syntax in case")
    from .builtins import eqv

    key = evaluate(args.car, env)
    for clause in _list(args.cdr, "case"):
        if clause.car is _ELSE or any(eqv(key, d) for d in clause.car):
            return _body_tail(clause.cdr, env)
    return UNSPECIFIED


@special("and")
def _and(args: Any, env: Environment) -> Any:
    if args is NIL:
        return True
    while args.cdr is not NIL:
        if not is_true(evaluate(args.car, env)):
            return False
        args = args.cdr
    return TailCall(args.car, env)


@special("or")
def _or(args: Any, env: Environment) -> Any:
    if args is NIL:
        return False
    while args.cdr is not NIL:
        value = evaluate(args.car, env)
        if is_true(value):
            return value
        args = args.cdr
    return TailCall(args.car, env)


@special("when")
def _when(args: Any, env: Environment) -> Any:
    return _body_tail(args.cdr, env) if is_true(evaluate(args.car, env)) else UNSPECIFIED


@special("unless")
def _unless(args: Any, env: Environment) -> Any:
    return UNSPECIFIED if is_true(evaluate(args.car, env)) else _body_tail(args.cdr, env)


@special("delay")
def _delay(args: Any, env: Environment) -> Any:
    return Promise(args.car, env)


@special("cons-stream")
def _cons_stream(args: Any, env: Environment) -> Any:
    """SICP-style streams: (cons-stream a b) == (cons a (delay b))."""
    return Pair(evaluate(args.car, env), Promise(args.cdr.car, env))


@special("define-macro")
def _define_macro(args: Any, env: Environment) -> Any:
    """(define-macro (name . params) body...) — receives unevaluated forms."""
    target = args.car
    if not isinstance(target, Pair) or not isinstance(target.car, Symbol):
        raise SchemeError("define-macro: expected (name . params)")
    env.define(target.car, Macro(make_lambda(target.cdr, args.cdr, env, str(target.car)), str(target.car)))
    return UNSPECIFIED


_QUASI, _UNQUOTE, _SPLICE = Symbol("quasiquote"), Symbol("unquote"), Symbol("unquote-splicing")


def _quasi(template: Any, env: Environment, depth: int) -> Any:
    """Expand a quasiquote template, tracking nesting depth for nested backquotes."""
    if not isinstance(template, Pair):
        return template
    head = template.car
    if head is _UNQUOTE:
        if depth == 1:
            return evaluate(template.cdr.car, env)
        return from_iterable([_UNQUOTE, _quasi(template.cdr.car, env, depth - 1)])
    if head is _QUASI:
        return from_iterable([_QUASI, _quasi(template.cdr.car, env, depth + 1)])
    if isinstance(head, Pair) and head.car is _SPLICE and depth == 1:
        spliced = evaluate(head.cdr.car, env)
        rest = _quasi(template.cdr, env, depth)
        return from_iterable(_list(spliced, "unquote-splicing"), rest)
    return Pair(_quasi(head, env, depth), _quasi(template.cdr, env, depth))


@special("quasiquote")
def _quasiquote(args: Any, env: Environment) -> Any:
    return _quasi(args.car, env, 1)


# --------------------------------------------------------------------------- core loop


def evaluate(expr: Any, env: Environment) -> Any:
    """Evaluate ``expr`` in ``env``. Tail positions loop instead of recursing."""
    while True:
        if isinstance(expr, Symbol):
            return env.lookup(expr)
        if not isinstance(expr, Pair):
            return expr  # numbers, strings, booleans, ... are self-evaluating

        op = expr.car
        if isinstance(op, Symbol):
            form = SPECIAL_FORMS.get(op)
            if form is not None:
                try:
                    result = form(expr.cdr, env)
                except (AttributeError, TypeError):
                    # Handlers walk .car/.cdr directly; a malformed form like
                    # (when) or (delay) surfaces here as a Python error.
                    raise SchemeError(f"bad syntax in {op}") from None
                if isinstance(result, TailCall):
                    expr, env = result.expr, result.env
                    continue
                return result

        proc = evaluate(op, env)

        if isinstance(proc, Macro):  # expand, then evaluate the expansion in place
            expr = apply_procedure(proc.proc, _list(expr.cdr, "macro call"))
            continue

        args = [evaluate(a, env) for a in _list(expr.cdr, "procedure call")]

        if isinstance(proc, Lambda):
            # Tail call into the procedure body: no Python stack growth.
            env = bind_arguments(proc, args)
            result = _body_tail(proc.body, env)
            if isinstance(result, TailCall):
                expr, env = result.expr, result.env
                continue
            return result
        if isinstance(proc, Primitive):
            return call_primitive(proc, args)
        raise SchemeError(f"not a procedure: {proc!r}")


def call_primitive(proc: Primitive, args: list[Any]) -> Any:
    """Call a Python-implemented procedure, translating Python errors to Scheme ones."""
    try:
        return proc.fn(*args)
    except SchemeError:
        raise
    except TypeError as exc:
        raise SchemeError(f"{proc.name}: {_type_error_message(exc)}") from None
    except (ZeroDivisionError, ValueError, OverflowError, AttributeError, IndexError) as exc:
        raise SchemeError(f"{proc.name}: {exc}") from None


def _type_error_message(exc: TypeError) -> str:
    text = str(exc)
    if "positional argument" in text:
        return "wrong number of arguments"
    return "wrong type of argument"


def apply_procedure(proc: Any, args: list[Any]) -> Any:
    """Call a Scheme procedure from Python (used by map, apply, sort, ...)."""
    if isinstance(proc, Primitive):
        return call_primitive(proc, args)
    if isinstance(proc, Lambda):
        result = _body_tail(proc.body, bind_arguments(proc, args))
        return evaluate(result.expr, result.env) if isinstance(result, TailCall) else result
    raise SchemeError(f"not a procedure: {proc!r}")


_gensym_counter = itertools.count(1)


def gensym() -> Symbol:
    return Symbol(f"__g{next(_gensym_counter)}")
