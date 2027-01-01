"""HorizontalPodAutoscaler, PodDisruptionBudget and their validation rules."""

HPA = "HorizontalPodAutoscaler"
PDB = "PodDisruptionBudget"


def test_hpa_targets_the_deployment(render):
    m = render({"autoscaling": {"enabled": True}})
    hpa = m.get(HPA)
    assert hpa["apiVersion"] == "autoscaling/v2"
    assert hpa["spec"]["scaleTargetRef"] == {
        "apiVersion": "apps/v1", "kind": "Deployment", "name": "rel-webapp",
    }
    assert hpa["spec"]["minReplicas"] == 2
    assert hpa["spec"]["maxReplicas"] == 10
    assert hpa["spec"]["metrics"] == [{
        "type": "Resource",
        "resource": {"name": "cpu", "target": {"type": "Utilization", "averageUtilization": 70}},
    }]


def test_deployment_leaves_replicas_to_the_hpa(render):
    assert "replicas" not in render({"autoscaling": {"enabled": True}}).get("Deployment")["spec"]
    assert render().get("Deployment")["spec"]["replicas"] == 2


def test_memory_and_cpu_metrics(render):
    hpa = render({"autoscaling": {"enabled": True, "targetMemoryUtilizationPercentage": 80}}).get(HPA)
    names = [metric["resource"]["name"] for metric in hpa["spec"]["metrics"]]
    assert names == ["cpu", "memory"]


def test_memory_only(render):
    hpa = render({"autoscaling": {
        "enabled": True, "targetCPUUtilizationPercentage": 0,
        "targetMemoryUtilizationPercentage": 75,
    }}).get(HPA)
    assert [x["resource"]["name"] for x in hpa["spec"]["metrics"]] == ["memory"]


def test_behavior_passes_through(render):
    behavior = {"scaleUp": {"stabilizationWindowSeconds": 0,
                            "policies": [{"type": "Pods", "value": 4, "periodSeconds": 15}]}}
    hpa = render({"autoscaling": {"enabled": True, "behavior": behavior}}).get(HPA)
    # Maps merge with the defaults, so the default scaleDown policy is kept...
    assert hpa["spec"]["behavior"]["scaleUp"] == behavior["scaleUp"]
    assert hpa["spec"]["behavior"]["scaleDown"]["stabilizationWindowSeconds"] == 300
    # ...and a null removes it.
    hpa = render({"autoscaling": {"enabled": True, "behavior": {**behavior, "scaleDown": None}}}).get(HPA)
    assert hpa["spec"]["behavior"] == behavior


def test_min_above_max_fails(render_error):
    msg = render_error({"autoscaling": {"enabled": True, "minReplicas": 5, "maxReplicas": 3}})
    assert "autoscaling.minReplicas (5) must not exceed autoscaling.maxReplicas (3)" in msg


def test_autoscaling_needs_a_metric(render_error):
    msg = render_error({"autoscaling": {"enabled": True, "targetCPUUtilizationPercentage": 0}})
    assert "needs targetCPUUtilizationPercentage or targetMemoryUtilizationPercentage" in msg


def test_cpu_autoscaling_needs_cpu_request(render_error):
    msg = render_error({"autoscaling": {"enabled": True}, "resources": {"requests": {"cpu": None}}})
    assert "needs resources.requests.cpu" in msg


def test_utilisation_is_a_percentage(render_error):
    assert "schema" in render_error({"autoscaling": {"targetCPUUtilizationPercentage": 150}})


def test_pdb_default(render):
    pdb = render().get(PDB)
    assert pdb["apiVersion"] == "policy/v1"
    assert pdb["spec"]["minAvailable"] == 1
    assert "maxUnavailable" not in pdb["spec"]


def test_no_pdb_for_a_single_replica(render):
    # minAvailable 1 of 1 pod would block every node drain.
    assert not render({"replicaCount": 1}).has(PDB)


def test_pdb_follows_hpa_minimum(render):
    values = {"replicaCount": 1, "autoscaling": {"enabled": True, "minReplicas": 3}}
    assert render(values).has(PDB)
    values["autoscaling"]["minReplicas"] = 1
    assert not render(values).has(PDB)


def test_pdb_max_unavailable(render):
    pdb = render({"podDisruptionBudget": {"minAvailable": "", "maxUnavailable": "25%"}}).get(PDB)
    assert pdb["spec"]["maxUnavailable"] == "25%"
    assert "minAvailable" not in pdb["spec"]


def test_pdb_zero_is_a_real_value(render):
    pdb = render({"podDisruptionBudget": {"minAvailable": "", "maxUnavailable": 0}}).get(PDB)
    assert pdb["spec"]["maxUnavailable"] == 0


def test_pdb_rejects_both_fields(render_error):
    msg = render_error({"podDisruptionBudget": {"minAvailable": 1, "maxUnavailable": 1}})
    assert "set only one of minAvailable or maxUnavailable" in msg


def test_pdb_rejects_neither_field(render_error):
    msg = render_error({"podDisruptionBudget": {"minAvailable": None}})
    assert "set minAvailable or maxUnavailable" in msg


def test_pdb_can_be_disabled(render):
    assert not render({"podDisruptionBudget": {"enabled": False}}).has(PDB)
