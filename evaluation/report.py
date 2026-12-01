"""What the runs leave for people: the metrics block of each style's README, and the tables of the IRCDL paper (paper/ircdl/)."""
import csv
import datetime
import json
import math
import os
import re
import statistics

from .metrics import js
from .paths import OUT, RESULTS, ROOT
from .venues import Venue

ROLES = {"ref": "reference (official class)", "ts": "LaTeX (our compiler)", "paged": "PDF (paged)"}
MARKERS = re.compile(r"<!-- metrics:start -->[\s\S]*<!-- metrics:end -->")
LAYOUT = ("wer", "cer", "line_cer", "lines_matched", "line_end_recall", "page_agree", "dy_p95")


def _cell(x: object) -> str:
    return "-" if x is None else js(x)  # None: a NaN, which JSON keeps as null


def readme(v: Venue, rows: list[list[str]]) -> None:
    """Rewrite the block between the markers in styles/venues/<id>/README.md: what was compared with what, and the values."""
    sample = os.path.relpath(v.sample, ROOT)
    lines = [
        "| Output | Compiles | Pages | Undefined refs | Formulas | Style score | Failed checks | Pixel diff by page | Word error rate | Character error rate | Line CER | Lines matched | Line ends kept | Same page | dy p95 (pt) | SSIM | Same font size | Text box IoU | Fonts missing / embedded |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for role, label in ROLES.items():
        for _, t, c, ok, pages, undef, score, *_ in (r for r in rows if r[1] == v.id and r[2] == role and r[0] == sample):
            rep = _report(v, role)
            failed = (", ".join(k for k, ok_ in rep["checks"].items() if not ok_) or "none") if rep else "-"
            if rep and rep.get("layout"):
                L = rep["layout"]
                layout = " | ".join([*(_cell(L[k]) for k in LAYOUT), _cell(rep["ssim"]), _cell(L["size_agree"]), _cell(L["text_box_iou"])])
            else:
                layout = " | ".join(["-"] * 10)
            fonts = f"{', '.join(rep['fonts']['missing']) or 'none'} / {'yes' if rep['fonts']['embedded'] else 'no'}" if rep and rep.get("fonts") else "-"
            pixels = " / ".join(rep["pixel_diff_by_page"]) if rep else "-"
            lines.append(f"| {label} | {ok} | {pages or '-'} | {undef or '-'} | {_cell(rep.get('formulas')) if rep else '-'} | {score or '-'} | {failed} | {pixels} | {layout} | {fonts} |")
    block = f"""<!-- metrics:start -->
## Compilation check

Sample: `{os.path.relpath(v.sample, v.dir)}`, converted to RASH, compiled by each output and compared with the reference PDF. Last run {datetime.date.today().isoformat()} (`make eval ARGS={v.id}`).

{chr(10).join(lines)}

Formulas: math that reaches the output (in the .tex LaTeX compiled, or rendered by KaTeX in the printed page). Style score: share of the checks (page size, fonts, margins, leading, header/footer, title) that match the reference. Pixel diff: share of pixels that differ on each page (0 = identical). Word error rate: edit distance between the word sequences (letters only: digits, bullets and symbols are ignored) of the PDF and the reference, over the reference words. Character error rate: the same on the letter stream without word boundaries. Line CER: lines aligned first, then letters wrong inside matched lines (unmatched lines wholly wrong); Lines matched: reference lines that found a partner. Line ends kept: share of the reference's line breaks (on aligned words) that fall at the same word. Same page: aligned words on the same page. dy p95: 95th percentile vertical displacement of aligned words. SSIM: mean over pages at 50 dpi. Same font size: aligned words whose box height, relative to the body height, is within 5%. Text box IoU: overlap of the page's text area, mean over pages. All measured, never edited by hand.
<!-- metrics:end -->"""
    f = v.dir / "README.md"
    old = f.read_text() if f.is_file() else f"# {v.id}\n\n"
    f.write_text(MARKERS.sub(lambda _: block, old, count=1) if MARKERS.search(old) else old.rstrip() + "\n\n" + block + "\n")


def _report(v: Venue, role: str) -> dict | None:
    f = OUT / v.id / role / f"{v.sample.stem}.{v.id}.{role}.report.json"
    return json.loads(f.read_text()) if f.is_file() else None


# ---- the paper -------------------------------------------------------------------------------------------------------------------------

TABLE = [("wer", "Word error rate"), ("cer", "Character error rate"), ("cer_flow", "CER, floats free to move"), ("moved", "Letters in moved floats"), ("line_cer", "Line CER"), ("lines_matched", "Lines matched"),
         ("line_end_recall", "Line ends kept"), ("page_agree", "Same page"), ("dy_p95", "dy p95 (pt)"), ("ssim", "SSIM"),
         ("size_agree", "Same font size"), ("text_box_iou", "Text box IoU"), ("paged_word_recall", "Word recall (paged)")]


def ircdl(style: str) -> str:
    """paper/ircdl/corpus-<style>.tex: median and interquartile range of each metric over the papers where both routes built."""
    rows = list(csv.DictReader((RESULTS / f"corpus-results-{style}.csv").open()))
    built = [r for r in rows if r["ts_ok"] == "true" and r["paged_ok"] == "true"]
    body = []
    for key, label in TABLE:
        xs = [float(r[key]) for r in built if r[key] not in ("", "NaN") and not math.isnan(float(r[key]))]
        if len(xs) >= 2:
            q1, med, q3 = statistics.quantiles(xs, n=4)
            body.append(f"{label} & {med:.3f} & {q1:.3f}--{q3:.3f} \\\\")
    tex = "\n".join([
        f"% generated by `python3 -m evaluation report {style}` from data/results/corpus-results-{style}.csv; do not edit",
        "\\begin{tabular}{lrr}", "\\toprule", "Metric & Median & IQR \\\\", "\\midrule", *body, "\\bottomrule", "\\end{tabular}",
        f"% {len(built)} of {len(rows)} papers built by both routes", "",
    ])
    out = ROOT / "paper/ircdl" / f"corpus-{style}.tex"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(tex)
    return str(out)
