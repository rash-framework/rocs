"""Page images compared pixel by pixel. The text of a paper and of its reference may differ, so these are layout signals only."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from . import fixed, fixed_str


def _common(a: list[np.ndarray], r: list[np.ndarray]):
    """Page pairs on their common area; None for a missing page or sizes more than a (rounding) pixel apart."""
    for i, p in enumerate(r):
        o = a[i] if i < len(a) else None
        if o is None or abs(o.shape[0] - p.shape[0]) > 1 or abs(o.shape[1] - p.shape[1]) > 1:
            yield None
        else:
            h, w = min(o.shape[0], p.shape[0]), min(o.shape[1], p.shape[1])
            yield o[:h, :w].astype(np.int64), p[:h, :w].astype(np.int64)


def pixel_diffs(a: list[np.ndarray], r: list[np.ndarray]) -> list[str]:
    """Share of pixels that differ by more than 64 of 255, per reference page; blank when a page is missing or its size differs."""
    return ["" if pair is None else fixed_str(float(np.mean(np.abs(pair[0] - pair[1]) > 64)), 4) for pair in _common(a, r)]


def ssims(a: list[np.ndarray], r: list[np.ndarray]) -> list[float]:
    """Mean SSIM per page (8x8 blocks, stride 4, on the 50 dpi grey pages); 0 for a missing page or a different page size.
    Shifts of 1 px (1.4 pt) already lower it, so read it with dx/dy."""
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    out = []
    for pair in _common(a, r):
        if pair is None:
            out.append(0)
            continue
        o, p = pair
        block = lambda x: sliding_window_view(x, (8, 8))[::4, ::4].sum(axis=(2, 3)).ravel()  # integer sums: exact
        ma, mb = block(o) / 64, block(p) / 64
        va, vb, cv = block(o * o) / 64 - ma * ma, block(p * p) / 64 - mb * mb, block(o * p) / 64 - ma * mb
        s = ((2 * ma * mb + c1) * (2 * cv + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2))
        out.append(fixed(float(np.cumsum(s)[-1]) / s.size, 3) if s.size else float("nan"))  # cumsum: summed in order, as the first implementation
    return out
