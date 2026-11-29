"""html2rash: golden outputs written by the legacy TypeScript converter (eval/html2rash.ts) must come out byte for byte.
Fixtures: a failed arXiv build, a trimmed real paper, and two synthetic pages that reach the branches the corpus rarely does."""
import json
from pathlib import Path

import pytest

from evaluation.corpus.html2rash import html_to_rash

FIXTURES = Path(__file__).parent / "fixtures" / "html2rash"
PAGES = sorted(p for p in FIXTURES.glob("*.html") if not p.name.endswith(".rash.html"))


@pytest.mark.parametrize("page", PAGES, ids=[p.stem for p in PAGES])
def test_matches_typescript(page):
    want = json.loads(page.with_suffix(".json").read_text())
    merge = (lambda srcs, key: f"merged-{key}-{len(srcs)}.png") if want.pop("merge") else None
    r = html_to_rash(page.read_text(encoding="utf-8"), merge)
    assert r.rash == page.with_suffix(".rash.html").read_text(encoding="utf-8")
    got = {"refs": r.refs, "flags": r.flags, "missing": r.missing_citations, "stats": r.stats}
    assert json.dumps(got, indent=1, ensure_ascii=False) == json.dumps(want, indent=1, ensure_ascii=False)  # key order too

