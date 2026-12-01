"""Style fingerprint of a PDF and its comparison with the reference PDF of the same style.

Text differs between a paper and the official sample, so this compares layout (page, fonts, margins, sizes, header/footer, title), not words.
"""
import math
import re
from collections import Counter
from pathlib import Path

from . import fixed
from .pdf import Page, Word, read_pages, run


def _half(x: float) -> float:
    """Math.round(x * 2) / 2: to the half point, ties up."""
    return math.floor(x * 2 + 0.5) / 2


def _mode(xs: list[float]) -> float:
    return Counter(xs).most_common(1)[0][0] if xs else 0  # ties: the first seen, as in a JS Map


def leading(pages: list[Page]) -> float:
    """Median distance between consecutive text lines (pt): the line spacing, independent of the font."""
    d = []
    for p in pages:
        ys = sorted({_half(w.y0) for w in p.words if 0.07 * p.H < w.y0 < 0.93 * p.H})
        d += [b - a for a, b in zip(ys, ys[1:]) if 8 < b - a < 20]
    return sorted(d)[len(d) >> 1] if d else 0


def _norm(ws: list[Word]) -> str:
    return re.sub(r"[0-9]+", "#", " ".join(w.t for w in ws))


_TIMES = re.compile(r"^(NimbusRomNo9L|NimbusRoman|LiberationSerif|TimesNewRoman.*)$")
_TT = re.compile(r"^(SFTT\d+|CMTT\d+|LMMono\w*)$")  # Computer Modern Typewriter: EC (cm-super), OT1, and Latin Modern's copy


def font_names(pdf: Path) -> list[str]:
    """Font families. The container's poppler (22.12) prints Chromium's Type 3 fonts as [none], so the /FontName entries in the file are
    read too. Nimbus Roman No9 L (LaTeX), Nimbus Roman and Liberation Serif are metric-compatible Times clones, compared as one family; so are the Computer Modern Typewriter fonts."""
    listed = [re.split(r"\s+", line)[0] for line in run("pdffonts", pdf).split("\n")[2:]]
    named = re.findall(r"/FontName\s*/([^\s/>\]]+)", pdf.read_bytes().decode("latin1"))
    clean = lambda f: _TT.sub("Typewriter", _TIMES.sub("Times", re.sub(r"-.*", "", re.sub(r"^[A-Z]{6}\+", "", f))))
    return sorted({clean(f) for f in listed + named if f and f != "[none]"})


def fingerprint(pdf: Path) -> dict:
    size = re.search(r"Page size:\s*([\d.]+ x [\d.]+)", run("pdfinfo", pdf))[1]
    pages = read_pages(pdf)
    inner = pages[1:] if len(pages) > 1 else pages  # page 1 carries the title block, so layout comes from the others
    body = [w for p in inner for w in p.words if w.y0 > 0.07 * p.H and w.y1 < 0.93 * p.H]
    last, first = pages[-1], pages[0]
    head = [w for w in first.words if w.y0 < 0.4 * first.H]
    tallest = max(w.h for w in head)
    tall = min((w for w in head if w.h >= 0.98 * tallest), key=lambda w: w.y0)  # the first of the tallest words: the title's first line
    line = [w for w in first.words if abs(w.y0 - tall.y0) < 1]
    return {
        "size": size,
        "fonts": font_names(pdf),
        "left": min((w.x0 for w in body), default=math.inf),
        # the justified edge: an overfull line or a long URL sticks out and says nothing about the margin
        "right": _mode([_half(w.x1) for w in body if w.x1 > 0.75 * float(size.split(" ")[0])]),
        "body_size": _mode([_half(w.h) for w in body]),  # word-box height: depends on the font, so only the title/body ratio is compared
        "leading": leading(inner),
        "header": _norm([w for w in last.words if w.y0 <= 0.07 * last.H]),
        "footer": _norm([w for w in last.words if w.y1 >= 0.93 * last.H]),
        # first title line: its width tracks the font size, its centre the position; a word box's height does not (Libertinus Sans boxes
        # differ between LaTeX and Chromium)
        "title": {"width": fixed(max(w.x1 for w in line) - min(w.x0 for w in line), 1), "y": fixed((tall.y0 + tall.y1) / 2, 1)},
    }


def _real(font: str) -> bool:
    return not re.match(r"CM|\[", font)  # math fonts only appear if a paper has the symbols


def font_diff(pdf: Path, a: dict, r: dict) -> dict:
    """Fonts (a = ours, r = reference): families the reference has and we lack, families we add, and whether every font is embedded."""
    lines = [line for line in run("pdffonts", pdf).split("\n")[2:] if line]
    return {
        "embedded": all(re.search(r"\s+yes\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", line) for line in lines),
        "missing": [f for f in r["fonts"] if _real(f) and f not in a["fonts"]],
        "extra": [f for f in a["fonts"] if _real(f) and f not in r["fonts"]],
    }


def compare(a: dict, r: dict) -> tuple[dict[str, bool], float]:
    """Booleans with fixed tolerances (never loosen to pass a row): page size 1 pt (Chromium rounds the page to whole CSS px), margins 2 pt,
    leading 0.5 pt, title width 2% and 5 pt centre. The score is the share of checks that pass."""
    checks = {
        "page_size": all(abs(float(x) - float(y)) <= 1 for x, y in zip(a["size"].split(" x "), r["size"].split(" x "))),
        "fonts": all(f in a["fonts"] for f in r["fonts"] if _real(f)),
        "margins": abs(a["left"] - r["left"]) <= 2 and abs(a["right"] - r["right"]) <= 2,
        "leading": abs(a["leading"] - r["leading"]) <= 0.5,
        "header_footer": a["header"] == r["header"] and a["footer"] == r["footer"],
        "title": abs(a["title"]["width"] / r["title"]["width"] - 1) <= 0.02 and abs(a["title"]["y"] - r["title"]["y"]) <= 5,
    }
    return checks, sum(checks.values()) / len(checks)
