"""Same content, two PDFs: words and lines aligned by edit distance, then compared one by one (positions, sizes, line breaks, pages).

Lengths and letters are UTF-16 code units, as in the first (TypeScript) implementation, so the numbers in data/results/ stay comparable.
The dynamic programs keep its tie-breaking: each row is filled at once with a running minimum, which is exact because an insertion has a
constant cost (d[i][j] = min(base[j], d[i][j-1] + G) = min over t <= j of base[t] + (j - t) G).
"""
import difflib
import math
from collections import Counter

import numpy as np

from . import fixed
from .fingerprint import _half, _mode
from .pdf import Word

INF = 1 << 28


def _units(s: str) -> np.ndarray:
    return np.frombuffer(s.encode("utf-16-le"), np.uint16)


def _len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2


def _row(first: float, base: np.ndarray, step: float) -> np.ndarray:
    """[first, *x] with x[j] = min(base[j], x[j-1] + step)."""
    j = np.arange(len(base) + 1) * step
    return np.minimum.accumulate(np.concatenate(([first], base)) - j) + j


def lev(a: str, b: str) -> int:
    """Levenshtein distance, banded (Ukkonen): the band doubles until it holds the answer, so equal-ish texts cost O(n * distance)."""
    a, b = _units(a), _units(b)
    n, m = len(a), len(b)
    if not n or not m:
        return n + m
    k = max(32, abs(n - m))
    while True:
        prev, cur = np.full(m + 1, INF, np.int64), np.full(m + 1, INF, np.int64)
        prev[: min(m, k) + 1] = np.arange(min(m, k) + 1)
        for i in range(1, n + 1):
            lo, hi = max(0, i - k), min(m, i + k)
            cur[lo - 1 if lo else 0] = INF if lo else i
            j0 = max(1, lo)
            if j0 <= hi:
                base = np.minimum(prev[j0 : hi + 1] + 1, prev[j0 - 1 : hi] + (b[j0 - 1 : hi] != a[i - 1]))
                cur[j0 - 1 : hi + 1] = _row(cur[j0 - 1], base, 1)
            prev, cur = cur, prev
        if prev[m] <= k or k >= max(n, m):
            return int(prev[m])
        k *= 2


def _text_lines(ws: list[Word]) -> list[str]:
    """A line is the words up to the next line end; spaces dropped, so letter-spaced listings equal plain ones."""
    out, cur = [], ""
    for w in ws:
        cur += w.t
        if w.eol:
            out.append(cur)
            cur = ""
    return out + [cur] if cur else out


def _hist(lines: list[str]) -> np.ndarray:
    return np.array([np.bincount(_units(s) & 63, minlength=64) for s in lines], np.int64).reshape(len(lines), 64)


def line_diff(a: list[Word], r: list[Word]) -> dict:
    """Lines aligned by edit distance over the line sequences, then the leftovers paired in any order (cost of pairing two lines: how far
    their letter counts are, 0 to 1; a gap costs .5), so a moved line, a column read in another order or a missing block does not shift
    every line after it. lines_matched: share of reference lines that found a partner (cost < .4). line_cer: letters wrong over the
    reference's letters, inside matched lines, with unmatched reference lines wholly wrong and extra lines of ours as insertions."""
    A, R = _text_lines(a), _text_lines(r)
    la, lr = np.array([_len(s) for s in A], np.int64), np.array([_len(s) for s in R], np.int64)
    n, m, G, T = len(A), len(R), 0.5, 0.4
    ha, hr = _hist(A), _hist(R)
    cost = np.zeros((n, m), np.int64)
    for k in range(64):
        cost += np.abs(ha[:, k, None] - hr[None, :, k])
    den = la[:, None] + lr[None, :]
    cost = cost / np.where(den == 0, 1, den)
    d = np.zeros((n + 1, m + 1), np.float32)  # float32, as the first implementation: the traceback compares within 1e-4
    d[0] = np.arange(m + 1) * G
    for i in range(1, n + 1):
        prev = d[i - 1].astype(np.float64)
        base = np.minimum(prev[:-1] + cost[i - 1], prev[1:] + G).astype(np.float32).astype(np.float64)
        d[i] = _row(i * G, base, G)
    wrong = matched = 0
    ours, refs = np.zeros(n, bool), np.zeros(m, bool)
    i, j = n, m
    while i > 0 and j > 0:
        c = cost[i - 1, j - 1]
        if abs(float(d[i, j]) - (float(d[i - 1, j - 1]) + c)) < 1e-4:
            if c < T:
                matched += 1
                wrong += lev(A[i - 1], R[j - 1])
                ours[i - 1] = refs[j - 1] = True
            i, j = i - 1, j - 1
        elif abs(float(d[i, j]) - (float(d[i - 1, j]) + G)) < 1e-4:
            i -= 1
        else:
            j -= 1
    for j in np.flatnonzero(~refs):  # lines the ordered alignment dropped may only have moved (another column order, a float)
        col = np.where(ours, np.inf, cost[:, j]) if n else np.array([np.inf])
        best = int(np.argmin(col))
        if col[best] < T:
            matched += 1
            wrong += lev(A[best], R[j])
            ours[best] = refs[j] = True
    wrong += int(lr[~refs].sum() + la[~ours].sum())
    return {"lines_matched": fixed(matched / (m or 1), 3), "line_cer": fixed(wrong / (int(lr.sum()) or 1), 3)}


