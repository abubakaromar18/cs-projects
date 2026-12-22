# Works with either OpenTofu or Terraform: `make test TF=terraform`
TF ?= $(shell command -v tofu >/dev/null 2>&1 && echo tofu || echo terraform)

MODULES := modules/vpc modules/compute modules/database
ENVS    := environments/dev environments/prod
DIRS    := $(MODULES) $(ENVS)

.PHONY: all init fmt fmt-check validate test plan-dev clean

all: fmt-check validate test

init:
	@for d in $(DIRS); do echo "==> init $$d"; $(TF) -chdir=$$d init -backend=false -input=false >/dev/null || exit 1; done

fmt:
	$(TF) fmt -recursive

fmt-check:
	$(TF) fmt -recursive -check -diff

validate: init
	@for d in $(DIRS); do echo "==> validate $$d"; $(TF) -chdir=$$d validate || exit 1; done

test: init
	@for d in $(DIRS); do echo "==> test $$d"; (cd $$d && $(TF) test) || exit 1; done

# Real plan against your own AWS account (requires credentials).
plan-dev:
	$(TF) -chdir=environments/dev init
	$(TF) -chdir=environments/dev plan -out=dev.tfplan

clean:
	find . -type d -name .terraform -prune -exec rm -rf {} +
	find . -name '*.tfplan' -delete -o -name '.terraform.lock.hcl' -delete
