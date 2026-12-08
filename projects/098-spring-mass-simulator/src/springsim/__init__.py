"""springsim: a small spring-mass physics simulator."""

from .integrators import INTEGRATORS, simulate, step
from .system import Particle, Spring, World
from .vec import Vec2

__all__ = ["INTEGRATORS", "Particle", "Spring", "Vec2", "World", "simulate", "step"]
__version__ = "1.0.0"