def flow_cer(a: list[str], r: list[str], k: int = 8, share: float = 0.8) -> tuple[int, int]:
    """Letter edits with floats allowed to move: a block of >= k words dropped in one place and added in another, sharing >= `share` of
    its words in any order (a table read row- vs column-wise), counts as moved; only its word difference is charged.
    Returns (letters wrong, letters moved), both in reference letters."""
    ops = difflib.SequenceMatcher(None, r, a, autojunk=False).get_opcodes()
    gone = [(i1, i2) for t, i1, i2, _, _ in ops if t in ("delete", "replace") and i2 - i1 >= k]
    new = [(j1, j2) for t, _, _, j1, j2 in ops if t in ("insert", "replace") and j2 - j1 >= k]
    keep_r, keep_a, moved, wrong = [True] * len(r), [True] * len(a), 0, 0
    for i1, i2 in gone:
        bag = Counter(r[i1:i2])
        best = max(new, key=lambda s: sum((Counter(a[s[0] : s[1]]) & bag).values()), default=None)
        if best is None:
            continue
        other = Counter(a[best[0] : best[1]])
        if sum((other & bag).values()) < share * max(i2 - i1, best[1] - best[0]):
            continue
        new.remove(best)
        keep_r[i1:i2], keep_a[best[0] : best[1]] = [False] * (i2 - i1), [False] * (best[1] - best[0])
        moved += sum(_len(w) for w in r[i1:i2])
        wrong += sum(_len(w) for w in ((bag - other) + (other - bag)).elements())
    rest = lambda ws, keep: "".join(w for w, x in zip(ws, keep) if x)
    return wrong + lev(rest(a, keep_a), rest(r, keep_r)), moved


def _q(xs: list[float], p: float) -> float:
    return sorted(xs)[min(len(xs) - 1, math.floor(len(xs) * p))] if xs else math.nan


def _f(x: float) -> float:
    return fixed(x, 2 if x < 10 else 1)


def layout_diff(a: list[Word], r: list[Word]) -> dict:
    """Words aligned by edit distance over the word sequences, then compared one by one.
    wer: edits / reference words. line_end_recall: of the reference's line ends on aligned words, the share that also end a line here.
    page_agree: aligned words on the same page. dx/dy: |displacement| (pt) of aligned words on the same page, median and 95th percentile."""
    ids: dict[str, int] = {}
    ta = np.array([ids.setdefault(w.t, len(ids)) for w in a], np.int64)
    tr = np.array([ids.setdefault(w.t, len(ids)) for w in r], np.int64)
    n, m = len(a), len(r)
    d = np.zeros((n + 1, m + 1), np.uint16)  # as the first implementation: reference texts stay well below 65535 words
    d[0] = np.arange(m + 1)
    for i in range(1, n + 1):
        prev = d[i - 1].astype(np.int64)
        d[i] = _row(i, np.minimum(prev[1:] + 1, prev[:-1] + (tr != ta[i - 1])), 1)
    pairs = []
    i, j = n, m
    while i > 0 or j > 0:
        if i and j and d[i, j] == int(d[i - 1, j - 1]) + (a[i - 1].t != r[j - 1].t):
            if a[i - 1].t == r[j - 1].t:
                pairs.append((a[i - 1], r[j - 1]))
            i, j = i - 1, j - 1
        elif i and d[i, j] == int(d[i - 1, j]) + 1:
            i -= 1
        else:
            j -= 1
    same = [(x, y) for x, y in pairs if x.page == y.page]
    ends = [(x, y) for x, y in pairs if y.eol]
    dx, dy = [abs(x.x0 - y.x0) for x, y in same], [abs(x.y0 - y.y0) for x, y in same]
    # box height depends on the font's ascent/descent, so compare relative to each PDF's body height
    ma, mr = _mode([_half(x.h) for x in a]), _mode([_half(x.h) for x in r])
    size_ok = sum(abs(x.h / ma - y.h / mr) <= 0.05 for x, y in same)
    ious = [_iou(_box(a, p), _box(r, p)) for p in range(max(a[-1].page if a else -1, r[-1].page if r else -1) + 1)]
    n_letters, flow = sum(_len(x.t) for x in r) or 1, flow_cer([x.t for x in a], [x.t for x in r])
    return {
        "size_agree": _f(size_ok / len(same) * 100) / 100 if same else math.nan,
        "text_box_iou": _f(sum(ious) / len(ious) * 100) / 100 if ious else math.nan,
        # cer: letters only, no word boundaries: unaffected by letter-spaced listings
        "cer": fixed(lev("".join(x.t for x in a), "".join(x.t for x in r)) / (sum(_len(x.t) for x in r) or 1), 3),
        # cer_flow: cer with whole floats free to move; moved: the letters that did, so placement still shows
        "cer_flow": fixed(flow[0] / n_letters, 3),
        "moved": fixed(flow[1] / n_letters, 3),
        **line_diff(a, r),
        "wer": _f(int(d[n, m]) / m * 100) / 100 if m else math.nan,
        "line_end_recall": _f(sum(x.eol for x, _ in ends) / len(ends) * 100) / 100 if ends else math.nan,
        "page_agree": _f(len(same) / len(pairs) * 100) / 100 if pairs else math.nan,
        "dx_med": _f(_q(dx, 0.5)),
        "dx_p95": _f(_q(dx, 0.95)),
        "dy_med": _f(_q(dy, 0.5)),
        "dy_p95": _f(_q(dy, 0.95)),
        "words": [n, m],
    }


def _box(ws: list[Word], page: int) -> tuple[float, float, float, float] | None:
    v = [w for w in ws if w.page == page]
    return (min(w.x0 for w in v), min(w.y0 for w in v), max(w.x1 for w in v), max(w.y1 for w in v)) if v else None


def _iou(u, v) -> float:
    if not u or not v:
        return 0
    i = max(0, min(u[2], v[2]) - max(u[0], v[0])) * max(0, min(u[3], v[3]) - max(u[1], v[1]))
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    return i / (area(u) + area(v) - i)
