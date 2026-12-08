"""The physical model: point masses connected by damped springs.

Forces modelled
---------------
* **Hooke's law** spring force  F = -k (|d| - L0) d̂   along each spring
* **Spring damping** (dashpot)  F = -c ((v_a - v_b) · d̂) d̂
  which only resists stretching/compressing, not rigid rotation
* **Gravity**                   F = m g
* **Air drag** (linear)         F = -b v

The state of the system is the pair of lists ``(positions, velocities)``.
Integrators (see ``integrators.py``) only need ``accelerations(pos, vel)``,
so they are completely independent of what the forces are.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .vec import Vec2, ZERO


@dataclass
class Particle:
    pos: Vec2
    vel: Vec2 = ZERO
    mass: float = 1.0
    pinned: bool = False  # pinned particles never move (anchors)

    def __post_init__(self) -> None:
        if self.mass <= 0:
            raise ValueError("particle mass must be positive")


@dataclass
class Spring:
    a: int  # index of first particle
    b: int  # index of second particle
    stiffness: float  # k, in N/m
    rest_length: float  # L0, in m
    damping: float = 0.0  # c, in N·s/m

    def __post_init__(self) -> None:
        if self.a == self.b:
            raise ValueError("a spring must join two different particles")
        if self.stiffness < 0 or self.rest_length < 0 or self.damping < 0:
            raise ValueError("stiffness, rest length and damping must be >= 0")


@dataclass
class World:
    particles: list[Particle] = field(default_factory=list)
    springs: list[Spring] = field(default_factory=list)
    gravity: Vec2 = Vec2(0.0, -9.81)
    drag: float = 0.0  # linear air drag coefficient b
    floor: float | None = None  # optional y-coordinate of a bouncy floor
    restitution: float = 0.5  # fraction of normal speed kept on a bounce
    time: float = 0.0

    # ---- building -------------------------------------------------------
    def add_particle(self, pos: Vec2, mass: float = 1.0, pinned: bool = False,
                     vel: Vec2 = ZERO) -> int:
        """Add a particle and return its index."""
        self.particles.append(Particle(pos, vel, mass, pinned))
        return len(self.particles) - 1

    def connect(self, a: int, b: int, stiffness: float, damping: float = 0.0,
                rest_length: float | None = None) -> Spring:
        """Join two particles; by default the current distance is the rest length."""
        for i in (a, b):
            if not 0 <= i < len(self.particles):
                raise IndexError(f"no particle with index {i}")
        if rest_length is None:
            rest_length = (self.particles[a].pos - self.particles[b].pos).length()
        spring = Spring(a, b, stiffness, rest_length, damping)
        self.springs.append(spring)
        return spring

    # ---- state access ---------------------------------------------------
    def positions(self) -> list[Vec2]:
        return [p.pos for p in self.particles]

    def velocities(self) -> list[Vec2]:
        return [p.vel for p in self.particles]

    def set_state(self, pos: list[Vec2], vel: list[Vec2]) -> None:
        for p, x, v in zip(self.particles, pos, vel):
            if p.pinned:
                continue  # integrators may drift pinned values; ignore them
            p.pos, p.vel = x, v

    # ---- dynamics -------------------------------------------------------
    def forces(self, pos: list[Vec2], vel: list[Vec2]) -> list[Vec2]:
        """Net force on every particle for an arbitrary (pos, vel) state."""
        f = [self.gravity * p.mass - vel[i] * self.drag
             for i, p in enumerate(self.particles)]
        for s in self.springs:
            d = pos[s.a] - pos[s.b]
            length = d.length()
            if length == 0.0:
                continue  # direction undefined; skip rather than divide by 0
            n = d / length
            stretch = length - s.rest_length
            rel_speed = (vel[s.a] - vel[s.b]).dot(n)
            force = n * (-s.stiffness * stretch - s.damping * rel_speed)
            f[s.a] = f[s.a] + force
            f[s.b] = f[s.b] - force  # Newton's third law
        return f

    def accelerations(self, pos: list[Vec2], vel: list[Vec2]) -> list[Vec2]:
        """a = F / m, with pinned particles held at zero acceleration."""
        f = self.forces(pos, vel)
        return [ZERO if p.pinned else f[i] / p.mass
                for i, p in enumerate(self.particles)]

    def apply_constraints(self) -> None:
        """Resolve collisions with the floor after an integration step."""
        if self.floor is None:
            return
        for p in self.particles:
            if not p.pinned and p.pos.y < self.floor:
                p.pos = Vec2(p.pos.x, self.floor)
                if p.vel.y < 0:
                    # Bounce, and add a little friction along the floor.
                    p.vel = Vec2(p.vel.x * 0.9, -p.vel.y * self.restitution)

    # ---- energy -----------------------------------------------------------
    def kinetic_energy(self) -> float:
        return sum(0.5 * p.mass * p.vel.dot(p.vel) for p in self.particles)

    def potential_energy(self) -> float:
        """Spring (elastic) plus gravitational potential energy."""
        elastic = 0.0
        for s in self.springs:
            stretch = (self.particles[s.a].pos - self.particles[s.b].pos).length() - s.rest_length
            elastic += 0.5 * s.stiffness * stretch * stretch
        grav = sum(-p.mass * self.gravity.dot(p.pos) for p in self.particles)
        return elastic + grav

    def total_energy(self) -> float:
        return self.kinetic_energy() + self.potential_energy()

    def center_of_mass(self) -> Vec2:
        m = sum(p.mass for p in self.particles)
        acc = ZERO
        for p in self.particles:
            acc = acc + p.pos * p.mass
        return acc / m

    def nearest_particle(self, point: Vec2, max_dist: float = float("inf")) -> int | None:
        """Index of the particle closest to ``point`` (used for mouse picking)."""
        best, best_d = None, max_dist
        for i, p in enumerate(self.particles):
            d = (p.pos - point).length()
            if d <= best_d:
                best, best_d = i, d
        return best
