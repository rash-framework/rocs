# Next steps: rocs as the one compiler

Done: `import-compiler` fast-forwarded into `master` (a7950f6, local, not pushed). Tests: 39 pass, 2 fail on missing third-party files (`tests/chr-sample.html`, the OUP `.cls`).

Also done (uncommitted): `vendor/rash` submodule removed (its 4 papers copied to `data/rash/`, grammar from `libraries/rash.rng`); `renderer/` → `engine/src/pdf.ts`, one CLI `engine/cli.ts` (latex, `pdf`, `markup`); `html/` + `static/` → `web/`; `evaluation/tests/` → `tests/evaluation/`; `container/Containerfile` → `Containerfile` (no system Saxon); `rrh.py`, `wl.py` dropped from the web front; `docs/compiler.md` merged into the README.

Rule: ROCS is Python and runs without node (`convert` defaults to the XSLT, `styles` skips ts when node is missing, `../styles` is found without `node_modules`). `engine/` is the attached TypeScript part: what Writ runs online and what `evaluation/` measures (LaTeX vs the style's CSS in Paged.js, the WYSIWYG proof). Python never reimplements it.

## Target division

```
front ends   rocs/__main__.py (CLI), rocs/web.py (HTTP): parse input, call core, format output
core         rocs/engines.py: Engine interface, ENGINES list, pick(); rocs/check.py: RelaxNG validation
engines      Ts (latex, node engine/cli.ts) · Xslt (latex, Saxon) · Paged (pdf, node engine/cli.ts pdf) · Jar (rash, odt2rash/docx2rash)
venue data   ../styles/venues/<id>/{style.css, latex/{export.xsl | rocs.xsl, class/}}; libraries/include/ the XSLT body every rocs.xsl shares
```

Rule: front ends never name an engine; engines never parse arguments.

```python
class Engine(ABC):
    name: str   # "ts", "xslt", "paged", "jar"
    to: str     # "latex" | "pdf" | "rash"
    def styles(self) -> list[str]: ...                                   # found from files, no registry
    def run(self, src: Path, out: Path, style: str | None) -> Path: ...  # writes everything into out, returns the main file

ENGINES = [Ts(), Xslt(), Paged(), Jar()]
def pick(to, style=None, engine=None) -> Engine: ...                     # first match, else UnknownTemplateError
```

CLI:

```
rocs convert paper.html --to latex|pdf [--style ceur] [--engine ts|xslt|paged] -o out/
rocs import  paper.docx -o out/      # convert --to rash, engine by suffix
rocs check   paper.html
rocs styles  [--json]                # {engine: {to, styles}} from ENGINES
rocs serve   [port]
```

The style picks the engine; `--engine` only matters when two engines have the same style (the tester's comparisons).
A new engine (Pandoc docx, latexmk pdf, JATS, the TS importers) is one class plus one line in `ENGINES`.

## Steps

1. ~~Merge `import-compiler` into `master`.~~ Push when ready: `git push origin master` (makes the compiler public under rash-framework).
2. **Engine interface.** Replace `Compiler.latex(html, template) -> str` with `Engine.run(src, out, style) -> Path`. Keep a `latex(html, engine, style)` helper so `tests/conftest.py` and `evaluation/engines.py` keep working. Add one test parametrized over `ENGINES` (styles() non-empty, `run` on `tests/sample.html` writes a file).
3. **Thin CLI.** Move the class-file copy (`convert`, `if a.engine == "rocs"`), the PDF call (`pdf`) and the jars (`import_`) out of `__main__.py` into `Xslt`, `Paged`, `Jar`.
4. **Thin web front.** Delete `__create_tex`, `__convert_from_odt`, `__convert_from_docx` in `web.py`; call `pick(...).run(...)` and zip the out dir. Replace every `call(..., shell=True)` with argument lists: the uploaded file name reaches the shell today (command injection, on master and the old branch).
5. ~~**One XSLT contract per file name.**~~ Done: each venue keeps only its own `latex/rocs.xsl` in styles; the shared body templates are in `libraries/include/` and `engines.stylesheet()` joins them at run time; `libraries/` copies and `update-rocs-libraries.sh` deleted. In `../styles`, rename the 2016 full-document stylesheets `src/{springer-lncs,acm-icps,acm-journal-large,peerj}/export.xsl` to `rocs.xsl`; `export.xsl` stays the head-only contract run by `engine/src/venue.ts`. Point `Xslt` (and the `CLASSES` copy) at `styles/venues/<id>/`, delete the identical copies in `libraries/`. Fixes `rash2tex --template springer-lncs` crashing (`Failed to parse URL from include/container.xsl`) while `--list` advertises it.

## After the steps: switch Writ to rocs

- `writ/apps/server/package.json`, `writ/apps/web/package.json`: `@writeditor/compiler` -> `link:../../../rocs` (rename the rocs package or the import in `apps/server/src/tools.ts:8`; web never imports it, drop it there).
- `writ` and `writ-community` `.github/workflows/branch.yml`: clone `rocs` instead of `compiler`.
- `writ-community/Containerfile`, `compose.yaml`: build context `rocs`, `COPY engine/src` instead of `compiler/src`.
- Docs: `writ/CLAUDE.md`, `writ-community` AGENTS/CONTRIBUTING/README, paths in `docs/PLAN.md` (`compiler/src` -> `engine/src`).
- Move from `../compiler`: `docs/logs/{ceur,oup}.md`, `integrations/writ/import_to_writ.ts`; then archive `writeditor/compiler`.

## Open decisions

- **Import in rocs.** Writ's real importers live in `writ/apps/server/src/` (`docx.ts`, `tex.ts`, `texparse.ts`, `texfiles.ts`, ~600 lines, deps: `@writeditor/rash`, `linkedom`, `mammoth`). Moving them to `engine/src/import/` makes rocs do all import; it moves that code from EUPL to ISC. `HttpError` stays in the server.
- **One LaTeX reader.** `evaluation/corpus/tex2rash.py` (tester only) and Writ's `tex.ts` both read LaTeX; keep one.
- **xslt-processor (LGPL)** still runs in-process in the Writ server through `exportLaTeX`. Only the Saxon venues need Java, so only they need the rocs container over HTTP.
- **arxiv preamble** is in `engine/src/latex.ts`, its class in `styles`; moving it to `styles/venues/arxiv/latex/export.xsl` would make styles the only venue list. Frozen by `docs/PLAN.md` until a failing row asks for it.
