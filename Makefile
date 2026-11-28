# make setup       once: the Python venv (.venv) and the Node packages; then bin/rocs <command> (convert, pdf, check, import, styles, serve)
# make serve       the web page on http://localhost:9000/rocs (PORT=9000)
# make test        unit tests (Python, in a venv): the compiler through python3 -m rocs, and the evaluation package
# make typecheck   the TypeScript (engine/, renderer/)
# make eval-build  the container the evaluation runs in (LaTeX, poppler, Chromium, Saxon)
# make eval        python3 -m evaluation sample in the container; ARGS="arxiv" for one style (see README.md)
# make corpus      python3 -m evaluation corpus in the container; ARGS="arxiv [paper ...]"
# make report      paper/ircdl/ tables from data/results/; ARGS="arxiv"
# make new-style ID=<id> NAME="<Name>"   scaffold a style folder in ../styles
VENV := .venv
PYTEST := $(VENV)/bin/pytest
CONTAINER := podman run --rm -v .:/w:Z -v ../styles:/styles:Z -w /w rocs

.PHONY: setup serve test typecheck eval-build eval corpus corpus-fetch report validate view new-style check-third-party clean

$(PYTEST): requirements.txt requirements-dev.txt
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q -r requirements.txt -r requirements-dev.txt
	touch $@

setup: $(PYTEST) node_modules

serve: $(PYTEST)
	$(VENV)/bin/python -m rocs serve $(or $(PORT),9000)

node_modules: package.json
	corepack pnpm install
	touch $@

test: check-third-party $(PYTEST) node_modules
	$(PYTEST) -q tests evaluation/tests

# the class files and samples are third-party, not in git, and required (see each SOURCE.txt)
check-third-party: node_modules
	python3 evaluation/third_party.py

typecheck: node_modules
	corepack pnpm exec tsc --noEmit

eval-build:
	podman build -t rocs -f container/Containerfile .

# data/corpus/<id>/ (gitignored), one folder per paper, same shape whatever the source: rash.html, its images, meta.json.
# Sources: the arXiv papers of data/corpus-arxiv.tsv (downloaded, then converted) and the 4 papers of vendor/rash (copied)
corpus-fetch:
	python3 -I evaluation/corpus/fetch_arxiv.py
	python3 -m evaluation.corpus.html2rash
	python3 -m evaluation.corpus.import_rash

corpus:
	$(CONTAINER) python3 -m evaluation corpus $(ARGS)

eval: check-third-party
	$(CONTAINER) python3 -m evaluation sample $(ARGS)

report: $(PYTEST)
	$(VENV)/bin/python -m evaluation report $(ARGS)

validate:
	python3 -m evaluation validate

# serves the folder above this repo (the styles package is reached from the page too); open
#   http://localhost:8000/$(notdir $(CURDIR))/out/<style>/paged/<sample>.<style>.paged.view.html
# (run `make eval ARGS=<style>` first; it is the page the PDF is printed from). It links node_modules/@writeditor/styles/dist/<style>.css:
# after editing a style, `pnpm build` in ../styles and reload: no new `make eval` needed.
view:
	python3 -m http.server 8000 --directory ..

new-style:
	python3 evaluation/new_style.py $(ID) "$(NAME)"

clean:
	rm -rf $(VENV) .pytest_cache
	find . -name __pycache__ -not -path ./node_modules -prune -exec rm -rf {} +
