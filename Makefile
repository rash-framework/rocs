# make build                  the Python venv (.venv), the Node packages and ../styles (its dist/ CSS and the third-party LaTeX classes and samples, downloaded and sha256-checked); CLASSES="ceur oup" for only those (default: all); `make setup` is the same without ../styles
# make convert FILE=x.html     RASH -> LaTeX on stdout; STYLE=lncs|icps|acm-j-l|peerj, ENGINE=ts (then STYLE=rash|amsart|arxiv|cambridge|ceur|oup), OUT=dir (adds the class files)
# make pdf FILE=x.html         RASH -> PDF in the style's CSS (TypeScript part, Paged.js); STYLE=rash, OUT=out, CHROMIUM=/path/to/chromium
# make check FILE=x.html       validate against the RASH grammar
# make import FILE=x.docx      ODT/DOCX -> RASH folder; OUT=rash
# make styles                  the styles each engine knows
# make serve                   the web page on http://localhost:9000/rocs (PORT=9000)
# make compat                  per style: sample papers that compile and the eval metrics, into COMPATIBILITY.md and compat.json
# make smoke                   every command above once, on the files in tests/ and data/rash/, into out/smoke/
# make test        unit tests (Python, in a venv): the compiler through python3 -m rocs, and the evaluation package
# make typecheck   the TypeScript (engine/)
# make eval-build  the container the evaluation runs in (LaTeX, poppler, Chromium, Saxon)
# make eval        python3 -m evaluation sample in the container; ARGS="arxiv" for one style (see README.md)
# make corpus      python3 -m evaluation corpus in the container; ARGS="arxiv [paper ...]"
# make diff        line by line diff of corpus PDFs, score and first difference per paper; ARGS="arxiv [paper ...] [--images]"
# make report      paper/ircdl/ tables from data/results/; ARGS="arxiv"
# make new-style ID=<id> NAME="<Name>"   scaffold a style folder in ../styles
VENV := .venv
PYTEST := $(VENV)/bin/pytest
ROCS := $(VENV)/bin/python -m rocs
SMOKE := out/smoke
CONTAINER := podman run --rm --entrypoint "" -v $(CURDIR):/w:Z -v $(abspath ../styles):/styles:Z -w /w rocs

.PHONY: build setup convert pdf check import styles smoke serve test typecheck eval-build eval corpus diff corpus-fetch report validate view new-style check-third-party compat clean

$(PYTEST): requirements.txt requirements-dev.txt
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q -r requirements.txt -r requirements-dev.txt
	touch $@

setup: $(PYTEST) node_modules

build: setup
	cd ../styles && corepack pnpm install && corepack pnpm build && corepack pnpm classes $(CLASSES)

convert: $(PYTEST)
	$(ROCS) convert $(FILE) $(if $(STYLE),--style $(STYLE)) $(if $(ENGINE),--engine $(ENGINE)) $(if $(OUT),-o $(OUT))

pdf: $(PYTEST) node_modules
	$(ROCS) pdf $(FILE) --style $(or $(STYLE),rash) -o $(or $(OUT),out)

check: $(PYTEST)
	$(ROCS) check $(FILE)

import: $(PYTEST)
	$(ROCS) import $(FILE) -o $(or $(OUT),rash)

styles: $(PYTEST)
	$(ROCS) styles

serve: $(PYTEST)
	$(ROCS) serve $(or $(PORT),9000)

# each command once; fails at the first one that does not produce its file. serve is started, asked for the page and one conversion, stopped.
PAPER := data/rash/papers/rash-poster-www2016.html
smoke: setup
	rm -rf $(SMOKE) && mkdir -p $(SMOKE)
	$(ROCS) styles --json | grep -q '"rocs"'
	$(ROCS) check $(PAPER)
	for s in lncs icps acm-j-l peerj; do $(ROCS) convert $(PAPER) --style $$s -o $(SMOKE)/rocs-$$s && test -s $(SMOKE)/rocs-$$s/rash-poster-www2016.tex || exit 1; done
	for s in rash amsart arxiv cambridge ceur oup; do $(ROCS) convert tests/sample.html --engine ts --style $$s > $(SMOKE)/ts-$$s.tex && grep -q 'end{document}' $(SMOKE)/ts-$$s.tex || exit 1; done
	$(ROCS) pdf tests/sample.html --style rash -o $(SMOKE)/pdf && test -s $(SMOKE)/pdf/sample.pdf
	$(ROCS) import data/rash/import/rash-in-odt-simplified.odt -o $(SMOKE)/odt && find $(SMOKE)/odt -name "*.html" | grep -q .
	$(ROCS) import data/rash/import/rash-in-docx-simplified.docx -o $(SMOKE)/docx && find $(SMOKE)/docx -name "*.html" | grep -q .  # docx2rash writes into a <name>/ subfolder
	$(ROCS) serve 9137 > $(SMOKE)/serve.log 2>&1 & pid=$$!; trap "kill $$pid" EXIT; \
	  for i in 1 2 3 4 5 6 7 8 9 10; do curl -sf -o /dev/null localhost:9137/rocs && break; sleep 0.5; done; \
	  curl -sf -o /dev/null localhost:9137/static/css/bootstrap.min.css && \
	  curl -sf -F file=@$(PAPER) -F latex=lncs -o $(SMOKE)/serve.zip localhost:9137/rocs/process && unzip -l $(SMOKE)/serve.zip | grep -q '\.tex'
	@echo "smoke: every command works"

compat: setup
	$(VENV)/bin/python scripts/compat.py

node_modules: package.json
	corepack pnpm install
	touch $@

test: check-third-party $(PYTEST) node_modules
	node --test engine/src/*.test.ts
	$(PYTEST) -q tests

# the class files and samples are third-party, not in git, and required (see each SOURCE.txt)
check-third-party: node_modules
	python3 evaluation/third_party.py

typecheck: node_modules
	corepack pnpm exec tsc --noEmit

eval-build:
	podman build -t rocs .

# data/corpus/<id>/ (gitignored), one folder per paper, same shape whatever the source: rash.html, its images, meta.json.
# Sources: the arXiv papers of data/corpus-arxiv.tsv (downloaded, then converted) and the 4 papers of data/rash (copied)
corpus-fetch:
	python3 -I evaluation/corpus/fetch_arxiv.py
	python3 -m evaluation.corpus.html2rash
	python3 -m evaluation.corpus.import_rash

corpus:
	$(CONTAINER) python3 -m evaluation corpus $(ARGS)

diff:
	$(CONTAINER) python3 -m evaluation.diagnose.pagediff $(ARGS)

eval: check-third-party
	$(CONTAINER) python3 -m evaluation sample $(ARGS)

report: $(PYTEST)
	$(VENV)/bin/python -m evaluation report $(ARGS)

validate:
	python3 -m evaluation validate

# serves the folder above this repo (the styles package is reached from the page too); open
#   http://localhost:8000/$(notdir $(CURDIR))/out/<style>/paged/<sample>.<style>.paged.view.html
# (run `make eval ARGS=<style>` first; it is the page the PDF is printed from). It links node_modules/@rash-framework/styles/dist/<style>.css:
# after editing a style, `pnpm build` in ../styles and reload: no new `make eval` needed.
view:
	python3 -m http.server 8000 --directory ..

new-style:
	python3 evaluation/new_style.py $(ID) "$(NAME)"

clean:
	rm -rf $(VENV) .pytest_cache
	find . -name __pycache__ -not -path ./node_modules -prune -exec rm -rf {} +
