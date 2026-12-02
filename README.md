**Citation:** Di Iorio, A., Gonzalez-Beltran, A., Osborne, F., Peroni, S., Poggi, F., Vitali, F. (2016). It ROCS! The RASH Online Conversion Service. To appear in the Companion Volume of the Proceedings of the [25th International World Wide Web Conference (WWW 2016)](http://www2016.ca/). Available in [RASH](https://rawgit.com/essepuntato/rash/master/papers/rash-poster-www2016.html) and [PDF](https://rawgit.com/essepuntato/rash/master/papers/rash-poster-www2016.pdf).

# ROCS: the RASH conversion toolkit

[![CI](https://github.com/rash-framework/rocs/actions/workflows/ci.yml/badge.svg)](https://github.com/rash-framework/rocs/actions/workflows/ci.yml) [![Compatibility](https://github.com/rash-framework/rocs/actions/workflows/compat.yml/badge.svg)](https://github.com/rash-framework/rocs/actions/workflows/compat.yml)

Sample papers that compile, per style ([table](COMPATIBILITY.md)): ![lncs](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22lncs%22%5D&label=lncs) ![icps](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22icps%22%5D&label=icps) ![acm-j-l](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22acm-j-l%22%5D&label=acm-j-l) ![peerj](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22peerj%22%5D&label=peerj) ![ts-rash](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22ts-rash%22%5D&label=ts-rash) ![ts-arxiv](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22ts-arxiv%22%5D&label=ts-arxiv) ![ts-amsart](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22ts-amsart%22%5D&label=ts-amsart) ![ts-cambridge](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22ts-cambridge%22%5D&label=ts-cambridge) ![ts-ceur](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22ts-ceur%22%5D&label=ts-ceur) ![ts-oup](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frash-framework%2Frocs%2Fmaster%2Fcompat.json&query=%24%5B%22ts-oup%22%5D&label=ts-oup)

RASH in; LaTeX, PDF, validation out; ODT and DOCX in. One command, run locally or in the container.

ROCS is Python (plus Java for Saxon and the ODT/DOCX converters) and needs only the sibling `../styles` repo: `convert` (the XSLT stylesheets), `check`, `import`, `serve`.
`engine/` is an attached TypeScript part, used through `--engine ts` and `pdf`. It is what Writ runs online and what `evaluation/` measures: the same paper through LaTeX and through the style's CSS in a browser (Paged.js), scored against the official class's PDF, as the proof that Writ's WYSIWYG view can stand in for a LaTeX compiler.

```sh
make build                                         # once: .venv (lxml, web.py), node_modules (the TypeScript part), ../styles (its dist/ CSS)
make convert FILE=paper.html [STYLE=lncs] [OUT=out/]          # LaTeX by the XSLT (lncs, icps, acm-j-l, peerj); OUT also copies the class files
make convert FILE=paper.html ENGINE=ts [STYLE=arxiv]          # LaTeX by the TypeScript part (rash, amsart, arxiv and the styles' export.xsl venues)
make pdf FILE=paper.html [STYLE=rash] [OUT=out]               # TypeScript part: the style's CSS, Paged.js, Chromium (CHROMIUM=/path to it)
make check FILE=paper.html                                    # validate against the RASH grammar
make import FILE=paper.docx [OUT=rash]                        # ODT/DOCX -> RASH
make styles                                                   # what each engine knows
make serve [PORT=9000]                                        # the original web page at http://localhost:9000/rocs
make smoke                                                    # every command above once, into out/smoke/
```

In the container (LaTeX, Chromium, Java, Saxon included): `make eval-build`, then `podman run --rm -v .:/rocs:Z rocs convert paper.html` (the same commands as `python3 -m rocs <command>`).

The TypeScript is only `engine/`; everything that runs and measures it is Python.

| Folder | What |
|---|---|
| `rocs/` | Python: the CLI (`__main__.py`), the engines ts and rocs (`engines.py`), the original web service (`web.py`; its page and assets are in `web/`) |
| `engine/` | TypeScript, the attached part: `src/latex.ts` the body walker and escaping, `src/venue.ts` the XSLT venues found in `../styles/venues/*/latex/export.xsl`, `src/pdf.ts` the browser PDF (RASH → HTML + the style's CSS → Paged.js → PDF), `src/index.ts` the exports; `cli.ts` the node entry point (LaTeX by default, `pdf`, `markup`; bin `rash2tex`) |
| `libraries/` | Saxon, the RASH grammar (`rash.rng`), the ODT/DOCX converters, and `include/`: the 2017 XSLT body templates (blocks, inlines, tables, MathML) every venue shares. Each venue's own stylesheet and LaTeX classes are in `../styles/venues/<venue>/latex/` (`rocs.xsl`, `class/`); `engines.stylesheet()` joins the two for Saxon |
| `evaluation/` | Python: the tester, `python3 -m evaluation sample\|corpus\|report\|validate`: `engines.py` (ref, ts, rocs, paged), `metrics/` (`pdf.py` poppler reading, `fingerprint.py` style checks, `layout.py` text and layout alignment, `pixels.py` pixel diff and SSIM), `runner.py`, `report.py`, `venues.py` (each style's `venue.json`), `validate.py` (xmllint), `third_party.py`, `new_style.py` + `templates/` (`make new-style`), `paths.py`, `corpus/` (`fetch_arxiv`, `html2rash`, `import_rash`, `tex2rash`), `diagnose/` |
| `tests/` | pytest: the compiler (`test_*.py`, `sample.html`) and the tester (`evaluation/`) |
| `data/` | `rash/` (the 4 upstream RASH papers), `corpus-arxiv.tsv`, `corpus-eval.txt`, `corpus-arxiv-references.json`, `results/*.csv`; `corpus/` and `classes/` are downloaded, not in git |
| `docs/` | `PLAN.md` (steps, status, the style-skill method), `NEXT.md` (rocs as the one compiler) |
| `out/` | scratch: every build and report, not in git |

`engine/` installs the styles from npm (`@rash-framework/styles`); the Python side and the evaluation read the sibling `../styles` repo, which also has the third-party LaTeX classes the npm package leaves out.

## Library

```ts
import { toLaTeX, exportLaTeX } from "rocs";
import { exportPdf } from "rocs/pdf";

toLaTeX(rashHtml, "amsart");        // built-in template
await exportLaTeX(rashHtml);        // the paper's own <meta property="writ:style">, else "rash"
await exportLaTeX(rashHtml, "cambridge");
```

Input is a RASH document as a string. Author, affiliation, keyword and subtitle data are read from the head (RDFa `about`, `prism:keyword`, `<title>` with ` -- ` before the subtitle); the body is walked as DOM. Venue fields are `<meta property="writ:<venue>.<field>">`. A venue's XSLT (`styles/venues/<venue>/latex/export.xsl`) owns only the preamble and front matter; `toLaTeX` keeps the body and all escaping. XSLT venues need well-formed XML (RASH is).

Text, URLs, ids, paths, verbatim blocks and math are sanitised so a paper cannot add LaTeX commands (see `tests/test_latex.py`). Math is a deny-list, not a parser: compile with `-no-shell-escape`.

## Service

What Writ runs: the same two exports over HTTP (`engine/server.ts`, port `ROCS_PORT`, default 8545), in an image of its own with Node and Chromium only:

```sh
podman build -f service.Containerfile -t rocs-service .   # or docker build
podman run -d -p 8545:8545 rocs-service
curl -X POST --data-binary @paper.html localhost:8545/latex            # ?template=<name>
curl -X POST --data-binary @paper.html localhost:8545/pdf -o paper.pdf  # ?style=<id>
```

An unknown template or style is a 400 with the message. No authentication: keep it on a private network behind the app. Writ's `compose.yaml` builds it straight from this repo's git URL.

## Development

```sh
pnpm install
make test        # Python tests in a venv (.venv): tests/ and tests/evaluation/
make typecheck
```

Adding a target: a new `engine/src/<target>.ts` that takes a RASH string, exported from `engine/src/index.ts`, with tests next to the others. Adding a venue: `styles/venues/<id>/latex/export.xsl` (found by folder name, no registry here). Adding a compiler to the evaluation: an `Engine` in `evaluation/engines.py`. Adding a metric: a function in `evaluation/metrics/` and a column in `evaluation/runner.py`.

## Evaluation

```sh
make eval-build
make eval                 # every paper and style, writes data/results/results.csv
make eval ARGS=arxiv      # one style: its reference sample, compiled by LaTeX, by our LaTeX route and by the Paged.js route
```

`make eval` runs `python3 -m evaluation sample` in the container: one row per paper, template and engine (`ref`, `ts`, `rocs`, `paged`): whether it compiles, pages, undefined references, and, against the reference PDF, the style checks and layout metrics. Each measured style's README gets the result between its `metrics` markers.

### Paper corpus

`make corpus ARGS=arxiv` puts real papers through one style twice, RASH → LaTeX → PDF (`ts`) and RASH → HTML+CSS → Paged.js → PDF (`paged`), and scores `paged` against `ts`.

| File | In git | What it is |
|---|---|---|
| `data/corpus-arxiv.tsv` | yes | the corpus: 45 arXiv cs.DL papers, CC BY (id, licence, authors, title) |
| `data/corpus-eval.txt` | yes | the ids the corpus run evaluates (31 arXiv papers and the 4 of `data/rash`), each a folder of `data/corpus/` |
| `data/corpus-arxiv-references.json` | yes | each paper's references and conversion flags, written by `html2rash` |
| `data/results/corpus-results-<style>.csv` | no, for now | the last full run, one row per paper |
| `data/corpus/<id>/` | no | every corpus paper, same shape whatever the source: `rash.html`, its images, `meta.json` (id, source, title, authors, licence, url); arXiv ones also keep the downloaded `index.html` |
| `out/corpus/<style>/<id>/{ts,paged}/` | no | the two PDFs, the `.tex` and its log |

```sh
make corpus-fetch                               # fills data/corpus/: downloads data/corpus-arxiv.tsv (one request every 3 s), converts it, copies the data/rash papers
python3 -m evaluation.corpus.html2rash [id ...] # only the RASH again, after changing the converter (Python >= 3.12)
make corpus ARGS=arxiv                          # every paper: writes data/results/corpus-results-arxiv.csv
make corpus ARGS="arxiv 2610.33018"             # one paper: prints its row, the CSV is left alone
make report ARGS=arxiv                          # paper/ircdl/corpus-arxiv.tex: median and IQR of each metric
make validate                                   # RASH validity of the data/rash papers and the corpus (xmllint)
python3 -I evaluation/corpus/fetch_arxiv.py --select [count] [from]   # pick a new corpus (rewrites data/corpus-arxiv.tsv): only on purpose
```

#### arxiv: LaTeX laid out as the Paged.js PDF

`engine/cli.ts pdf` also writes `<name>.tex`, LaTeX with the browser's line, page and float breaks. Compiled with latexmk and scored against the Paged.js PDF (the reference here), on the 5 RASH papers of `data/corpus-eval.txt`, style arxiv, 2026-12-02:

| Paper | Pages (Paged.js / LaTeX) | `page_agree` | `line_end_recall` | `lines_matched` | `cer_flow` | `moved` | `dy_med` (pt) | words kept (Paged.js / LaTeX) |
|---|---|---|---|---|---|---|---|---|
| evaluating-citation-functions-in-cito | 11 / 11 | 1.00 | 0.96 | 0.97 | 0.021 | 0 | 6.5 | 0.996 / 1.000 |
| rash-demo-iswc2015 | 3 / 3 | 1.00 | 1.00 | 0.99 | 0.009 | 0 | 1.9 | 1.000 / 0.997 |
| rash-poster-iswc2016 | 4 / 4 | 1.00 | 0.98 | 0.98 | 0.007 | 0 | 3.9 | 1.000 / 1.000 |
| rash-poster-www2016 | 4 / 4 | 1.00 | 1.00 | 1.00 | 0.011 | 0 | 4.6 | 1.000 / 1.000 |
| raje-doceng2017 | 17 / 17 | 1.00 | 0.98 | 0.93 | 0.019 | 0 | 11.2 | 0.991 / 0.990 |

Every paper has the same pages, every word on the same page (captions included) and nothing out of order; at least 96% of the browser's line ends are LaTeX's too. These columns are the ones that answer "is it the same document, laid out the same": pages and `page_agree` (pagination), `line_end_recall` and `lines_matched` (line breaking), `cer_flow` and `moved` (text and float placement), `dy_med` (how far a word sits from its place on the page), word recall (nothing dropped). SSIM, `pixel_diff` and `text_box_iou` are left out: they compare rasters and boxes, so a shift of one line, or LaTeX's and Chromium's different glyph shapes, costs as much as a real difference. `wer` counts a moved float twice and `cer_flow` already covers it.

To debug one style's sample after `make eval ARGS=<style>`: `python3 -m evaluation.diagnose.compare|offsets|inkshift|ruler|rules` (see each docstring).

### Metrics

Every metric is read from the final PDFs with poppler (`pdfinfo`, `pdffonts`, `pdftotext -bbox`, `pdftoppm`) and compares **ours** with a **reference**. In the sample run the reference is the official class's PDF; in the corpus run it is `ts`. Words are reduced to letters only (NFKC, lower case; digits, punctuation, bullets and math symbols dropped), because LaTeX and Chromium extract those differently without looking different. A word ends a line when the next word is more than 3 pt lower, to its left, or on another page.

**Build** (`engines.py`)

| Metric | What it is |
|---|---|
| `compiles` | a PDF came out; every other metric is blank without it |
| `pages` | page count |
| `undefined_refs` | `undefined reference` warnings in the LaTeX log (also counts `Undefined control sequence`: over-counts) |

**Style fingerprint** (`metrics/fingerprint.py`, sample run). The sample's text differs from the reference's, so these compare geometry and fonts, never words. "Body" is the pages after the first, without the top and bottom 7%. Each check passes or fails with a fixed tolerance, never loosened to pass a row; `style_score` is the share that pass (0 to 1).

| Check | How | Tolerance |
|---|---|---|
| `page_size` | width × height | 1 pt (Chromium rounds to whole CSS px) |
| `fonts` | every non-math reference family is present (subset prefix dropped; Nimbus/Liberation/Times are one family) | exact |
| `margins` | left: smallest x0 of body words; right: most common right edge past 75% of the width (the justified edge, so a long URL does not move it) | 2 pt each |
| `leading` | median gap between consecutive line positions, gaps of 8–20 pt only | 0.5 pt |
| `header_footer` | text in the top and bottom 7% of the last page, digits as `#` | equal |
| `title` | first line of the tallest words in page 1's top 40%: width (tracks size) and vertical centre (position) | 2% width, 5 pt centre |

**Text** (`metrics/layout.py`): is the content the same, in the same order?

| Metric | How | Good |
|---|---|---|
| `wer` | word edit distance over reference words; a moved float counts as a delete plus an insert | 0 |
| `cer` | letter edit distance without word boundaries over reference letters; hyphenation and letter spacing cost nothing | 0 |
| `lines_matched` | lines paired by letter histogram (cost < 0.4), in order and then in any order, so a moved block still matches; share of reference lines paired | 1 |
| `line_cer` | letters wrong inside paired lines, plus every letter of unpaired lines on both sides, over reference letters; a different line break costs, a moved block does not | 0 |

**Layout** (`metrics/layout.py`): words aligned by edit distance, only pairs with the same text are used.

| Metric | How | Good |
|---|---|---|
| `line_end_recall` | of the reference's line-ending words, the share that also end a line in ours | 1 |
| `page_agree` | aligned words on the same page | 1 |
| `dx_med` | median horizontal displacement (pt) of aligned words on the same page | 0 |
| `dy_med`, `dy_p95` | median and 95th percentile vertical displacement (pt) | 0 |
| `size_agree` | aligned words whose box height, relative to each PDF's most common body height, is within 5% (the type hierarchy, independent of font ascent) | 1 |
| `text_box_iou` | per page, intersection over union of the box around all text; mean over pages | 1 |

**Pixels** (`metrics/pixels.py`): pages as 50 dpi grey; a missing page or one more than 1 px off in size scores blank (pixel diff) or 0 (SSIM).

| Metric | How | Good |
|---|---|---|
| `pixel_diff` | share of pixels differing by more than 64 of 255, per page (corpus: page 1 only, `pixel_diff_p1`) | 0 |
| `ssim` | structural similarity on 8×8 blocks, stride 4, mean per page then over pages. 1 px is 1.44 pt, so a one-line shift already lowers it: read it with `dx`/`dy` | 1 |

**Fonts and content** (`runner.py`, corpus run)

| Metric | How | Good |
|---|---|---|
| `fonts_missing` | reference families ours lacks | empty |
| `ts_word_recall`, `paged_word_recall` | words of 5+ letters of the source RASH (no math, no head) found in each PDF: measured against the source, so a block both routes drop still shows | 1 |

Reading them together: content (`*_word_recall`, `lines_matched`, `cer`), reading order (`wer` well above `cer` means blocks moved), line breaking (`line_end_recall`, `line_cer`), pagination (`pages`, `page_agree`, `dy_*`), type hierarchy (`size_agree`), look (`text_box_iou`, `ssim`, `pixel_diff`). Numbers are rounded as JavaScript does (`toFixed`), so they stay comparable with the first, TypeScript, implementation.

### Setting up on another machine

1. **Tools**: git, Node ≥ 24, pnpm, Python 3, podman, ImageMagick (`magick`/`convert`: SVG figures and multi-panel figures).
2. **Repos side by side** (rocs links `../styles`, and the container mounts it):
   ```sh
   mkdir writeditor && cd writeditor
   git clone git@github.com:rash-framework/rocs.git
   git clone git@github.com:rash-framework/styles.git
   (cd styles && pnpm install && pnpm build)
   (cd rocs && make setup)
   ```
   Check out the same branch in both when the work spans them.
3. **Third-party LaTeX classes and samples**: not in git (copyright), required by the tests and the scorer. `make check-third-party` lists what is missing and points to each `SOURCE.txt`:
   - `styles/venues/arxiv/latex/class/PRIMEarxiv.sty`, `styles/venues/arxiv/latex/sample/`: PRIME AI arXiv template (`styles/venues/arxiv/latex/SOURCE.txt`)
   - `styles/venues/ceur/latex/class/`, `styles/venues/ceur/latex/sample/`, `rocs/data/classes/ceurart/`: CEUR-WS `CEURART.zip`
   - `styles/venues/oup/latex/class/`, `styles/venues/oup/latex/sample/`, `rocs/data/classes/oup/`: OUP authoring template
   - `rocs/tests/chr-sample.html`: RASH of the Cambridge CHR sample

   Download sources are not all recorded, so the simplest way is to carry them from a machine that has them:
   ```sh
   # on the old machine, in the folder holding rocs/ and styles/
   tar czf writ-third-party.tgz styles/venues/*/latex/class styles/venues/*/latex/sample rocs/data/classes rocs/tests/chr-sample.html
   # on the new one, same folder
   tar xzf writ-third-party.tgz
   ```
4. **Container** (LaTeX, Chromium, fonts; the scorer runs only in it): `cd rocs && make eval-build`
5. **Corpus**: `make corpus-fetch`, then `make corpus ARGS=arxiv`. Check `make test` passes too.

## The original service

# The RASH Online Conversion Service (ROCS)

The *RASH Online Conversion Service*, or *ROCS*, is a Python web application based on [web.py](http://webpy.org) that allows one to convert an ODT document written according to the [simple  guidelines](https://rawgit.com/essepuntato/rash/master/documentation/rash-in-odt.odt) into RASH, and from RASH into LaTeX compliant with the [Springer LNCS LaTeX class](https://www.springer.com/computer/lncs?SGWID=0-164-6-793341-0) and [ACM ICPS class](https://www.acm.org/publications/proceedings-template).

For running the service, one has to call the script ``start.sh`` followed by the port where to made available the service, e.g.:

<pre><code>./start.sh 9000</code></pre>

For using the service, open a browser and access to the URL ``http://localhost:[port]/rocs``. If you call the service as suggested above on the port 9000, the URL to access with the browser will be ``http://localhost:9000/rocs``.

Please run the script ``stop.sh`` to stop the service.

## Online version

An online version of *ROCS* is available at http://dasplab.cs.unibo.it/rocs.


## Requirements

* [web.py](http://webpy.org/)
* [lxml](http://lxml.de/)

### Installation steps on Max OS X

1. pip install web.py
1. brew install libxml2
1. xcode-select --install
1. pip install lxml