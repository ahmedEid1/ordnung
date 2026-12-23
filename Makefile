PY ?= .venv/bin/python
UV ?= uv
SAMPLES_MANIFEST = src/ordnung/demo/samples/manifest.json
DE_ZIP ?= DE.zip

.PHONY: help install web-dev serve test lint typecheck check audit build-web openapi demo eval eval-report browser e2e ui-audit capture samples postcodes constraints build-constraints clean

.DEFAULT_GOAL := help

help:               ## list the targets and what each does (a bare `make` does this too)
	@awk 'BEGIN { FS = ":[^#]*## " } /^[a-z][a-z0-9-]*:[^=#]*## / { printf "  %-15s %s\n", $$1, $$2 }' $(firstword $(MAKEFILE_LIST))

install:            ## install backend (editable, dev extras, the versions CI pins) and frontend deps
	$(UV) venv -q .venv || true
	$(UV) pip install -e ".[dev]" -c constraints.txt
	cd web && npm ci

serve:              ## run the API + built UI on http://127.0.0.1:8765
	.venv/bin/ordnung serve

web-dev:            ## run the Vite dev server (proxies /api to :8765)
	cd web && npm run dev

test:               ## backend tests + frontend unit tests
	$(PY) -m pytest -m "not slow" -n auto --dist loadfile --cov=ordnung --cov-report=term-missing:skip-covered
	$(PY) -m pytest -m slow -n auto --dist loadfile
	cd web && npm test

lint:               ## ruff (lint, and the format check) over src, tests, scripts and evals; the web app's ESLint
	$(PY) -m ruff check src tests scripts evals
	$(PY) -m ruff format --check src tests scripts evals
	cd web && npm run lint

typecheck:          ## mypy (strict, over the files pyproject.toml names); the web app's TypeScript check
	$(PY) -m mypy
	cd web && npm run typecheck

check: lint typecheck test   ## lint, types and tests (CI also runs the rules coverage gate, the benchmark's replays, the report's check, demo --check, the build check and e2e)

# CVE-2026-137940 (Pillow 13.0.0: a crash in ImageMath's integer division) has no fixed release yet, and every older
# version has more known flaws. Nothing here uses ImageMath. Take the exception out with the first Pillow that fixes it
audit:              ## known flaws in the Python packages of constraints.txt and in the web app's own packages
	uvx pip-audit --strict --no-deps --disable-pip -r constraints.txt --ignore-vuln CVE-2026-137940
	cd web && npm audit --omit=dev --audit-level=high

build-web:          ## build the SPA into src/ordnung/web/dist
	cd web && npm run build

openapi:            ## regenerate web/openapi.json and TS types from the FastAPI app
	.venv/bin/ordnung openapi > web/openapi.json
	cd web && npm run gen:api

samples:            ## regenerate the demo's fictional sample life (src/ordnung/demo/samples)
	$(PY) scripts/make_sample_life.py

postcodes:          ## rebuild the postcode table from GeoNames' DE.zip (download it first; DE_ZIP=path, --check: CHECK=1)
	$(PY) -I scripts/make_postcode_table.py $(DE_ZIP) $(if $(CHECK),--check)

constraints:        ## re-pin what CI and `make install` install (CONSTRAINTS_ARGS=--upgrade for the newest); the samples' libraries keep their manifest's versions
	pins=$$(mktemp) && trap 'rm -f "$$pins"' EXIT && \
	$(PY) -c 'import json; env = json.load(open("$(SAMPLES_MANIFEST)"))["generator"]["environment"]; print(*(f"{name}=={env[name]}" for name in ("fpdf2", "fonttools", "pillow", "pypdfium2")), sep="\n")' > "$$pins" && \
	$(UV) pip compile pyproject.toml --extra dev --universal --python-version 3.11 -c "$$pins" --custom-compile-command "make constraints" --no-annotate -o constraints.txt $(CONSTRAINTS_ARGS)

build-constraints:  ## re-pin, with hashes, what builds the sdist and the wheel (pyproject.toml's build-system and what it needs)
	reqs=$$(mktemp) && trap 'rm -f "$$reqs"' EXIT && \
	$(PY) -c 'import tomllib; print(*tomllib.load(open("pyproject.toml", "rb"))["build-system"]["requires"], sep="\n")' > "$$reqs" && \
	$(UV) pip compile "$$reqs" --generate-hashes --universal --python-version 3.11 --no-annotate --custom-compile-command "make build-constraints" -o build-constraints.txt

demo:               ## explore the sample life (replayed model outputs, zero tokens)
	.venv/bin/ordnung demo --serve

eval:               ## replay the test split (no model call) into evals/results/<today>-claude-sonnet-5-test.json, a throwaway: delete it, never commit it
	.venv/bin/ordnung eval

eval-report:        ## write the evaluation's report (docs/evals.md, its chart and the README block) from evals/PROTOCOL.md and the results files
	$(PY) -m evals.summary --write

browser:            ## the Chromium Playwright drives (skipped when PW_CHROMIUM_PATH names one)
	@if [ -z "$$PW_CHROMIUM_PATH" ]; then cd web && npx playwright install chromium; fi

e2e: build-web browser   ## Playwright end-to-end tests: the demo, then the real app with a fake Claude
	cd web && npx playwright test

UI_AUDIT_DIR ?= /tmp/ordnung-ui-audit
UI_AUDIT_PORT ?= 8811
UI_AUDIT_ARGS ?=

ui-audit: build-web browser ## screenshots + layout/a11y probes of every screen: demo, first run, static demo (ports N..N+2)
	node web/scripts/ui-audit.mjs --target demo,fresh,static --port $(UI_AUDIT_PORT) --data $(UI_AUDIT_DIR)/data --out $(UI_AUDIT_DIR)/out $(UI_AUDIT_ARGS)

capture: build-web browser  ## screenshots for the README and the guide (two from the real app), the demo video and GIF (needs ffmpeg)
	scripts/capture.sh

clean:              ## caches and coverage; the committed web build in src/ordnung/web/dist stays
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis htmlcov .coverage coverage.xml web/dist
