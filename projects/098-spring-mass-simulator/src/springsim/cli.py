"""Command-line entry point.

    springsim gui     [--scene cloth] [--integrator verlet] [--substeps 8]
    springsim compare [--scene oscillator] [--duration 20] [--dt 0.02]
    springsim trace   [--scene pendulum] [--particle 1] [--duration 5] [--dt 0.01]
"""

from __future__ import annotations

import argparse
import sys

from . import scenes
from .integrators import INTEGRATORS, step

SPARK = "▁▂▃▄▅▆▇█"


def sparkline(values: list[float]) -> str:
    lo, hi = min(values), max(values)
    if hi - lo < 1e-12:
        return SPARK[0] * len(values)
    return "".join(SPARK[int((v - lo) / (hi - lo) * (len(SPARK) - 1))] for v in values)


def energy_series(scene: str, method: str, duration: float, dt: float,
                  samples: int = 40) -> list[float]:
    """Total energy sampled evenly over the run (first value = start)."""
    world = scenes.make(scene)
    n = max(1, round(duration / dt))
    every = max(1, n // samples)
    series = [world.total_energy()]
    for i in range(1, n + 1):
        step(world, dt, method)
        if i % every == 0:
            series.append(world.total_energy())
    return series


def cmd_compare(args: argparse.Namespace) -> int:
    print(f"scene={args.scene}  duration={args.duration}s  dt={args.dt}s\n")
    print(f"{'integrator':<14}{'E start':>11}{'E end':>14}{'drift':>11}   energy over time")
    for name in INTEGRATORS:
        series = energy_series(args.scene, name, args.duration, args.dt)
        e0, e1 = series[0], series[-1]
        drift = (e1 - e0) / abs(e0) * 100 if e0 else float("nan")
        drift_s = f"{drift:.2f}" if abs(drift) < 1e4 else f"{drift:.1e}"
        print(f"{name:<14}{e0:>11.3f}{e1:>14.6g}{drift_s:>10}%   {sparkline(series)}")
    return 0


def cmd_trace(args: argparse.Namespace) -> int:
    world = scenes.make(args.scene)
    if not 0 <= args.particle < len(world.particles):
        print(f"error: scene has particles 0..{len(world.particles) - 1}", file=sys.stderr)
        return 2
    print("t,x,y,vx,vy,energy")
    n = round(args.duration / args.dt)
    for i in range(n + 1):
        if i:
            step(world, args.dt, args.integrator)
        p = world.particles[args.particle]
        print(f"{world.time:.4f},{p.pos.x:.5f},{p.pos.y:.5f},{p.vel.x:.5f},{p.vel.y:.5f},"
              f"{world.total_energy():.5f}")
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    try:
        from .app import main as gui_main
        gui_main(args.scene, args.integrator, args.substeps)
    except ImportError:
        print("error: Tkinter is not available. Install it (e.g. `apt install python3-tk`)",
              file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="springsim", description="Spring-mass physics simulator")
    sub = parser.add_subparsers(dest="command", required=True)
    scene_choices = list(scenes.SCENES)
    methods = list(INTEGRATORS)

    g = sub.add_parser("gui", help="open the interactive window")
    g.add_argument("--scene", choices=scene_choices, default="cloth")
    g.add_argument("--integrator", choices=methods, default="verlet")
    g.add_argument("--substeps", type=int, default=8)
    g.set_defaults(func=cmd_gui)

    c = sub.add_parser("compare", help="compare energy drift of every integrator")
    c.add_argument("--scene", choices=scene_choices, default="oscillator")
    c.add_argument("--duration", type=float, default=20.0)
    c.add_argument("--dt", type=float, default=0.02)
    c.set_defaults(func=cmd_compare)

    t = sub.add_parser("trace", help="print one particle's trajectory as CSV")
    t.add_argument("--scene", choices=scene_choices, default="pendulum")
    t.add_argument("--particle", type=int, default=1)
    t.add_argument("--integrator", choices=methods, default="verlet")
    t.add_argument("--duration", type=float, default=5.0)
    t.add_argument("--dt", type=float, default=0.01)
    t.set_defaults(func=cmd_trace)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "dt", 1) <= 0 or getattr(args, "duration", 1) <= 0:
        print("error: --dt and --duration must be positive", file=sys.stderr)
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
