"""Interactive Tkinter front end.

Controls
--------
mouse drag   grab and throw the nearest particle
1-5          switch scene
i            cycle integrator (euler → semi-implicit → verlet → rk4)
space        pause / resume
s            single step while paused
g            toggle gravity
r            reset the current scene
+ / -        more / fewer substeps per frame
q / Esc      quit

The physics runs at a fixed time step, decoupled from rendering: each frame
we advance ``FRAME_DT`` seconds of simulated time in ``substeps`` steps.
"""

from __future__ import annotations

from . import scenes
from .integrators import INTEGRATORS, step
from .vec import Vec2, ZERO

WIDTH, HEIGHT = 800, 640
SCALE = 80.0  # pixels per metre
FRAME_MS = 16
FRAME_DT = FRAME_MS / 1000.0


def to_screen(p: Vec2) -> tuple[float, float]:
    """World metres (y up) → canvas pixels (y down)."""
    return p.x * SCALE, HEIGHT - p.y * SCALE


def to_world(x: float, y: float) -> Vec2:
    return Vec2(x / SCALE, (HEIGHT - y) / SCALE)


def strain_colour(strain: float) -> str:
    """Blue when compressed, grey at rest, red when stretched."""
    t = max(-1.0, min(1.0, strain * 4))
    if t >= 0:
        r, g, b = 120 + int(135 * t), int(120 * (1 - t)), int(120 * (1 - t))
    else:
        t = -t
        r, g, b = int(120 * (1 - t)), int(120 * (1 - t)), 120 + int(135 * t)
    return f"#{r:02x}{g:02x}{b:02x}"


class App:
    def __init__(self, scene: str = "cloth", method: str = "verlet", substeps: int = 8):
        import tkinter as tk  # imported lazily so the core works without Tk

        self.tk = tk
        self.root = tk.Tk()
        self.root.title("Spring-Mass Simulator")
        self.canvas = tk.Canvas(self.root, width=WIDTH, height=HEIGHT, bg="#111418",
                                highlightthickness=0)
        self.canvas.pack()
        self.scene_names = list(scenes.SCENES)
        self.scene = scene
        self.method = method
        self.substeps = substeps
        self.paused = False
        self.dragging: int | None = None
        self.mouse = ZERO
        self.prev_mouse = ZERO
        self.reset()

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.root.bind("<Key>", self.on_key)

    # ---- simulation ------------------------------------------------------
    def reset(self) -> None:
        self.world = scenes.make(self.scene)
        self.gravity = self.world.gravity
        self.e0 = self.world.total_energy()

    def advance(self) -> None:
        h = FRAME_DT / self.substeps
        for _ in range(self.substeps):
            if self.dragging is not None:
                # The grabbed particle follows the mouse and inherits its velocity.
                p = self.world.particles[self.dragging]
                p.pos = self.mouse
                p.vel = (self.mouse - self.prev_mouse) / FRAME_DT
            step(self.world, h, self.method)
        self.prev_mouse = self.mouse

    # ---- rendering -------------------------------------------------------
    def draw(self) -> None:
        c = self.canvas
        c.delete("all")
        w = self.world
        if w.floor is not None:
            _, fy = to_screen(Vec2(0, w.floor))
            c.create_rectangle(0, fy, WIDTH, HEIGHT, fill="#2a2f36", outline="")
        for s in w.springs:
            pa, pb = w.particles[s.a].pos, w.particles[s.b].pos
            strain = ((pa - pb).length() - s.rest_length) / max(s.rest_length, 1e-9)
            c.create_line(*to_screen(pa), *to_screen(pb), fill=strain_colour(strain), width=2)
        for i, p in enumerate(w.particles):
            x, y = to_screen(p.pos)
            r = 3 + 4 * min(p.mass, 1.0) ** 0.5
            colour = "#f5c542" if p.pinned else ("#5ad1ff" if i == self.dragging else "#e8e8e8")
            c.create_oval(x - r, y - r, x + r, y + r, fill=colour, outline="")
        energy = w.total_energy()
        hud = (f"scene: {self.scene} [1-5]   integrator: {self.method} [i]   "
               f"substeps: {self.substeps} [+/-]   t = {w.time:6.2f} s\n"
               f"energy: {energy:9.2f} J  (start {self.e0:9.2f} J)   "
               f"{'PAUSED [space]' if self.paused else ''}")
        c.create_text(10, 10, anchor="nw", text=hud, fill="#c0c6cf", font=("TkFixedFont", 11))

    def tick(self) -> None:
        if not self.paused:
            self.advance()
        self.draw()
        self.root.after(FRAME_MS, self.tick)

    # ---- input -----------------------------------------------------------
    def on_press(self, event) -> None:
        self.mouse = self.prev_mouse = to_world(event.x, event.y)
        idx = self.world.nearest_particle(self.mouse, max_dist=0.5)
        if idx is not None and not self.world.particles[idx].pinned:
            self.dragging = idx

    def on_drag(self, event) -> None:
        self.mouse = to_world(event.x, event.y)

    def on_release(self, _event) -> None:
        self.dragging = None

    def on_key(self, event) -> None:
        key = event.keysym
        if key in ("q", "Escape"):
            self.root.destroy()
        elif key == "space":
            self.paused = not self.paused
        elif key == "s" and self.paused:
            self.advance()
        elif key == "r":
            self.reset()
        elif key == "i":
            names = list(INTEGRATORS)
            self.method = names[(names.index(self.method) + 1) % len(names)]
        elif key == "g":
            self.world.gravity = ZERO if self.world.gravity != ZERO else (self.gravity or Vec2(0, -9.81))
        elif key in ("plus", "equal", "KP_Add"):
            self.substeps = min(64, self.substeps * 2)
        elif key in ("minus", "KP_Subtract"):
            self.substeps = max(1, self.substeps // 2)
        elif key.isdigit() and 1 <= int(key) <= len(self.scene_names):
            self.scene = self.scene_names[int(key) - 1]
            self.reset()

    def run(self) -> None:
        self.tick()
        self.root.mainloop()


def main(scene: str = "cloth", method: str = "verlet", substeps: int = 8) -> None:
    App(scene, method, substeps).run()
