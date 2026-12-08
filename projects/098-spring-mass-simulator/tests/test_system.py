import math

import pytest

from springsim.system import Particle, Spring, World
from springsim.vec import Vec2, ZERO


def two_masses(stretch=0.5, k=10.0):
    w = World(gravity=ZERO)
    a = w.add_particle(Vec2(0, 0))
    b = w.add_particle(Vec2(1 + stretch, 0))
    w.connect(a, b, stiffness=k, rest_length=1.0)
    return w


def test_hookes_law_and_third_law():
    w = two_masses(stretch=0.5, k=10.0)
    f = w.forces(w.positions(), w.velocities())
    # stretched spring pulls the masses together with |F| = k * stretch = 5 N
    assert f[0] == Vec2(5.0, 0.0)
    assert f[1] == Vec2(-5.0, 0.0)


def test_spring_at_rest_exerts_no_force():
    w = two_masses(stretch=0.0)
    assert w.forces(w.positions(), w.velocities()) == [ZERO, ZERO]


def test_damping_opposes_relative_motion_only():
    w = two_masses(stretch=0.0)
    w.springs[0].damping = 2.0
    # separating along the spring -> damping pulls them back together
    f = w.forces(w.positions(), [Vec2(-1, 0), Vec2(1, 0)])
    assert f[0].x > 0 and f[1].x < 0
    # moving together rigidly -> no damping force
    f = w.forces(w.positions(), [Vec2(0, 3), Vec2(0, 3)])
    assert f == [ZERO, ZERO]


def test_gravity_drag_and_pinned():
    w = World(gravity=Vec2(0, -10), drag=0.5)
    w.add_particle(Vec2(0, 0), mass=2.0, vel=Vec2(2, 0))
    w.add_particle(Vec2(1, 0), pinned=True)
    a = w.accelerations(w.positions(), w.velocities())
    assert a[0] == Vec2(-0.5, -10.0)  # (m g - b v) / m
    assert a[1] == ZERO


def test_default_rest_length_is_current_distance():
    w = World()
    w.add_particle(Vec2(0, 0))
    w.add_particle(Vec2(3, 4))
    assert w.connect(0, 1, 1.0).rest_length == 5.0


def test_energy():
    w = two_masses(stretch=0.5, k=10.0)
    w.particles[0].vel = Vec2(2, 0)
    assert w.kinetic_energy() == pytest.approx(2.0)
    assert w.potential_energy() == pytest.approx(0.5 * 10 * 0.25)
    g = World(gravity=Vec2(0, -9.81))
    g.add_particle(Vec2(0, 2), mass=3)
    assert g.potential_energy() == pytest.approx(3 * 9.81 * 2)


def test_floor_bounce():
    w = World(floor=0.0, restitution=0.5)
    w.add_particle(Vec2(0, -0.1), vel=Vec2(1, -4))
    w.apply_constraints()
    p = w.particles[0]
    assert p.pos.y == 0.0
    assert p.vel.y == pytest.approx(2.0)


def test_nearest_particle_and_com():
    w = World()
    w.add_particle(Vec2(0, 0), mass=1)
    w.add_particle(Vec2(4, 0), mass=3)
    assert w.nearest_particle(Vec2(3, 1)) == 1
    assert w.nearest_particle(Vec2(10, 10), max_dist=1) is None
    assert w.center_of_mass() == Vec2(3, 0)


def test_validation():
    with pytest.raises(ValueError):
        Particle(ZERO, mass=0)
    with pytest.raises(ValueError):
        Spring(0, 0, 1, 1)
    with pytest.raises(ValueError):
        Spring(0, 1, -1, 1)
    w = World()
    w.add_particle(ZERO)
    with pytest.raises(IndexError):
        w.connect(0, 5, 1.0)
