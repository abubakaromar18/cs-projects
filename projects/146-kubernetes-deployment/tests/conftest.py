"""Test harness: render the chart with given values and parse the output.

Two rendering back ends give the same results, so one test suite serves both:

* ``helm`` - the real ``helm template`` command, used automatically when a
  ``helm`` binary is on PATH (or set RENDERER=helm).
* ``helmlite`` - tools/helmlite, a stdlib-only Go re-implementation of the
  part of Helm this chart uses. It is built once per test session. For it,
  this module does what Helm does before rendering: merge the user's values
  over values.yaml (null deletes a key) and validate the result against
  values.schema.json.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "chart" / "webapp"
EXAMPLES = ROOT / "examples"
BUILD = ROOT / "build"


class RenderError(Exception):
    """The chart refused to render (schema violation, fail, required...)."""


def deep_merge(base: dict, override: dict) -> dict:
    """Merge ``override`` into a copy of ``base`` the way Helm merges values:
    maps merge recursively, everything else (lists included) is replaced, and
    a null removes the key."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if value is None:
            out.pop(key, None)
        elif isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_yaml(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


class Manifests:
    """The parsed documents of one render, with lookup helpers."""

    def __init__(self, docs: list[dict]):
        self.docs = docs

    @property
    def kinds(self) -> set[str]:
        return {d["kind"] for d in self.docs}

    def all(self, kind: str) -> list[dict]:
        return [d for d in self.docs if d["kind"] == kind]

    def get(self, kind: str, name: str | None = None) -> dict:
        found = [d for d in self.all(kind) if name is None or d["metadata"]["name"] == name]
        assert len(found) == 1, f"expected one {kind} {name or ''}, found {len(found)}"
        return found[0]

    def has(self, kind: str) -> bool:
        return bool(self.all(kind))


class Renderer:
    def __init__(self) -> None:
        choice = os.environ.get("RENDERER", "auto")
        helm = shutil.which("helm")
        if choice == "helm" or (choice == "auto" and helm):
            if not helm:
                raise RuntimeError("RENDERER=helm but no helm binary on PATH")
            self.backend, self.helm = "helm", helm
        else:
            self.backend = "helmlite"
            self.binary = self._build_helmlite()
            self.defaults = load_yaml(CHART / "values.yaml")
            self.schema = json.loads((CHART / "values.schema.json").read_text())
            chart = load_yaml(CHART / "Chart.yaml")
            # Helm exposes Chart.yaml fields with capitalised names.
            self.chart = {
                "Name": chart["name"],
                "Version": chart["version"],
                "AppVersion": chart.get("appVersion", ""),
                "Description": chart.get("description", ""),
                "Type": chart.get("type", "application"),
            }

    @staticmethod
    def _build_helmlite() -> Path:
        BUILD.mkdir(exist_ok=True)
        binary = BUILD / "helmlite"
        subprocess.run(
            ["go", "build", "-o", str(binary), "."],
            cwd=ROOT / "tools" / "helmlite",
            check=True,
        )
        return binary

    def values(self, overrides: dict | None) -> dict:
        """Merged, schema-checked values (helmlite back end)."""
        merged = deep_merge(self.defaults, overrides or {})
        errors = sorted(
            jsonschema.Draft7Validator(self.schema).iter_errors(merged),
            key=lambda e: list(e.path),
        )
        if errors:
            detail = "; ".join(
                f"{'.'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in errors
            )
            raise RenderError(f"values don't meet the specifications of the schema(s): {detail}")
        return merged

    def run(self, overrides: dict | None, release: str, namespace: str, notes: bool) -> str:
        if self.backend == "helm":
            if notes:
                pytest.skip("NOTES.txt rendering is only checked with helmlite")
            return self._run_helm(overrides, release, namespace)
        request = {
            "chartDir": str(CHART),
            "values": self.values(overrides),
            "chart": self.chart,
            "release": {"Name": release, "Namespace": namespace},
            "notes": notes,
        }
        proc = subprocess.run(
            [str(self.binary)], input=json.dumps(request), capture_output=True, text=True
        )
        if proc.returncode != 0:
            raise RenderError(proc.stderr.strip())
        return proc.stdout

    def _run_helm(self, overrides: dict | None, release: str, namespace: str) -> str:
        cmd = [self.helm, "template", release, str(CHART), "--namespace", namespace]
        tmp = None
        if overrides:
            tmp = BUILD / f"overrides-{os.getpid()}.yaml"
            BUILD.mkdir(exist_ok=True)
            tmp.write_text(yaml.safe_dump(overrides))
            cmd += ["-f", str(tmp)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
        if proc.returncode != 0:
            raise RenderError(proc.stderr.strip())
        return proc.stdout


@pytest.fixture(scope="session")
def renderer() -> Renderer:
    return Renderer()


@pytest.fixture
def render(renderer: Renderer):
    """render(overrides=None, release="rel", namespace="default") -> Manifests"""

    def _render(overrides: dict | None = None, release: str = "rel",
                namespace: str = "default") -> Manifests:
        text = renderer.run(overrides, release, namespace, notes=False)
        docs = [d for d in yaml.safe_load_all(text) if d]
        return Manifests(docs)

    return _render


@pytest.fixture
def render_error(renderer: Renderer):
    """render_error(overrides) -> the error message; fails if rendering works."""

    def _render_error(overrides: dict | None = None) -> str:
        with pytest.raises(RenderError) as info:
            renderer.run(overrides, "rel", "default", notes=False)
        return str(info.value)

    return _render_error


@pytest.fixture
def render_notes(renderer: Renderer):
    def _notes(overrides: dict | None = None, release: str = "rel",
               namespace: str = "default") -> str:
        return renderer.run(overrides, release, namespace, notes=True)

    return _notes


def containers(deploy: dict) -> list[dict]:
    return deploy["spec"]["template"]["spec"]["containers"]
