import math

import pytest

from springsim import cli, scenes
from springsim.integrators import simulate


@pytest.mark.parametrize("name", list(scenes.SCENES))
def test_every_scene_is_stable(name):
    w = scenes.make(name)
    assert w.particles and w.springs
    simulate(w, 2.0, 1 / 60, "verlet", substeps=8)
    for p in w.particles:
        assert math.isfinite(p.pos.x) and math.isfinite(p.pos.y)
        assert -50 < p.pos.y < 50


def test_jelly_lands_on_floor():
    w = scenes.make("jelly")
    simulate(w, 4.0, 1 / 60, "verlet", substeps=8)
    assert min(p.pos.y for p in w.particles) >= w.floor
    assert w.center_of_mass().y < 3.0  # it fell from y≈6


def test_unknown_scene():
    with pytest.raises(ValueError):
        scenes.make("nope")


def test_sparkline():
    assert cli.sparkline([0, 1]) == "▁█"
    assert cli.sparkline([5, 5, 5]) == "▁▁▁"


def test_compare_output(capsys):
    assert cli.main(["compare", "--duration", "2", "--dt", "0.02"]) == 0
    out = capsys.readouterr().out
    for name in ("euler", "semi-implicit", "verlet", "rk4"):
        assert name in out


def test_trace_csv(capsys):
    assert cli.main(["trace", "--duration", "0.1", "--dt", "0.01"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0] == "t,x,y,vx,vy,energy"
    assert len(lines) == 12
    assert len(lines[-1].split(",")) == 6


def test_trace_bad_particle(capsys):
    assert cli.main(["trace", "--particle", "99"]) == 2


def test_rejects_non_positive_dt(capsys):
    assert cli.main(["compare", "--dt", "0"]) == 2


def test_app_helpers_without_tk():
    # The app module imports Tk lazily, so its pure helpers are testable anywhere.
    from springsim import app
    from springsim.vec import Vec2

    p = Vec2(2.5, 1.0)
    assert app.to_world(*app.to_screen(p)) == p
    assert app.strain_colour(0) == "#787878"
    assert app.strain_colour(1).startswith("#ff")
    assert app.strain_colour(-1).endswith("ff")
