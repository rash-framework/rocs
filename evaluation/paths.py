"""Where everything lives. The evaluation reads the compilers' outputs, never their code.

out/<style>/<role>/                 a style's official sample, one folder per engine (role = ref | ts | paged | rocs); screenshots in rulers/
out/corpus/<style>/<paper>/<role>/  the paper corpus, same roles
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CORPUS = DATA / "corpus"  # every evaluated paper, one folder each: rash.html, its images, meta.json (gitignored; make corpus-fetch)
CLASSES = DATA / "classes"  # third-party LaTeX classes not in the styles package (gitignored)
RESULTS = DATA / "results"  # tracked CSVs: the numbers the paper reports
OUT = ROOT / "out"  # scratch
STYLES = (ROOT / "node_modules/@writeditor/styles").resolve()  # the styles package: CSS, markup, classes, official samples
VENDOR = DATA / "rash"  # the 4 papers of upstream RASH, with their images (see SOURCE.txt)
GRAMMAR = ROOT / "libraries/rash.rng"
