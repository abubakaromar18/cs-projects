"""ConfigMap, Secret, mounted config files and config-driven rollouts."""

import base64

from conftest import containers


def annotations(m):
    return m.get("Deployment")["spec"]["template"]["metadata"]["annotations"]


def env_from(m):
    return containers(m.get("Deployment"))[0]["envFrom"]


def test_configmap_values_are_strings(render):
    cm = render({"config": {"WORKERS": 8, "DEBUG": True}}).get("ConfigMap", "rel-webapp")
    assert cm["data"] == {
        "APP_ENV": "production", "LOG_LEVEL": "info", "WORKERS": "8", "DEBUG": "true",
    }


def test_config_can_be_removed_with_null(render):
    cm = render({"config": {"APP_ENV": None}}).get("ConfigMap", "rel-webapp")
    assert cm["data"] == {"LOG_LEVEL": "info"}


def test_config_change_rolls_pods(render):
    base = annotations(render())["checksum/config"]
    assert annotations(render())["checksum/config"] == base, "checksum must be deterministic"
    changed = annotations(render({"config": {"LOG_LEVEL": "debug"}}))["checksum/config"]
    assert changed != base


def test_no_secret_by_default(render):
    m = render()
    assert not m.has("Secret")
    assert env_from(m) == [{"configMapRef": {"name": "rel-webapp"}}]
    assert "checksum/secret" not in annotations(m)


def test_chart_managed_secret(render):
    m = render({"secrets": {"data": {"DATABASE_PASSWORD": "s3cr3t", "PIN": 1234}}})
    secret = m.get("Secret")
    assert secret["type"] == "Opaque"
    decoded = {k: base64.b64decode(v).decode() for k, v in secret["data"].items()}
    assert decoded == {"DATABASE_PASSWORD": "s3cr3t", "PIN": "1234"}
    assert {"secretRef": {"name": "rel-webapp"}} in env_from(m)
    assert len(annotations(m)["checksum/secret"]) == 64


def test_secret_change_rolls_pods(render):
    a = annotations(render({"secrets": {"data": {"K": "one"}}}))
    b = annotations(render({"secrets": {"data": {"K": "two"}}}))
    assert a["checksum/secret"] != b["checksum/secret"]
    assert a["checksum/config"] == b["checksum/config"]


def test_existing_secret_wins(render):
    m = render({"secrets": {"existingSecret": "vault-synced", "data": {"IGNORED": "x"}}})
    assert not m.has("Secret")
    assert {"secretRef": {"name": "vault-synced"}} in env_from(m)
    assert "checksum/secret" not in annotations(m)


def test_config_files_are_mounted(render):
    toml = '[server]\nport = 8080\nname = "demo"\n'
    m = render({"configFiles": {"app.toml": toml}, "configMountPath": "/etc/demo"})
    files = m.get("ConfigMap", "rel-webapp-files")
    assert files["data"]["app.toml"] == toml
    c = containers(m.get("Deployment"))[0]
    assert {"name": "config-files", "mountPath": "/etc/demo", "readOnly": True} in c["volumeMounts"]
    vols = m.get("Deployment")["spec"]["template"]["spec"]["volumes"]
    assert {"name": "config-files", "configMap": {"name": "rel-webapp-files"}} in vols


def test_config_file_change_rolls_pods(render):
    a = annotations(render({"configFiles": {"a.conf": "x=1\n"}}))
    b = annotations(render({"configFiles": {"a.conf": "x=2\n"}}))
    assert a["checksum/config"] != b["checksum/config"]


def test_invalid_env_var_names_are_rejected(render_error):
    assert "schema" in render_error({"config": {"bad-name": "x"}})
    assert "schema" in render_error({"secrets": {"data": {"9LIVES": "x"}}})
