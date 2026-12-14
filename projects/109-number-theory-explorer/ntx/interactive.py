"""A thin wrapper around ipywidgets.interact that degrades gracefully.

In JupyterLab with ipywidgets installed, ``explore(f, n=(2, 500))`` shows a
slider and re-runs ``f`` whenever it moves. Anywhere else (plain ``python``,
nbclient in CI, a static GitHub render) it simply calls ``f`` once with the
default values, so every notebook still runs top-to-bottom headlessly.
"""

from __future__ import annotations

import os
from typing import Any, Callable

__all__ = ["explore", "widgets_available"]


def widgets_available() -> bool:
    """True when ipywidgets is importable and NTX_NO_WIDGETS is not set."""
    if os.environ.get("NTX_NO_WIDGETS"):
        return False
    try:
        import ipywidgets  # noqa: F401
    except ImportError:
        return False
    return True


def _default(spec: Any) -> Any:
    """Pick the value a widget spec would start at.

    (lo, hi) or (lo, hi, step) -> lo, a list -> its first item, a scalar -> itself.
    Pass ``default=`` via a dict spec ``{"range": (lo, hi), "value": v}`` to override.
    """
    if isinstance(spec, dict):
        return spec["value"]
    if isinstance(spec, tuple):
        return spec[0]
    if isinstance(spec, list):
        return spec[0]
    return spec


def explore(func: Callable[..., Any], **controls: Any) -> Any:
    """Make ``func`` interactive when possible; otherwise call it with defaults."""
    if widgets_available():
        from ipywidgets import IntSlider, interact

        kwargs = {}
        for name, spec in controls.items():
            if isinstance(spec, dict):
                lo, hi, *step = spec["range"]
                kwargs[name] = IntSlider(value=spec["value"], min=lo, max=hi, step=(step or [1])[0],
                                         continuous_update=False)
            else:
                kwargs[name] = spec
        return interact(func, **kwargs)
    return func(**{name: _default(spec) for name, spec in controls.items()})
