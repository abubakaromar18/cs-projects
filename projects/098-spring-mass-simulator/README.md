# 098 · Spring-Mass Simulator

An interactive 2-D physics toy built from point masses and damped springs.
Grab and fling a piece of cloth, a rope, a bouncing jelly cube or an elastic
pendulum with the mouse, and switch between four numerical integrators while
it runs to see (and measure) why game and physics engines pick the ones they do.

The physics core is plain Python with **no dependencies**; the window uses
Tkinter from the standard library.

## Features

- Five scenes: `oscillator`, `pendulum` (elastic pendulum), `chain` (rope),
  `cloth` (structural + shear + bend springs), `jelly` (soft body on a bouncy floor)
- Four swappable integrators: explicit Euler, semi-implicit (symplectic) Euler,
  velocity Verlet and RK4
- Hooke springs with dashpot damping, gravity, linear air drag, floor collisions
  with restitution and friction, pinned anchor particles
- Mouse picking and dragging (the particle inherits your throw velocity)
- Springs are coloured by strain: blue = compressed, red = stretched
- Live energy readout, fixed time step with adjustable substeps
- Headless CLI: compare integrators' energy drift, or export a trajectory as CSV

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Modelling a physical system as an ODE, state = (positions, velocities) | `system.py` |
| Numerical integration and order of accuracy (1st, 2nd, 4th order) | `integrators.py`, `test_error_order` |
| Stability and energy behaviour: explicit Euler blows up, symplectic methods stay bounded | `integrators.py`, `springsim compare` |
| Validating a simulation against an analytic solution x(t) = A cos(√(k/m) t) | `test_integrators.py` |
| Conservation laws as tests (energy, momentum, Newton's third law) | `tests/` |
| Fixed-timestep game loop with substeps, decoupled from rendering | `app.py` |
| Separation of concerns: integrators only call `accelerations(x, v)` | `integrators.py` |
| Coordinate transforms (world metres, y-up ↔ screen pixels, y-down), picking | `app.py` |

## The physics in one screen

For a spring between particles *a* and *b* with direction n̂ = (x_a − x_b)/|x_a − x_b|:

```
F_a = −[ k (|x_a − x_b| − L0) + c ((v_a − v_b) · n̂) ] n̂        F_b = −F_a
```

plus gravity `m g` and drag `−b v` on each particle. Then `a = F / m`, and an
integrator turns accelerations into the next state:

| integrator | update | order | energy over long runs |
|---|---|---|---|
| `euler` | x += v·dt, v += a·dt (old values) | 1 | grows: the system explodes |
| `semi-implicit` | v += a·dt, then x += v_new·dt | 1 | bounded oscillation |
| `verlet` | half kick, drift, half kick | 2 | bounded, smaller error |
| `rk4` | four slope samples, weighted average | 4 | tiny error, slow drift |

Semi-implicit Euler costs the same as explicit Euler (one force evaluation)
but is *symplectic*, which is why it and Verlet are the standard choices for
games and molecular dynamics. RK4 is the most accurate per step but needs four
force evaluations.

## Build, run, test

Requires Python 3.10+. Tkinter is only needed for the window
(`sudo apt install python3-tk` on Debian/Ubuntu; it ships with the python.org
installers on macOS and Windows).

```bash
# run without installing
PYTHONPATH=src python3 -m springsim gui --scene cloth
make run          # same thing

# or install the `springsim` command
pip install -e '.[test]'
springsim gui --scene jelly --integrator semi-implicit --substeps 16

# tests (41 of them; they don't need Tkinter)
make test         # or: python3 -m pytest -q
```

### Window controls

| key | action |
|---|---|
| mouse drag | grab and throw the nearest particle |
| `1`–`5` | oscillator, pendulum, chain, cloth, jelly |
| `i` | cycle integrator |
| `space` / `s` | pause / single step while paused |
| `g` | toggle gravity |
| `+` / `-` | double / halve substeps per frame |
| `r` | reset scene |
| `q`, `Esc` | quit |

Try this: open the `chain` scene, press `-` until substeps is 1, then press `i`
to switch to `euler`. The rope will tear itself apart within seconds. Switch to
`verlet` and press `r`: it hangs calmly.

## Example output

```
$ springsim compare
scene=oscillator  duration=20.0s  dt=0.02s

integrator        E start         E end      drift   energy over time
euler             138.195   8.43646e+07   6.1e+07%   ▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▂▃▄▅█
semi-implicit     138.195       136.421     -1.28%   █▇▇▆▆▆▆▅▅▅▄▄▄▃▃▃▃▂▂▂▂▂▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁
verlet            138.195       138.116     -0.06%   █▇▇▇▇▇▇▇▇▇▇▇▇▇▆▆▆▆▆▆▅▅▅▅▄▄▄▄▄▃▃▃▃▂▂▂▂▁▁▁▁
rk4               138.195       138.193     -0.00%   █▇▇▇▇▇▆▆▆▆▆▆▅▅▅▅▅▅▄▄▄▄▄▃▃▃▃▃▃▂▂▂▂▂▂▁▁▁▁▁▁
```

Each sparkline is scaled to its own row, so look at the `drift` column for
size. The symplectic methods' energy oscillates around the true value at the
motion's frequency; sampling every 0.5 s makes that look like a slow trend here,
but the tests check it stays bounded over 60 s.

```
$ springsim trace --scene pendulum --duration 0.03
t,x,y,vx,vy,energy
0.0000,7.50000,5.00000,0.00000,0.00000,154.79491
0.0100,7.49780,5.00171,-0.43873,0.34068,154.79468
0.0200,7.49123,5.00681,-0.87504,0.67910,154.79400
0.0300,7.48030,5.01529,-1.30652,1.01303,154.79288
```

Pipe `trace` into a CSV and plot `x` against `y` to see the elastic pendulum's
looping path.

## Project layout

```
src/springsim/
  vec.py          immutable 2-D vector
  system.py       Particle, Spring, World: forces, energy, constraints
  integrators.py  euler, semi-implicit, verlet, rk4, step(), simulate()
  scenes.py       the five demo scenes
  app.py          Tkinter window: game loop, drawing, mouse and keys
  cli.py          `springsim gui | compare | trace`
tests/            pytest suite: analytic solution, error order, conservation laws
```

## Possible extensions

- Implicit (backward) Euler with a linear solve, to handle very stiff springs at large steps
- Position-based dynamics (Jakobsen-style constraint relaxation) as a comparison
- Self-collision between particles using a uniform grid for broad-phase lookups
- Tearing: remove springs whose strain passes a threshold
- Port the inner loop to NumPy arrays and measure the speed-up
- Pressure-based soft bodies (a closed ring of springs with internal gas pressure)
