# Kubernetes Deployment (Helm chart) - developer tasks.
CHART   := chart/webapp
RELEASE ?= webapp
NS      ?= default
VALUES  ?= examples/values-dev.yaml
HELM    ?= helm

.PHONY: test test-go test-py lint unittest template install upgrade uninstall helm-test package clean

## test: everything that runs without a cluster (Go + pytest; uses helm if present)
test: test-go test-py

test-go:
	cd tools/helmlite && go vet ./... && go test ./...

test-py:
	python3 -m pytest

## Targets below need the real helm binary.
lint:
	$(HELM) lint $(CHART) --strict
	$(HELM) lint $(CHART) --strict -f examples/values-dev.yaml
	$(HELM) lint $(CHART) --strict -f examples/values-prod.yaml

unittest:  ## needs: helm plugin install https://github.com/helm-unittest/helm-unittest
	$(HELM) unittest $(CHART)

template:
	$(HELM) template $(RELEASE) $(CHART) -n $(NS) -f $(VALUES)

install upgrade:
	$(HELM) upgrade --install $(RELEASE) $(CHART) -n $(NS) --create-namespace -f $(VALUES) --wait --atomic

helm-test:
	$(HELM) test $(RELEASE) -n $(NS)

uninstall:
	$(HELM) uninstall $(RELEASE) -n $(NS)

package:
	$(HELM) package $(CHART) -d build

clean:
	rm -rf build .pytest_cache tests/__pycache__
