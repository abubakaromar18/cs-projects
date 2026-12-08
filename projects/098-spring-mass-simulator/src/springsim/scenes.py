"""Ready-made demo scenes. Units are SI; y points up; the origin is the
bottom-left of a roughly 10 m x 8 m viewing area."""

from __future__ import annotations

import math
from typing import Callable

from .system import World
from .vec import Vec2


def oscillator(k: float = 40.0, mass: float = 1.0, amplitude: float = 1.5,
               gravity: bool = False) -> World:
    """One mass on one spring hanging from an anchor: the textbook case.

    Without gravity the motion is x(t) = A cos(ωt) with ω = sqrt(k/m), which
    the tests use to check the integrators against the exact solution.
    """
    w = World(gravity=Vec2(0, -9.81) if gravity else Vec2(0, 0))
    anchor = w.add_particle(Vec2(5, 7), pinned=True)
    rest = 3.0
    bob = w.add_particle(Vec2(5, 7 - rest - amplitude), mass=mass)
    w.connect(anchor, bob, stiffness=k, rest_length=rest)
    return w


def elastic_pendulum() -> World:
    """A spring pendulum released off-axis: swinging and bouncing exchange
    energy, giving complicated (and for large amplitudes, chaotic) motion."""
    w = World()
    anchor = w.add_particle(Vec2(5, 7.5), pinned=True)
    bob = w.add_particle(Vec2(7.5, 5.0), mass=1.0)
    w.connect(anchor, bob, stiffness=60.0, rest_length=2.5)
    return w


def chain(links: int = 12, length: float = 6.0, k: float = 400.0) -> World:
    """A rope made of masses and springs, pinned at one end, starting horizontal."""
    w = World(drag=0.05)
    seg = length / links
    prev = w.add_particle(Vec2(2, 7), pinned=True)
    for i in range(1, links + 1):
        cur = w.add_particle(Vec2(2 + i * seg, 7), mass=0.2)
        w.connect(prev, cur, stiffness=k, damping=0.4)
        prev = cur
    return w


def cloth(cols: int = 12, rows: int = 9, spacing: float = 0.5, k: float = 300.0) -> World:
    """A grid with structural, shear and bend springs, pinned at two corners."""
    w = World(drag=0.1)
    left = 5 - (cols - 1) * spacing / 2
    top = 7.5
    idx = [[w.add_particle(Vec2(left + c * spacing, top - r * spacing), mass=0.05,
                           pinned=(r == 0 and c in (0, cols - 1)))
            for c in range(cols)] for r in range(rows)]
    for r in range(rows):
        for c in range(cols):
            # structural
            if c + 1 < cols:
                w.connect(idx[r][c], idx[r][c + 1], k, damping=0.05)
            if r + 1 < rows:
                w.connect(idx[r][c], idx[r + 1][c], k, damping=0.05)
            # shear (diagonals)
            if r + 1 < rows and c + 1 < cols:
                w.connect(idx[r][c], idx[r + 1][c + 1], k / 4, damping=0.02)
                w.connect(idx[r][c + 1], idx[r + 1][c], k / 4, damping=0.02)
            # bend (skip one) resists folding
            if c + 2 < cols:
                w.connect(idx[r][c], idx[r][c + 2], k / 10)
            if r + 2 < rows:
                w.connect(idx[r][c], idx[r + 2][c], k / 10)
    return w


def soft_body(n: int = 4, size: float = 2.0, k: float = 500.0) -> World:
    """A jelly cube dropped onto the floor (fully connected lattice)."""
    w = World(floor=0.5, restitution=0.3, drag=0.02)
    step = size / (n - 1)
    ids = [w.add_particle(Vec2(4 + c * step, 5 + r * step), mass=0.1,
                          vel=Vec2(1.5, 0))
           for r in range(n) for c in range(n)]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            d = (w.particles[ids[i]].pos - w.particles[ids[j]].pos).length()
            if d <= step * math.sqrt(2) + 1e-9:  # neighbours and diagonals
                w.connect(ids[i], ids[j], k, damping=1.0)
    return w


SCENES: dict[str, Callable[[], World]] = {
    "oscillator": lambda: oscillator(gravity=True),
    "pendulum": elastic_pendulum,
    "chain": chain,
    "cloth": cloth,
    "jelly": soft_body,
}


def make(name: str) -> World:
    try:
        return SCENES[name]()
    except KeyError:
        raise ValueError(f"unknown scene {name!r}; choose from {list(SCENES)}") from None
