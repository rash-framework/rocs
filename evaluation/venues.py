"""The styles the evaluation knows: every styles/venues/<id>/latex/venue.json, which says what to measure it against.

  { "sample": "sample/x.tex",          the official sample, relative to latex/ (required)
    "dirs":   ["class", "sample"],     folders LaTeX searches for the class and the .bib (default: none)
    "media":  "class/media",           where the sample's relative images are (default "media")
    "engine": "pdflatex",              pdflatex (default), xelatex or lualatex: how the class is compiled (latexmk)
    "fonts":  ["Libertinus Serif"],    families the reference PDF uses; the scorer warns when the container has none of them (fc-match)
    "tex": {                           how corpus/tex2rash.py reads the sample (all optional; the default is the plain article form of arxiv)
      "authors": "bracket",            "and" (default: \\author{A \\\\ aff \\And B}) or "bracket" (ceurart: \\author[1]{A}[email=..] + \\address[1]{..})
      "frontAfterBegin": true,         \\title, \\author... sit between \\begin{document} and \\maketitle
      "fields": { "year": "copyrightyear" },   \\command{..} -> <meta property="writ:<id>.year">, for the venue's export.xsl
      "metaCommands": { "received": 3 },        \\cmd[opt]{a}{b}.. -> <meta property="writ:<id>.cmd" content="opt|a|b">
      "frontCommands": ["title", ...] } }      commands taken out of the body (default: the ceurart set plus the fields)

The style id is also the compiler template name used for the LaTeX rows.
"""
import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .paths import STYLES

ENGINES = ("pdflatex", "xelatex", "lualatex")


@dataclass(frozen=True)
class Venue:
    id: str
    dir: Path
    sample: Path
    dirs: tuple[Path, ...] = ()
    media: Path | None = None
    engine: str = "pdflatex"
    fonts: tuple[str, ...] = ()
    tex: dict = field(default_factory=dict)

    @property
    def missing(self) -> bool:
        """The class and the sample are third-party and not in git."""
        return not self.sample.is_file()


def _load(manifest: Path) -> Venue:
    d, m = manifest.parent, json.loads(manifest.read_text())
    if m.get("engine", "pdflatex") not in ENGINES:
        raise ValueError(f'{manifest}: "engine" must be one of {", ".join(ENGINES)}')
    if not isinstance(m.get("sample"), str):
        raise ValueError(f'{manifest}: "sample" (the official .tex, relative to the style folder) is required')
    return Venue(id=d.parent.name, dir=d.parent, sample=d / m["sample"], dirs=tuple(d / x for x in m.get("dirs", [])), media=d / m.get("media", "media"),
                 engine=m.get("engine", "pdflatex"), fonts=tuple(m.get("fonts", [])), tex=m.get("tex", {}))


@cache
def venues() -> dict[str, Venue]:
    return {v.id: v for v in map(_load, sorted(STYLES.glob("venues/*/latex/venue.json")))}
