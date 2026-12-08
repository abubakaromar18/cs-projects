"""Numerical integrators for x'' = a(x, v).

Each integrator advances the world by one time step ``dt``. They differ in
accuracy (local error order) and, more importantly for physics, in how they
treat energy over long runs:

=================  =====  ==========================================
name               order  long-run energy behaviour
=================  =====  ==========================================
``euler``          1      grows without bound (explodes)
``semi-implicit``  1      bounded oscillation (symplectic)
``verlet``         2      bounded, smaller error (symplectic)
``rk4``            4      very accurate, but slowly drifts down
=================  =====  ==========================================
"""

from __future__ import annotations

from typing import Callable

from .system import World
from .vec import Vec2

Integrator = Callable[[World, float], None]


def _axpy(xs: list[Vec2], ys: list[Vec2], k: float) -> list[Vec2]:
    """Element-wise xs + k * ys."""
    return [x + y * k for x, y in zip(xs, ys)]


def explicit_euler(world: World, dt: float) -> None:
    """x += v dt; v += a dt — both using the *old* state."""
    x, v = world.positions(), world.velocities()
    a = world.accelerations(x, v)
    world.set_state(_axpy(x, v, dt), _axpy(v, a, dt))


def semi_implicit_euler(world: World, dt: float) -> None:
    """Symplectic Euler: update v first, then move x with the *new* v."""
    x, v = world.positions(), world.velocities()
    a = world.accelerations(x, v)
    v_new = _axpy(v, a, dt)
    world.set_state(_axpy(x, v_new, dt), v_new)


def velocity_verlet(world: World, dt: float) -> None:
    """Velocity Verlet (a.k.a. leapfrog in kick-drift-kick form).

    With velocity-dependent forces (damping) the second acceleration uses the
    half-step velocity as an estimate, which keeps the method explicit.
    """
    x, v = world.positions(), world.velocities()
    a0 = world.accelerations(x, v)
    v_half = _axpy(v, a0, dt / 2)
    x_new = _axpy(x, v_half, dt)
    a1 = world.accelerations(x_new, v_half)
    world.set_state(x_new, _axpy(v_half, a1, dt / 2))


def rk4(world: World, dt: float) -> None:
    """Classic fourth-order Runge-Kutta on the first-order system (x, v)."""
    x, v = world.positions(), world.velocities()

    def deriv(xs: list[Vec2], vs: list[Vec2]) -> tuple[list[Vec2], list[Vec2]]:
        return vs, world.accelerations(xs, vs)

    k1x, k1v = deriv(x, v)
    k2x, k2v = deriv(_axpy(x, k1x, dt / 2), _axpy(v, k1v, dt / 2))
    k3x, k3v = deriv(_axpy(x, k2x, dt / 2), _axpy(v, k2v, dt / 2))
    k4x, k4v = deriv(_axpy(x, k3x, dt), _axpy(v, k3v, dt))

    def combine(y, k1, k2, k3, k4):
        return [yi + (a + b * 2 + c * 2 + d) * (dt / 6)
                for yi, a, b, c, d in zip(y, k1, k2, k3, k4)]

    world.set_state(combine(x, k1x, k2x, k3x, k4x), combine(v, k1v, k2v, k3v, k4v))


INTEGRATORS: dict[str, Integrator] = {
    "euler": explicit_euler,
    "semi-implicit": semi_implicit_euler,
    "verlet": velocity_verlet,
    "rk4": rk4,
}


def step(world: World, dt: float, method: str = "verlet") -> None:
    """Advance ``world`` by ``dt`` seconds with the named integrator."""
    if dt <= 0:
        raise ValueError("dt must be positive")
    try:
        integrate = INTEGRATORS[method]
    except KeyError:
        raise ValueError(f"unknown integrator {method!r}; choose from {sorted(INTEGRATORS)}") from None
    integrate(world, dt)
    world.apply_constraints()
    world.time += dt


def simulate(world: World, duration: float, dt: float, method: str = "verlet",
             substeps: int = 1) -> int:
    """Run for ``duration`` seconds; returns the number of steps taken.

    ``substeps`` splits each ``dt`` into smaller steps, the usual trick for
    keeping stiff springs stable without changing the display frame rate.
    """
    if substeps < 1:
        raise ValueError("substeps must be >= 1")
    n = round(duration / dt)
    h = dt / substeps
    for _ in range(n):
        for _ in range(substeps):
            step(world, h, method)
    return n * substeps
