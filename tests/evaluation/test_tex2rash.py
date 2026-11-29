"""tex2rash.py writes what the legacy eval/tex2rash.ts wrote: the goldens in fixtures/tex2rash/ are its output, byte for byte.

<case>.tex runs as style <case> with the "tex" block from cases.json (the venue.json options); arxiv is the official sample.
"""

import json
import shutil
from pathlib import Path

import pytest

from evaluation import paths
from evaluation.corpus import tex2rash
from evaluation.venues import Venue, venues

F = Path(__file__).parent / "fixtures" / "tex2rash"
CASES = json.loads((F / "cases.json").read_text())

pytestmark = pytest.mark.skipif(not shutil.which("kpsewhich"), reason="\\lipsum needs kpsewhich (TeX Live)")


@pytest.fixture(autouse=True)
def no_reference_build(monkeypatch):
    monkeypatch.setattr(paths, "OUT", F / "out")  # the .bbl fixture, never a real reference build


@pytest.mark.parametrize("case", sorted(CASES))
def test_synthetic(case, monkeypatch):
    v = Venue(id=case, dir=F, sample=F / f"{case}.tex", tex=CASES[case])
    monkeypatch.setattr(tex2rash, "venues", lambda: {case: v})
    assert tex2rash.tex_to_rash(str(v.sample), case) == (F / f"{case}.html").read_text(encoding="utf8")


def test_arxiv_sample():
    v = venues().get("arxiv")
    if not v or v.missing:
        pytest.skip("the arxiv sample is not installed")
    assert tex2rash.tex_to_rash(str(v.sample), "arxiv") == (F / "arxiv.html").read_text(encoding="utf8")
