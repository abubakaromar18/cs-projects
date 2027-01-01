"""Pod spec hardening, probes, rollout strategy and scheduling."""

from conftest import containers


def pod_spec(m):
    return m.get("Deployment")["spec"]["template"]["spec"]


def test_replicas_and_rollout_strategy(render):
    spec = render().get("Deployment")["spec"]
    assert spec["replicas"] == 2
    assert spec["strategy"] == {
        "type": "RollingUpdate",
        "rollingUpdate": {"maxSurge": "25%", "maxUnavailable": 0},
    }


def test_pod_and_container_security(render):
    m = render()
    pod = pod_spec(m)
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert pod["securityContext"]["seccompProfile"] == {"type": "RuntimeDefault"}
    sc = containers(m.get("Deployment"))[0]["securityContext"]
    assert sc == {
        "allowPrivilegeEscalation": False,
        "readOnlyRootFilesystem": True,
        "capabilities": {"drop": ["ALL"]},
    }


def test_read_only_root_gets_writable_tmp(render):
    m = render()
    c = containers(m.get("Deployment"))[0]
    assert {"name": "tmp", "mountPath": "/tmp"} in c["volumeMounts"]
    assert {"name": "tmp", "emptyDir": {}} in pod_spec(m)["volumes"]


def test_probes(render):
    c = containers(render().get("Deployment"))[0]
    assert c["livenessProbe"]["httpGet"] == {"path": "/healthz", "port": "http"}
    assert c["readinessProbe"]["httpGet"] == {"path": "/readyz", "port": "http"}
    assert c["startupProbe"]["failureThreshold"] == 30
    assert c["ports"] == [{"name": "http", "containerPort": 8080, "protocol": "TCP"}]


def test_startup_probe_can_be_disabled(render):
    c = containers(render({"probes": {"startup": {"enabled": False}}}).get("Deployment"))[0]
    assert "startupProbe" not in c
    assert "livenessProbe" in c


def test_resources_pass_through(render):
    res = {"requests": {"cpu": "250m", "memory": "256Mi"}, "limits": {"memory": "512Mi"}}
    assert containers(render({"resources": res}).get("Deployment"))[0]["resources"] == res


def test_downward_api_and_extra_env(render):
    extra = [{"name": "FEATURE_X", "value": "on"}]
    env = containers(render({"extraEnv": extra}).get("Deployment"))[0]["env"]
    names = [e["name"] for e in env]
    assert names == ["POD_NAME", "POD_NAMESPACE", "FEATURE_X"]
    assert env[0]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.name"


def test_default_topology_spread(render):
    (tsc,) = pod_spec(render())["topologySpreadConstraints"]
    assert tsc["topologyKey"] == "kubernetes.io/hostname"
    assert tsc["whenUnsatisfiable"] == "ScheduleAnyway"
    assert tsc["labelSelector"]["matchLabels"]["app.kubernetes.io/instance"] == "rel"


def test_custom_scheduling(render):
    zone = [{"maxSkew": 1, "topologyKey": "topology.kubernetes.io/zone",
             "whenUnsatisfiable": "DoNotSchedule",
             "labelSelector": {"matchLabels": {"app": "x"}}}]
    tol = [{"key": "dedicated", "operator": "Equal", "value": "web", "effect": "NoSchedule"}]
    pod = pod_spec(render({
        "topologySpreadConstraints": zone,
        "tolerations": tol,
        "nodeSelector": {"kubernetes.io/arch": "arm64"},
    }))
    assert pod["topologySpreadConstraints"] == zone
    assert pod["tolerations"] == tol
    assert pod["nodeSelector"] == {"kubernetes.io/arch": "arm64"}
    assert "affinity" not in pod


def test_pod_annotations_merge_with_checksums(render):
    ann = render({"podAnnotations": {"prometheus.io/scrape": "true"}}).get(
        "Deployment")["spec"]["template"]["metadata"]["annotations"]
    assert ann["prometheus.io/scrape"] == "true"
    assert len(ann["checksum/config"]) == 64
