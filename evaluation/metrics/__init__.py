"""The measures on the final PDFs. Every number is computed the way the paper defines it, with JavaScript's rounding (the first
implementation was TypeScript and data/results/ holds its numbers): `fixed` is Number.prototype.toFixed, `js` is String(number)."""
import math
from decimal import ROUND_HALF_UP, Decimal


def fixed_str(x: float, digits: int) -> str:
    """x.toFixed(digits): the exact binary value, ties away from zero (Python's format rounds ties to even)."""
    if math.isnan(x):
        return "NaN"
    return str(Decimal(x).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


def fixed(x: float, digits: int) -> float:
    """+x.toFixed(digits)"""
    return float(fixed_str(x, digits))


def js(x: object) -> str:
    """String(x) for the CSV: 1 not 1.0, true not True, NaN."""
    if isinstance(x, bool):
        return str(x).lower()
    if isinstance(x, float):
        if math.isnan(x):
            return "NaN"
        if math.isinf(x):
            return "Infinity" if x > 0 else "-Infinity"
        return str(int(x)) if x.is_integer() else repr(x)  # shortcut: repr writes 1e-07 where JS writes 1e-7; no metric gets that small
    return str(x)


def jsonable(x: object) -> object:
    """JSON.stringify writes NaN and Infinity as null."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    return x
