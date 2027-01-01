"""The default install: which objects exist, how they are named and labelled."""

from conftest import containers


def test_default_objects(render):
    m = render()
    assert m.kinds == {
        "ServiceAccount", "ConfigMap", "Service", "Deployment",
        "PodDisruptionBudget", "Pod",  # Pod = the `helm test` hook
    }
    assert not m.has("Secret")
    assert not m.has("HorizontalPodAutoscaler")
    assert not m.has("Ingress")


def test_fullname_is_release_dash_chart(render):
    assert render(release="shop").get("Deployment")["metadata"]["name"] == "shop-webapp"


def test_fullname_avoids_repeating_chart_name(render):
    assert render(release="webapp-prod").get("Deployment")["metadata"]["name"] == "webapp-prod"


def test_fullname_override(render):
    m = render({"fullnameOverride": "api"})
    assert {d["metadata"]["name"] for d in m.all("Service")} == {"api"}


def test_long_names_are_truncated_to_a_valid_dns_label(render):
    # 62 chars then "-webapp": truncation at 63 leaves a trailing "-",
    # which must be trimmed.
    release = "r" * 62
    name = render(release=release).get("Deployment")["metadata"]["name"]
    assert name == release
    assert len(name) <= 63 and not name.endswith("-")


def test_every_object_has_standard_labels_and_namespace(render):
    for doc in render(namespace="shop").docs:
        meta = doc["metadata"]
        labels = meta["labels"]
        assert labels["helm.sh/chart"] == "webapp-1.0.0"
        assert labels["app.kubernetes.io/managed-by"] == "Helm"
        assert labels["app.kubernetes.io/name"] == "webapp"
        assert labels["app.kubernetes.io/instance"] == "rel"
        assert labels["app.kubernetes.io/version"] == "2.4.1"
        assert meta["namespace"] == "shop"


def test_selectors_line_up(render):
    m = render()
    deploy = m.get("Deployment")
    selector = deploy["spec"]["selector"]["matchLabels"]
    pod_labels = deploy["spec"]["template"]["metadata"]["labels"]
    assert selector == {"app.kubernetes.io/name": "webapp", "app.kubernetes.io/instance": "rel"}
    assert selector.items() <= pod_labels.items()
    assert m.get("Service")["spec"]["selector"] == selector
    assert m.get("PodDisruptionBudget")["spec"]["selector"]["matchLabels"] == selector
    # Version must stay out of the immutable selector.
    assert "app.kubernetes.io/version" not in selector


def test_pod_labels_are_added_but_not_selected(render):
    deploy = render({"podLabels": {"team": "payments"}}).get("Deployment")
    assert deploy["spec"]["template"]["metadata"]["labels"]["team"] == "payments"
    assert "team" not in deploy["spec"]["selector"]["matchLabels"]


def test_service_account(render):
    m = render()
    sa = m.get("ServiceAccount")
    assert sa["metadata"]["name"] == "rel-webapp"
    assert sa["automountServiceAccountToken"] is False
    pod = m.get("Deployment")["spec"]["template"]["spec"]
    assert pod["serviceAccountName"] == "rel-webapp"
    assert pod["automountServiceAccountToken"] is False


def test_existing_service_account(render):
    m = render({"serviceAccount": {"create": False, "name": "shared"}})
    assert not m.has("ServiceAccount")
    assert m.get("Deployment")["spec"]["template"]["spec"]["serviceAccountName"] == "shared"


def test_image_defaults_to_app_version(render):
    c = containers(render().get("Deployment"))[0]
    assert c["image"] == "ghcr.io/example/webapp:2.4.1"
    assert c["imagePullPolicy"] == "IfNotPresent"


def test_image_tag_and_digest(render):
    c = containers(render({"image": {"tag": "3.0.0"}}).get("Deployment"))[0]
    assert c["image"] == "ghcr.io/example/webapp:3.0.0"
    digest = "sha256:" + "a" * 64
    m = render({"image": {"tag": "3.0.0", "digest": digest}})
    assert containers(m.get("Deployment"))[0]["image"] == f"ghcr.io/example/webapp@{digest}"
    assert m.get("Service")["metadata"]["labels"]["app.kubernetes.io/version"] == "3.0.0"


def test_image_pull_secrets(render):
    pod = render({"imagePullSecrets": [{"name": "regcred"}]}).get("Deployment")["spec"]["template"]["spec"]
    assert pod["imagePullSecrets"] == [{"name": "regcred"}]
