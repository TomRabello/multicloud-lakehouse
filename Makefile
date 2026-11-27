.PHONY: help install lint test run tf-fmt tf-validate tf-plan tf-apply tf-destroy docker-build docker-run clean

PY      ?= python3
VENV    ?= .venv
BIN     := $(VENV)/bin
CLOUD   ?= aws
TF_DIR  := infra/$(CLOUD)

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install:  ## Create virtualenv and install with dev extras
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -e ".[dev]"

lint:  ## Ruff lint + format check
	$(BIN)/ruff check src tests
	$(BIN)/ruff format --check src tests

test:  ## Run unit and end-to-end tests (local Delta tables)
	$(BIN)/pytest -q

run:  ## Run the full pipeline locally (CLOUD=local)
	CLOUD=local LAKEHOUSE_ROOT=./data/lakehouse $(BIN)/lakehouse all

tf-fmt:  ## Format all Terraform
	terraform fmt -recursive infra

tf-validate:  ## Validate Terraform for every cloud
	@for c in aws azure gcp; do \
		echo "== $$c"; \
		terraform -chdir=infra/$$c init -backend=false -input=false >/dev/null && \
		terraform -chdir=infra/$$c validate || exit 1; \
	done

tf-plan:  ## terraform plan for CLOUD=aws|azure|gcp
	terraform -chdir=$(TF_DIR) init -input=false
	terraform -chdir=$(TF_DIR) plan

tf-apply:  ## terraform apply for CLOUD=aws|azure|gcp
	terraform -chdir=$(TF_DIR) apply

tf-destroy:  ## Destroy everything for CLOUD=aws|azure|gcp (avoid surprise bills!)
	terraform -chdir=$(TF_DIR) destroy

docker-build:  ## Build the pipeline image
	docker build -t multicloud-lakehouse .

docker-run:  ## Run the pipeline in Docker, writing to ./data
	docker run --rm -v "$(PWD)/data:/app/data" multicloud-lakehouse all

clean:  ## Remove local data and caches
	rm -rf data spark-warehouse metastore_db derby.log .pytest_cache .ruff_cache
