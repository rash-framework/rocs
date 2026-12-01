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


def test_moved_float_read_in_another_order_is_not_charged_twice():
    from evaluation.metrics.layout import flow_cer
    body, table = [f"w{i}" for i in range(30)], [f"cell{i}" for i in range(10)]
    ref, ours = body[:10] + table + body[10:], body[:25] + table[::-1] + body[25:]
    wrong, moved = flow_cer(ours, ref)
    assert wrong == 0 and moved == sum(len(w) for w in table)
    assert flow_cer(body[:10] + body[11:], body) == (len("w10"), 0)  # a dropped word is still an edit
