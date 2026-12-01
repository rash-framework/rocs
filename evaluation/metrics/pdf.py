"""What poppler reads out of a PDF: page count, words with their boxes, every page as grey pixels."""
import html
import re
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np


def run(*cmd: str | Path) -> str:
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, encoding="utf-8", errors="replace").stdout


def pages(pdf: Path) -> int:
    return int(re.search(r"Pages:\s+(\d+)", run("pdfinfo", pdf))[1])


@dataclass(slots=True)
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    t: str
    page: int = 0
    eol: bool = False  # the last word of its line

    @property
    def h(self) -> float:
        return self.y1 - self.y0


class Page(NamedTuple):
    H: float
    words: list[Word]


_HEIGHT = re.compile(r'height="([\d.]+)"')
_WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)<')


def read_pages(pdf: Path) -> list[Page]:
    """pdftotext -bbox, as is: the word text keeps its XML entities (&amp;), as the first implementation did."""
    return [
        Page(float(_HEIGHT.search(p)[1]), [Word(float(a), float(b), float(c), float(d), t) for a, b, c, d, t in _WORD.findall(p)])
        for p in run("pdftotext", "-bbox", pdf, "-").split("<page ")[1:]
    ]


def letters(s: str) -> str:
    """Letters only, NFKC, lower case: list bullets, footnote digits, math symbols and punctuation extract differently in LaTeX and
    Chromium PDFs without looking different."""
    return "".join(c for c in unicodedata.normalize("NFKC", s).lower() if unicodedata.category(c)[0] == "L")


def read_words(pdf: Path) -> list[Word]:
    """Words (letters only) in extraction order, with their page and whether each ends a line: the next word's middle is outside this word's
    height, or it starts left of this word. Not top-to-top or end-to-start: TeX's raised A in LaTeX, its kerning and Courier's taller boxes made false line ends."""
    ws = []
    for i, page in enumerate(read_pages(pdf)):
        for w in page.words:
            w.page, w.t = i, letters(html.unescape(w.t))  # else &apos; leaves "apos" in the word
            if w.t:
                ws.append(w)
    for w, nxt in zip(ws, ws[1:] + [None]):
        w.eol = nxt is None or nxt.page != w.page or not w.y0 <= (nxt.y0 + nxt.y1) / 2 <= w.y1 or nxt.x0 < w.x0
    return ws


def pages_px(pdf: Path) -> list[np.ndarray]:
    """Every page as 8-bit grey at 50 dpi, shape (height, width)."""
    with tempfile.TemporaryDirectory() as d:
        run("pdftoppm", "-gray", "-r", "50", pdf, f"{d}/p")
        return [_pgm(f.read_bytes()) for f in sorted(Path(d).glob("p-*.pgm"))]


def _pgm(b: bytes) -> np.ndarray:
    w, h = map(int, re.match(rb"P5\s+(\d+)\s+(\d+)\s+255\s", b[:40]).groups())
    return np.frombuffer(b[len(b) - w * h :], np.uint8).reshape(h, w)
