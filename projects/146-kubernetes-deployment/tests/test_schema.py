"""values.schema.json: good values pass, mistakes fail before anything renders."""

import json

import jsonschema
import pytest

from conftest import CHART, EXAMPLES, deep_merge, load_yaml

SCHEMA = json.loads((CHART / "values.schema.json").read_text())
DEFAULTS = load_yaml(CHART / "values.yaml")


def errors(overrides):
    merged = deep_merge(DEFAULTS, overrides)
    return list(jsonschema.Draft7Validator(SCHEMA).iter_errors(merged))


def test_schema_is_a_valid_draft7_schema():
    jsonschema.Draft7Validator.check_schema(SCHEMA)


def test_defaults_are_valid():
    assert errors({}) == []


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.yaml")), ids=lambda p: p.name)
def test_examples_are_valid(path):
    assert errors(load_yaml(path)) == []


@pytest.mark.parametrize("bad", [
    {"replicaCont": 3},                                   # typo in a top-level key
    {"image": {"tagg": "1.0"}},                           # typo in a nested key
    {"replicaCount": -1},
    {"replicaCount": "3"},
    {"image": {"pullPolicy": "Sometimes"}},
    {"image": {"digest": "sha256:short"}},
    {"containerPort": 70000},
    {"service": {"type": "ExternalName"}},
    {"strategy": {"maxSurge": "lots"}},
    {"probes": {"liveness": {"path": "healthz"}}},        # must start with /
    {"ingress": {"hosts": [{"host": "x", "paths": [{"path": "/", "pathType": "Regex"}]}]}},
    {"podDisruptionBudget": {"minAvailable": "half"}},
    {"autoscaling": {"minReplicas": 0}},
    {"configFiles": {"a.conf": 42}},
], ids=repr)
def test_mistakes_are_rejected(bad):
    assert errors(bad), f"{bad} should violate the schema"


def test_render_reports_schema_errors(render_error):
    assert "schema" in render_error({"replicaCont": 3})
