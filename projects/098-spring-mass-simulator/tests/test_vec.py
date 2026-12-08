import math

from springsim.vec import Vec2, ZERO


def test_arithmetic():
    a, b = Vec2(1, 2), Vec2(3, -4)
    assert a + b == Vec2(4, -2)
    assert a - b == Vec2(-2, 6)
    assert a * 2 == 2 * a == Vec2(2, 4)
    assert b / 2 == Vec2(1.5, -2)
    assert -a == Vec2(-1, -2)


def test_dot_length_normalize():
    v = Vec2(3, 4)
    assert v.dot(Vec2(1, 0)) == 3
    assert v.length() == 5
    n = v.normalized()
    assert math.isclose(n.length(), 1.0)
    assert ZERO.normalized() == ZERO
