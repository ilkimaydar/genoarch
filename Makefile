# Genoarch developer tasks. Raw data goes to data/ (git-ignored); built artifacts to dist/.
PY ?= python3
STORE_TAG ?= 0.1.27
STORE_DIR ?= data/phenopacket-store/$(STORE_TAG)/extracted/$(STORE_TAG)
EVAL_OUT ?= dist/eval
PORT ?= 8000

.PHONY: help install data index calibrate parity static literature roadmap test lint check hooks serve docker-build docker-run clean

help:             ## list the documented targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:[^#]*## /\t/'

install:          ## install the package with API and dev extras
	$(PY) -m pip install -e ".[api,dev]"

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

test:             ## pytest: core, API, JS parity on the mini fixture
	$(PY) -m pytest -q

lint:             ## ruff and node --check, as in CI
	ruff check core api scripts tests
	node --check web/js/engine.js
	node --check web/js/app.js
	node --check web/js/literature.js
	node --check web/js/roadmap.js

check:            ## lint and test, the same gates as CI
	$(MAKE) lint
	$(MAKE) test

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
