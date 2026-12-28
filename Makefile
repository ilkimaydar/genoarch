# Genoarch developer tasks. Raw data goes to data/ (git-ignored); built artifacts to dist/.
PY ?= python3
STORE_TAG ?= 0.1.27
STORE_DIR ?= data/phenopacket-store/$(STORE_TAG)/extracted/$(STORE_TAG)
EVAL_OUT ?= dist/eval
PORT ?= 8000

.PHONY: help install install-locked data index calibrate parity static literature roadmap test lint check licence-register licence-check hooks serve docker-build docker-run clean

help:             ## list the documented targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:[^#]*## /\t/'

install:          ## install the package with API and dev extras
	$(PY) -m pip install -e ".[api,dev]"

install-locked:   ## install the exact hash-pinned packages that CI uses (Python 3.12 on Linux or macOS; see CONTRIBUTING.md)
	$(PY) -m pip install --require-hashes --no-deps -r requirements-dev.lock

data:             ## download pinned HPO release files and Phenopacket Store, verify sha256
	sh scripts/fetch_data.sh --with-store

index:            ## build web/data/index.json.gz from data/hpo
	$(PY) scripts/build_index.py --hpo-dir data/hpo --out web/data/index.json.gz

calibrate:        ## fit (beta, w, T) on the calibration slice and evaluate on the test slice
	$(PY) scripts/calibrate_evaluate.py --store $(STORE_DIR) --out $(EVAL_OUT) --calibration web/data/calibration.json

parity:           ## JS-vs-Python parity on the fixed patients written by `make calibrate`
	$(PY) scripts/parity_check.py --patients $(EVAL_OUT)/parity_patients.json --out $(EVAL_OUT)/parity

static:           ## method card, dist/site, dist/hf-space (legacy, not published) and the single-file dist/genoarch.html
	$(PY) scripts/build_static.py

literature:       ## web/data/literature.json and docs/LITERATURE.md from a record file: make literature LIT_TSV=records.tsv [LIT_FLAGS=--second-pass]
	$(PY) scripts/build_literature_json.py $(LIT_TSV) $(LIT_FLAGS)
	$(PY) scripts/build_literature_md.py

roadmap:          ## README status tables from web/data/roadmap.json (edit the data file, then run this)
	$(PY) scripts/build_roadmap_md.py

test:             ## pytest: core, API, JS parity on the mini fixture, then one pytest session for each package under packages/
	$(PY) -m pytest -q
	for pkg in packages/*/; do $(PY) -m pytest -q "$$pkg" || exit 1; done

lint:             ## ruff and node --check, as in CI
	ruff check core api scripts tests packages
	node --check web/js/engine.js
	node --check web/js/app.js
	node --check web/js/literature.js
	node --check web/js/intake_rules.js
	node --check web/js/intake.js
	node --check web/js/roadmap.js
	node --check web/js/firstuse.js
	node --check web/js/a11y.js
	node --check web/js/progress.js
	node --check web/js/worker.js
	node --check web/js/structview.js
	node --check web/js/structview_parse.js
	node --check web/js/modelhub.js
	node --check web/js/modelhub_data.js
	node --check web/js/board.js
	node --check web/js/board_data.js
	node --check web/js/report_view.js
	node --check web/js/report_data.js
	node --check web/js/pedigree.js
	node --check web/js/curation.js
	node --check web/js/limits.js
	node --check web/js/si1_core.js
	node --check web/js/si1_client.js
	node --check web/js/si1_gate.js
	node --check web/js/si1_gate_data.js
	node --check web/js/si1_evidence.js
	node --check web/js/si1_evidence_data.js
	node --check web/js/si1_asof.js
	node --check web/js/si1_asof_data.js
	node --check web/js/si1_runs.js
	node --check web/js/si1_runs_data.js
	node --check web/js/si1_export.js
	node --check web/js/si1_export_data.js
	node --check web/js/si1_account.js
	node --check web/js/si1_account_data.js
	node --check web/js/si1_review.js
	node --check web/js/si1_review_data.js
	$(PY) packages/genoarch_gov/scripts/check_gov_calls.py core api

licence-register: ## regenerate docs/LICENCE_REGISTER.md from the seed registers of packages/genoarch_resources
	PYTHONPATH=packages/genoarch_resources $(PY) -m genoarch_resources gen-docs

licence-check:    ## fail when docs/LICENCE_REGISTER.md differs from what the seed registers generate (ENG-005)
	PYTHONPATH=packages/genoarch_resources $(PY) -m genoarch_resources check

check:            ## lint and test, the same gates as CI
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) licence-check

hooks:            ## install the commit-message check as a local git hook (an existing, different hook is left alone)
	@hook="$$(git rev-parse --git-path hooks/commit-msg)" && \
	if [ -e "$$hook" ] && ! cmp -s scripts/hooks/commit-msg "$$hook"; then \
		echo "hooks: $$hook exists and differs from scripts/hooks/commit-msg; left as it is" >&2; exit 1; \
	fi && \
	mkdir -p "$$(dirname "$$hook")" && cp scripts/hooks/commit-msg "$$hook" && chmod +x "$$hook" && echo "hooks: installed $$hook"

serve:            ## API + web app on http://127.0.0.1:$(PORT)
	PYTHONPATH=core:api uvicorn genoarch_api.main:app --reload --port $(PORT)

docker-build:      ## build the image genoarch:0.1.0
	docker build -t genoarch:0.1.0 .

docker-run:        ## run the image on http://127.0.0.1:$(PORT)
	docker run --rm -p $(PORT):7860 genoarch:0.1.0

clean:             ## remove dist and tool caches
	rm -rf dist .pytest_cache .ruff_cache
