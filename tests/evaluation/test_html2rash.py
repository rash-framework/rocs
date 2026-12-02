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



def test_author_table():
    """\\author{\\begin{tabular}}: names in a row, e-mails under them, a full-width affiliation shared by all."""
    td = lambda t, c="": f'<span class="ltx_td{c}">{t}</span>'
    tr = lambda *cells: f'<span class="ltx_tr">{"".join(cells)}</span>'
    page = ('<article class="ltx_document"><h1 class="ltx_title ltx_title_document">T</h1><div class="ltx_authors"><span class="ltx_creator ltx_role_author">'
            '<span class="ltx_personname"><span class="ltx_tabular">' + tr(td("A B"), td("C D")) + tr(td("a@x.org"), td("c@x.org"))
            + tr(td("Dept", " ltx_colspan ltx_colspan_2")) + '</span></span></span></div><section class="ltx_section"><h2 class="ltx_title">S</h2><p class="ltx_p">x</p></section></article>')
    rash = html_to_rash(page, None).rash
    for m in ['about="#author_1" name="dc.creator" content="A B"', 'about="#author_2" property="schema:email" content="c@x.org"',
              'about="#author_2" property="schema:affiliation" href="#aff_1"', 'about="#aff_1" typeof="schema:Organization" property="schema:name" content="Dept"']:
        assert m in rash
