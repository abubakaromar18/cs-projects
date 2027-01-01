"""Render every example values file and check cluster-level invariants."""

import re

import pytest

from conftest import EXAMPLES, containers, load_yaml

DNS_LABEL = re.compile(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$")
EXAMPLE_FILES = sorted(EXAMPLES.glob("*.yaml"))


@pytest.mark.parametrize("path", EXAMPLE_FILES, ids=lambda p: p.name)
def test_example_renders_valid_objects(render, path):
    m = render(load_yaml(path), release="webapp-" + path.stem.split("-")[-1], namespace="apps")
    for doc in m.docs:
        assert doc["apiVersion"] and doc["kind"]
        name = doc["metadata"]["name"]
        assert len(name) <= 63 and DNS_LABEL.match(name), name
        for value in doc["metadata"]["labels"].values():
            assert len(value) <= 63
    for c in containers(m.get("Deployment")):
        assert c["resources"]["limits"]["memory"], "every container needs a memory limit"
        assert c["securityContext"]["allowPrivilegeEscalation"] is False


def test_examples_exist():
    assert {p.name for p in EXAMPLE_FILES} >= {"values-dev.yaml", "values-prod.yaml"}


def test_dev_profile(render):
    m = render(load_yaml(EXAMPLES / "values-dev.yaml"), release="webapp-dev")
    assert m.get("Deployment")["spec"]["replicas"] == 1
    assert not m.has("PodDisruptionBudget")
    assert not m.has("HorizontalPodAutoscaler")
    assert m.get("ConfigMap", "webapp-dev")["data"]["LOG_LEVEL"] == "debug"
    assert m.has("Secret")


def test_prod_profile(render):
    m = render(load_yaml(EXAMPLES / "values-prod.yaml"), release="webapp-prod")
    assert m.kinds >= {"Deployment", "HorizontalPodAutoscaler", "PodDisruptionBudget",
                       "Ingress", "NetworkPolicy"}
    assert not m.has("Secret"), "prod secrets come from an external secret store"
    assert "replicas" not in m.get("Deployment")["spec"]
    hpa = m.get("HorizontalPodAutoscaler")["spec"]
    assert (hpa["minReplicas"], hpa["maxReplicas"]) == (3, 20)
    assert m.get("Ingress")["spec"]["tls"]
