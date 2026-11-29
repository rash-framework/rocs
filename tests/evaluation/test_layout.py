"""The alignment metrics on hand-made word lists (no PDF needed)."""
from evaluation.metrics.layout import lev, line_diff
from evaluation.metrics.pdf import Word


def words(lines: list[list[str]]) -> list[Word]:
    return [Word(0, 0, 0, 0, t, eol=i == len(line) - 1) for line in lines for i, t in enumerate(line)]


REF = words([["documentclass", "parameter"], ["more", "text", "here"], ["last", "line"]])


def test_lev():
    assert lev("kitten", "sitting") == 3
    assert lev("a" * 500, "a" * 500 + "b" * 300) == 300  # the band widens past the first guess
    assert lev("", "abc") == 3


def test_letter_spaced_listing_equals_plain():
    assert line_diff(words([list("documentclassparameter"), ["more", "text", "here"], ["last", "line"]]), REF) == {"lines_matched": 1, "line_cer": 0}


def test_moved_line_costs_nothing():
    assert line_diff(words([["last", "line"], ["documentclass", "parameter"], ["more", "text", "here"]]), REF)["line_cer"] == 0


def test_missing_line_costs():
    assert line_diff(words([["documentclass", "parameter"], ["last", "line"]]), REF)["lines_matched"] < 1
