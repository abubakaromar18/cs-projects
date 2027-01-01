"""Service, Ingress, NetworkPolicy, the `helm test` hook and NOTES.txt."""


def test_service(render):
    svc = render().get("Service")
    assert svc["spec"]["type"] == "ClusterIP"
    assert svc["spec"]["ports"] == [{"name": "http", "port": 80, "targetPort": "http", "protocol": "TCP"}]
    assert "annotations" not in svc["metadata"]


def test_service_type_and_annotations(render):
    svc = render({"service": {"type": "LoadBalancer", "port": 443,
                              "annotations": {"cloud/lb-type": "nlb"}}}).get("Service")
    assert svc["spec"]["type"] == "LoadBalancer"
    assert svc["spec"]["ports"][0]["port"] == 443
    assert svc["metadata"]["annotations"] == {"cloud/lb-type": "nlb"}


def test_ingress_with_tls(render):
    ing = render({"ingress": {
        "enabled": True,
        "className": "nginx",
        "annotations": {"cert-manager.io/cluster-issuer": "letsencrypt"},
        "hosts": [{"host": "shop.example.test",
                   "paths": [{"path": "/", "pathType": "Prefix"}, {"path": "/api"}]}],
        "tls": [{"secretName": "shop-tls", "hosts": ["shop.example.test"]}],
    }}).get("Ingress")
    spec = ing["spec"]
    assert ing["apiVersion"] == "networking.k8s.io/v1"
    assert spec["ingressClassName"] == "nginx"
    assert spec["tls"] == [{"hosts": ["shop.example.test"], "secretName": "shop-tls"}]
    (rule,) = spec["rules"]
    assert rule["host"] == "shop.example.test"
    paths = rule["http"]["paths"]
    assert [p["path"] for p in paths] == ["/", "/api"]
    assert paths[1]["pathType"] == "Prefix"  # defaulted
    assert paths[0]["backend"] == {"service": {"name": "rel-webapp", "port": {"number": 80}}}
    assert ing["metadata"]["annotations"]["cert-manager.io/cluster-issuer"] == "letsencrypt"


def test_ingress_without_class_or_tls(render):
    spec = render({"ingress": {"enabled": True}}).get("Ingress")["spec"]
    assert "ingressClassName" not in spec and "tls" not in spec


def test_ingress_needs_hosts(render_error):
    assert "at least one entry in ingress.hosts" in render_error({"ingress": {"enabled": True, "hosts": []}})


def test_network_policy_defaults_to_same_namespace(render):
    m = render({"networkPolicy": {"enabled": True}})
    np = m.get("NetworkPolicy")
    assert np["spec"]["podSelector"]["matchLabels"] == m.get("Service")["spec"]["selector"]
    assert np["spec"]["policyTypes"] == ["Ingress"]
    assert np["spec"]["ingress"] == [{
        "from": [{"podSelector": {}}],
        "ports": [{"port": "http", "protocol": "TCP"}],
    }]


def test_network_policy_custom_peers(render):
    peers = [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "ingress-nginx"}}}]
    np = render({"networkPolicy": {"enabled": True, "ingressFrom": peers}}).get("NetworkPolicy")
    assert np["spec"]["ingress"][0]["from"] == peers


def test_helm_test_hook(render):
    pod = render().get("Pod")
    assert pod["metadata"]["name"] == "rel-webapp-test-connection"
    assert pod["metadata"]["annotations"]["helm.sh/hook"] == "test"
    c = pod["spec"]["containers"][0]
    assert c["args"][-1] == "http://rel-webapp:80/readyz"
    assert pod["spec"]["restartPolicy"] == "Never"
    assert not render({"tests": {"enabled": False}}).has("Pod")


def test_notes_port_forward(render_notes):
    notes = render_notes(namespace="shop")
    assert "rel-webapp 2.4.1 is deployed to namespace shop." in notes
    assert "kubectl port-forward -n shop svc/rel-webapp 8080:80" in notes
    assert "helm test rel -n shop" in notes
    assert "Autoscaling" not in notes


def test_notes_ingress_and_hpa(render_notes):
    notes = render_notes({
        "ingress": {"enabled": True, "hosts": [{"host": "a.test", "paths": [{"path": "/app"}]}],
                    "tls": [{"secretName": "t", "hosts": ["a.test"]}]},
        "autoscaling": {"enabled": True},
    })
    assert "https://a.test/app" in notes
    assert "Autoscaling between 2 and 10 replicas" in notes
    assert "port-forward" not in notes
