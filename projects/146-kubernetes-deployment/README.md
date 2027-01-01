# 146 · Kubernetes Deployment (Helm)

A production-style **Helm chart** for a stateless HTTP service, plus a test
suite that renders the chart and checks the generated Kubernetes objects.

One `helm upgrade --install` gives you:

| Object | Purpose |
|---|---|
| `Deployment` | Hardened pods: non-root, read-only root filesystem, all capabilities dropped, seccomp `RuntimeDefault`. Startup, liveness and readiness probes. A zero-downtime rolling update (`maxUnavailable: 0`). Spread across nodes by default. |
| `ConfigMap` | Non-secret config as environment variables (`config`), and optional files mounted read-only (`configFiles`). |
| `Secret` | Only for chart-managed secrets (`secrets.data`). You can point at a Secret managed elsewhere instead (`secrets.existingSecret`). |
| `HorizontalPodAutoscaler` | `autoscaling/v2` on CPU and/or memory utilisation, with tunable scale-up/scale-down `behavior`. |
| `PodDisruptionBudget` | Keeps pods running during node drains. Skipped automatically when only one replica can exist. |
| `Service`, `Ingress` | ClusterIP/NodePort/LoadBalancer, and an optional Ingress with TLS. |
| `NetworkPolicy` | Optional default-deny for ingress, allowing only chosen peers. |
| `ServiceAccount` | Its own identity, with the API token not mounted. |
| test `Pod` | A `helm test` hook that calls the readiness endpoint through the Service. |

## Layout

```
chart/webapp/
  Chart.yaml            chart metadata (version 1.0.0, appVersion 2.4.1)
  values.yaml           documented defaults
  values.schema.json    JSON Schema: Helm rejects bad values before rendering
  templates/
    _helpers.tpl        names, labels, image ref, cross-field validation
    deployment.yaml  configmap.yaml  secret.yaml  service.yaml  ingress.yaml
    hpa.yaml  pdb.yaml  networkpolicy.yaml  serviceaccount.yaml  NOTES.txt
    tests/test-connection.yaml      `helm test` hook
  tests/*_test.yaml     helm-unittest suites
examples/
  values-dev.yaml       1 replica, debug logging, inline dev secret
  values-prod.yaml      HPA 3-20, TLS ingress, NetworkPolicy, external secret, zone spread
tests/                  pytest suite (84 tests) that renders the chart
tools/helmlite/         stdlib-only Go renderer used when helm isn't installed
```

## Key concepts demonstrated

| Concept | Where |
|---|---|
| **Templating as a pure function.** `values → manifests`, with no cluster needed. That's what makes a chart unit-testable. | whole chart, `tests/` |
| **Declarative config and immutable selectors.** Selector labels never include the version, because `spec.selector` can't change after creation. | `webapp.selectorLabels` |
| **Content hashing to trigger rollouts.** Kubernetes doesn't restart pods when a ConfigMap changes. The chart puts a SHA-256 of the rendered ConfigMap and Secret in pod annotations, so a config change changes the pod template and starts a rolling update. | `deployment.yaml` |
| **Control loops and ownership.** The HPA owns `spec.replicas` when it is enabled, so the chart leaves that field out; otherwise every `helm upgrade` would reset the pod count. | `deployment.yaml`, `hpa.yaml` |
| **The autoscaling algorithm.** For each metric, desired = ⌈current × observed / target⌉, and the HPA takes the largest. Utilisation is a percentage of the *request*, so CPU scaling without a CPU request is rejected. | `hpa.yaml`, `webapp.validate` |
| **Availability vs. maintainability.** A PDB of `minAvailable: 1` on one replica would block every node drain, so it is only rendered when at least two replicas exist. | `pdb.yaml`, `webapp.minReplicas` |
| **Validation in layers.** JSON Schema catches types, enums, ranges and typos (`additionalProperties: false`). Template `fail` calls catch rules that span fields (min ≤ max, exactly one PDB field, a metric for the HPA). | `values.schema.json`, `_helpers.tpl` |
| **Secrets hygiene.** Secrets can come from an external store (`existingSecret`). The chart never puts secret material in a ConfigMap, and its own Secret is optional. | `secret.yaml` |
| **Least privilege and defence in depth.** Non-root user, read-only filesystem with an `emptyDir` for `/tmp`, no service-account token, optional NetworkPolicy. | `values.yaml`, `deployment.yaml` |
| **DNS-label naming.** Names are truncated to 63 characters with no trailing `-`. The release name isn't repeated when it already contains the chart name. | `webapp.fullname` |
| **Values merging semantics.** Maps merge deeply, lists are replaced, `null` deletes a key. The tests check each of these. | `tests/conftest.py::deep_merge` |
| **Writing an interpreter for a DSL.** `helmlite` re-implements Helm's render pipeline on top of Go's `text/template`: one shared template set, `include`, a function map with Sprig's argument order, `<no value>` erasure, and a YAML serialiser. | `tools/helmlite/` |

