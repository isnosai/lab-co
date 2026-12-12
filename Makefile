.PHONY: install build check validate test compat run eval

install:        ## dev tooling
	uv sync --extra dev
build:          ## compile authoring/ sources into tasks/*/documents
	uv run labco-build-docs
check:          ## verify committed documents match their sources
	uv run labco-build-docs --check
validate:
	uv run labco-validate
test:
	uv run pytest -q
compat:         ## lab-core accepts every task (needs: uv sync --extra run)
	LAB_ROOT=$(CURDIR) uv run python scripts/check_lab_core_compat.py
run:            ## make run TASK=<area>/<task>/<scenario> MODEL=<model>
	LAB_ROOT=$(CURDIR) uv run python -m lab_core.harness.run --model $(MODEL) --task $(TASK)
eval:           ## make eval TASK=... RUN=<run-id>
	LAB_ROOT=$(CURDIR) uv run python -m lab_core.evaluation.run_eval --run-id $(RUN) --task $(TASK)
