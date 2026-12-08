import math

import pytest

from springsim import scenes
from springsim.integrators import INTEGRATORS, simulate, step
from springsim.system import World
from springsim.vec import Vec2


def displacement(world):
    """Signed stretch of the oscillator spring (anchor is particle 0)."""
    return (world.particles[0].pos - world.particles[1].pos).length() - world.springs[0].rest_length


@pytest.mark.parametrize("method,tol", [("semi-implicit", 0.05), ("verlet", 2e-3), ("rk4", 1e-5)])
def test_matches_analytic_harmonic_oscillator(method, tol):
    k, m, A = 40.0, 1.0, 1.5
    w = scenes.oscillator(k=k, mass=m, amplitude=A)
    omega = math.sqrt(k / m)
    dt = 0.001
    simulate(w, 2.0, dt, method)
    expected = A * math.cos(omega * w.time)
    assert displacement(w) == pytest.approx(expected, abs=tol * A * 10)


def test_error_order():
    """Halving dt should cut the error by ~2 (order 1), ~4 (order 2), ~16 (order 4)."""
    k, A = 40.0, 1.0
    omega = math.sqrt(k)

    def err(method, dt):
        # Worst error over a whole run is less noisy than the error at one instant.
        w = scenes.oscillator(k=k, amplitude=A)
        worst = 0.0
        for _ in range(round(2.0 / dt)):
            step(w, dt, method)
            worst = max(worst, abs(displacement(w) - A * math.cos(omega * w.time)))
        return worst

    # RK4 is so accurate that tiny steps hit floating-point noise; use bigger ones.
    for method, order, dt in [("euler", 1, 0.002), ("verlet", 2, 0.01), ("rk4", 4, 0.02)]:
        ratio = err(method, dt) / err(method, dt / 2)
        assert ratio == pytest.approx(2 ** order, rel=0.25), (method, ratio)


def energy_drift(method, duration=30.0, dt=0.02):
    w = scenes.oscillator(k=40.0, amplitude=1.0, gravity=True)
    e0 = w.total_energy()
    worst = 0.0
    n = round(duration / dt)
    for _ in range(n):
        step(w, dt, method)
        worst = max(worst, abs(w.total_energy() - e0) / e0)
    return worst


def test_explicit_euler_gains_energy():
    assert energy_drift("euler") > 1.0  # more than doubles


@pytest.mark.parametrize("method", ["semi-implicit", "verlet"])
def test_symplectic_methods_keep_energy_bounded(method):
    short = energy_drift(method, duration=10)
    long = energy_drift(method, duration=60)
    assert long < 0.05
    assert long < short * 1.5  # error does not keep growing


def test_rk4_is_most_accurate():
    assert energy_drift("rk4") < energy_drift("verlet") < energy_drift("semi-implicit")


def test_free_fall_exact_for_second_order_methods():
    for method in ("verlet", "rk4"):
        w = World(gravity=Vec2(0, -10))
        w.add_particle(Vec2(0, 100), vel=Vec2(3, 0))
        simulate(w, 2.0, 0.1, method)
        p = w.particles[0]
        assert p.pos.x == pytest.approx(6.0)
        assert p.pos.y == pytest.approx(100 - 0.5 * 10 * 4)
        assert p.vel.y == pytest.approx(-20.0)


@pytest.mark.parametrize("method", list(INTEGRATORS))
def test_pinned_particles_never_move(method):
    w = scenes.chain()
    anchor = w.particles[0].pos
    simulate(w, 0.5, 0.005, method)
    assert w.particles[0].pos == anchor


def test_momentum_conserved_without_external_forces():
    w = World(gravity=Vec2(0, 0))
    a = w.add_particle(Vec2(0, 0), mass=1, vel=Vec2(1, 2))
    b = w.add_particle(Vec2(1, 0), mass=2, vel=Vec2(-1, 0))
    w.connect(a, b, 50.0, damping=0.5, rest_length=0.7)

    def momentum():
        return sum((p.vel * p.mass for p in w.particles), Vec2())

    p0 = momentum()
    simulate(w, 3.0, 0.001, "rk4")
    p1 = momentum()
    assert p1.x == pytest.approx(p0.x, abs=1e-9)
    assert p1.y == pytest.approx(p0.y, abs=1e-9)


def test_damping_dissipates_energy():
    w = scenes.oscillator(gravity=False)
    w.springs[0].damping = 1.0
    e0 = w.total_energy()
    simulate(w, 10.0, 0.005, "verlet")
    assert w.total_energy() < 0.01 * e0


def test_step_validation():
    w = scenes.oscillator()
    with pytest.raises(ValueError):
        step(w, 0.0)
    with pytest.raises(ValueError):
        step(w, 0.01, "leapfrog-ish")
    with pytest.raises(ValueError):
        simulate(w, 1.0, 0.01, substeps=0)


def test_substeps_count_and_time():
    w = scenes.oscillator()
    assert simulate(w, 1.0, 0.1, substeps=4) == 40
    assert w.time == pytest.approx(1.0)