## Requirements

* Kubernetes ≥ 1.23 (for `autoscaling/v2` and `policy/v1`), and metrics-server for the HPA.
* Helm 3.
* For the offline tests: Python 3.9+ with `pip install -r requirements-dev.txt`, and Go ≥ 1.22.

## Install

```bash
# local cluster (kind/minikube)
helm upgrade --install webapp-dev chart/webapp -f examples/values-dev.yaml --wait

# production
kubectl create namespace apps
kubectl -n apps create secret generic webapp-prod-env --from-literal=DATABASE_URL=...   # or External Secrets
helm upgrade --install webapp-prod chart/webapp -n apps -f examples/values-prod.yaml --wait --atomic
helm test webapp-prod -n apps
```

Override anything at install time, e.g. `--set image.tag=2.5.0` or
`--set autoscaling.enabled=true`. Pass real secrets with `--set-file` or an
untracked `-f secrets.yaml`; never commit them.

The `make` targets wrap these: `make install VALUES=examples/values-prod.yaml NS=apps`,
`make helm-test`, `make lint`, `make template`, `make package`.

## Testing

```bash
pip install -r requirements-dev.txt
make test          # go vet + go test (helmlite), then pytest (84 tests)
make lint          # helm lint --strict with each example values file (needs helm)
make unittest      # helm-unittest suites in chart/webapp/tests (needs helm + plugin)
```

The pytest suite renders the chart in-process and asserts on the parsed
objects: names, labels and selectors, security settings, probes, checksum
rollouts, Secret and existing-Secret wiring, HPA metrics and behaviour, PDB
rules, Ingress/TLS, NetworkPolicy, the `helm test` hook, NOTES.txt, schema
rejections and both example profiles.

It chooses a renderer automatically:

* **`helm` on PATH** → it runs the real `helm template`, so the same tests
  check the chart against Helm itself. Force this with `RENDERER=helm`.
* **otherwise** → it builds `tools/helmlite` (Go standard library only), and
  in Python it does what Helm does before rendering: merges values and
  validates them against `values.schema.json`. Force this with `RENDERER=helmlite`.

> **Note on this build:** the environment this project was generated in could
> not download the `helm` binary (its release host and the Go module proxy
> were blocked). The Go tests and the 84 pytest tests were run and pass using
> the `helmlite` renderer. `helm lint` and the helm-unittest suites have **not**
> been run. Run `make lint unittest` once on a machine with Helm.
> `helmlite` covers only the template functions this chart uses. If you add a
> template that calls another Sprig function, either add it to
> `tools/helmlite/funcs.go` or test with real Helm.

## Example output

Objects rendered for `examples/values-prod.yaml` (release `webapp-prod`, namespace `apps`), as listed by the test harness:

```
ConfigMap               webapp-prod
Deployment              webapp-prod
HorizontalPodAutoscaler webapp-prod
Ingress                 webapp-prod
NetworkPolicy           webapp-prod
PodDisruptionBudget     webapp-prod
Service                 webapp-prod
ServiceAccount          webapp-prod
Pod                     webapp-prod-test-connection   (helm test hook)
```

A fragment of the rendered Deployment:

```yaml
spec:
  revisionHistoryLimit: 5          # no `replicas:` - the HPA owns it
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 25%
      maxUnavailable: 0
  template:
    metadata:
      annotations:
        checksum/config: d1ceb79d...   # sha256 of the rendered ConfigMap
```

A value error caught before anything reaches the cluster:

```console
$ helm template x chart/webapp --set autoscaling.enabled=true \
    --set autoscaling.minReplicas=5 --set autoscaling.maxReplicas=3
Error: ... autoscaling.minReplicas (5) must not exceed autoscaling.maxReplicas (3)
```

## Possible extensions

* Custom and external HPA metrics (requests per second via Prometheus Adapter), or KEDA for event-driven scaling.
* Vertical Pod Autoscaler recommendations, and `ServiceMonitor` objects for the Prometheus Operator.
* An `ExternalSecret` template, so secrets sync from Vault or AWS Secrets Manager.
* Canary or blue-green delivery with Argo Rollouts, and a GitOps setup with Argo CD or Flux.
* Schema validation of the rendered output against Kubernetes OpenAPI schemas (`kubeconform`), and `ct lint-and-install` on a kind cluster in CI.
* Publishing the chart to an OCI registry with `helm push`, and signing it with provenance files.
