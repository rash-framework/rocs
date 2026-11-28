# @writeditor/compiler

Compiles [RASH](https://github.com/essepuntato/rash) (semantic scholarly HTML) to other formats. Used by [Writ](https://github.com/writeditor/writ); it has no dependency on Writ or its editor schema.

| Target | Status |
|---|---|
| LaTeX (`rash`, `amsart`, `arxiv` preambles; XSLT venues such as `cambridge`) | done |
| PDF, DOCX, XML | planned |

```ts
import { toLaTeX, exportLaTeX } from "@writeditor/compiler";

toLaTeX(rashHtml, "amsart");        // built-in template
await exportLaTeX(rashHtml);        // the paper's own <meta property="writ:style">, else "rash"
await exportLaTeX(rashHtml, "cambridge");
```

Input is a RASH document as a string. Author, affiliation, keyword and subtitle data are read from the head (RDFa `about`, `prism:keyword`, `<title>` with ` -- ` before the subtitle); the body is walked as DOM. Venue fields are `<meta property="writ:<venue>.<field>">`. A venue's XSLT (`styles/src/<venue>/export.xsl`) owns only the preamble and front matter; `toLaTeX` keeps the body and all escaping. XSLT venues need well-formed XML (RASH is).

Text, URLs, ids, paths, verbatim blocks and math are sanitised so a paper cannot add LaTeX commands (see `compiler/test/test_latex.py`). Math is a deny-list, not a parser: compile with `-no-shell-escape`.

From the command line:

```sh
python3 -m compiler [--template arxiv] paper.html > paper.tex          # RASH in (file or stdin), LaTeX out; exit 2 on an unknown template
python3 -m compiler --engine rocs --template acm paper.html > paper.tex  # the 2017 XSLT instead (lncs, acm; needs Saxon-HE: the container)
python3 -m compiler [--engine rocs] --list                              # template names, as JSON
```

## Layout

Only what compiles RASH is TypeScript; everything that runs and measures it is Python.

| Folder | Language | What it is |
|---|---|---|
| `compiler/` | TS + Python | the compiler: `src/` (TS: `latex.ts` the body walker and escaping, `venue.ts` the XSLT venues found in `../styles/src/*/export.xsl`, `index.ts` the exports), `cli.ts` (node entry point, bin `rash2tex`), the Python front that picks the engine, ts or rocs (`__init__.py`, `__main__.py`), and its tests (`test/`, pytest) |
| `renderer/` | TS | the browser emulation of a style: RASH → HTML + the style's CSS → Paged.js → PDF (`index.ts`; `cli.ts pdf`/`markup`). What Writ's editor shows, printed; not a compiler |
| `evaluation/` | Python | the harness, `python3 -m evaluation sample\|corpus\|report\|validate` (`__main__.py`): `engines.py` (ref, ts, rocs, paged: one Strategy each), `metrics/` (`pdf.py` poppler reading, `fingerprint.py` style checks, `layout.py` text and layout alignment, `pixels.py` pixel diff and SSIM), `runner.py` (sample and corpus runs), `report.py` (style READMEs, IRCDL tables), `venues.py` (each style's `venue.json`: tex, engine, fonts), `validate.py` (RASH validity, xmllint), `third_party.py` (`make check-third-party`), `new_style.py` + `templates/` (`make new-style`), `paths.py`, `corpus/` (`fetch_arxiv`, `html2rash`, `import_rash`, `tex2rash`), `diagnose/` (one-style debugging tools), `tests/` |
| `data/` | | `corpus-arxiv.tsv`, `corpus-eval.txt`, `corpus-arxiv-references.json`, `results/*.csv` (the numbers the paper reports); `corpus/` and `classes/` are downloaded, not in git |
| `paper/ircdl/` | | tables generated for the IRCDL paper (`make report ARGS=arxiv`) |
| `docs/logs/` | | one log per venue added with the style skill (model, date, iterations, edits) |
| `vendor/rash` | | upstream RASH (git submodule): grammar, the 2017 XSLT (the `rocs` engine), classes (`cls/`), example papers with their LaTeX and PDFs |
| `container/` | | `Containerfile`: the evaluation's toolchain (LaTeX, poppler, Chromium, Saxon, Python + numpy) |
| `integrations/writ/` | TS | puts the corpus into a local Writ database (calls Writ's server code) |
| `out/` | | scratch: every build and report, not in git |
| `PLAN.md` | | steps, status and the style-skill methodology |

## Development

```sh
git submodule update --init   # upstream RASH examples used by compiler/test/test_upstream.py (vendor/rash)
pnpm install
make test        # Python tests in a venv (.venv): compiler/test and evaluation/tests
make typecheck
```

Adding a target: a new `compiler/src/<target>.ts` that takes a RASH string, exported from `compiler/src/index.ts`, with tests next to the others. Adding a venue: `styles/src/<id>/export.xsl` (found by folder name, no registry here). Adding a compiler to the evaluation: an `Engine` in `evaluation/engines.py`. Adding a metric: a function in `evaluation/metrics/` and a column in `evaluation/runner.py`.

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
| `data/corpus-eval.txt` | yes | the ids the corpus run evaluates (31 arXiv papers and the 4 of `vendor/rash`), each a folder of `data/corpus/` |
| `data/corpus-arxiv-references.json` | yes | each paper's references and conversion flags, written by `html2rash` |
| `data/results/corpus-results-<style>.csv` | yes | the last full run, one row per paper |
| `data/corpus/<id>/` | no | every corpus paper, same shape whatever the source: `rash.html`, its images, `meta.json` (id, source, title, authors, licence, url); arXiv ones also keep the downloaded `index.html` |
| `out/corpus/<style>/<id>/{ts,paged}/` | no | the two PDFs, the `.tex` and its log |

```sh
make corpus-fetch                               # fills data/corpus/: downloads data/corpus-arxiv.tsv (one request every 3 s), converts it, copies the vendor/rash papers
python3 -m evaluation.corpus.html2rash [id ...] # only the RASH again, after changing the converter (Python >= 3.12)
make corpus ARGS=arxiv                          # every paper: writes data/results/corpus-results-arxiv.csv
make corpus ARGS="arxiv 2610.33018"             # one paper: prints its row, the CSV is left alone
make report ARGS=arxiv                          # paper/ircdl/corpus-arxiv.tex: median and IQR of each metric
make validate                                   # RASH validity of the vendor papers and the corpus (xmllint)
python3 -I evaluation/corpus/fetch_arxiv.py --select [count] [from]   # pick a new corpus (rewrites data/corpus-arxiv.tsv): only on purpose
```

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
2. **Repos side by side** (the compiler links `../styles`, and the container mounts it):
   ```sh
   mkdir writeditor && cd writeditor
   git clone git@github.com:writeditor/compiler.git
   git clone git@github.com:writeditor/styles.git
   (cd styles && pnpm install && pnpm build)
   (cd compiler && git submodule update --init && pnpm install)
   ```
   Check out the same branch in both when the work spans them.
3. **Third-party LaTeX classes and samples**: not in git (copyright), required by the tests and the scorer. `make check-third-party` lists what is missing and points to each `SOURCE.txt`:
   - `styles/src/arxiv/class/PRIMEarxiv.sty`, `styles/src/arxiv/sample/`: PRIME AI arXiv template (`styles/src/arxiv/SOURCE.txt`)
   - `styles/src/ceur/class/`, `styles/src/ceur/sample/`, `compiler/data/classes/ceurart/`: CEUR-WS `CEURART.zip`
   - `styles/src/oup/class/`, `styles/src/oup/sample/`, `compiler/data/classes/oup/`: OUP authoring template
   - `compiler/test/chr-sample.html`: RASH of the Cambridge CHR sample

   Download sources are not all recorded, so the simplest way is to carry them from a machine that has them:
   ```sh
   # on the old machine, in the folder holding compiler/ and styles/
   tar czf writ-third-party.tgz styles/src/*/class styles/src/*/sample compiler/data/classes compiler/test/chr-sample.html
   # on the new one, same folder
   tar xzf writ-third-party.tgz
   ```
4. **Container** (LaTeX, Chromium, fonts; the scorer runs only in it): `cd compiler && make eval-build`
5. **Corpus**: `make corpus-fetch`, then `make corpus ARGS=arxiv`. Check `make test` passes too.
