import math

import pytest

from symdiff import evaluate


def numeric_derivative(f, env, var, h=1e-5):
    """Central finite difference, used as an independent oracle."""
    lo, hi = dict(env), dict(env)
    lo[var] -= h
    hi[var] += h
    return (evaluate(f, hi) - evaluate(f, lo)) / (2 * h)


def assert_close(a, b, rel=1e-5, abs_=1e-6):
    assert math.isclose(a, b, rel_tol=rel, abs_tol=abs_), f"{a} != {b}"


@pytest.fixture
def close():
    return assert_close
