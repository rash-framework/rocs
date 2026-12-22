"""The two evaluation runs. Each builds papers with the engines, measures the PDFs and writes one CSV row per build.

sample  a style's official sample, converted to RASH (corpus/tex2rash.py), through every engine, each compared with the reference PDF
        compiled by the official class; plus the RASH papers of data/rash and tests through every template (do they compile?).
        Writes data/results/results.csv (full run only) and the metrics block of each measured style's README.
corpus  the paper corpus (the ids in data/corpus-eval.txt, each a folder data/corpus/<id>/) through one style, ts and paged, paged measured against ts: no official PDF exists for
        these papers, so ts stands for "what LaTeX makes of the same RASH". Writes data/results/corpus-results-<style>.csv (full run only).
"""
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import NamedTuple

from . import report
from rocs.engines import COMPILERS, Rocs

from .corpus.tex2rash import tex_to_rash
from .engines import ENGINES, Build, Job
from .metrics import fixed, fixed_str, js, jsonable
from .metrics.fingerprint import compare, fingerprint, font_diff
from .metrics.layout import layout_diff
from .metrics.pdf import letters, pages_px, read_words
from .metrics.pixels import pixel_diffs, ssims
from .paths import CLASSES, CORPUS, DATA, OUT, RESULTS, ROOT, STYLES, VENDOR
from .venues import Venue, venues

SAMPLE_COLUMNS = "paper,template,compiler,compiles,pages,undefined_refs,style_score,pixel_diff,wer,cer,line_cer,lines_matched,line_end_recall,page_agree,dy_p95,ssim,size_agree,text_box_iou"
CORPUS_COLUMNS = "paper,style,ts_ok,paged_ok,ts_pages,paged_pages,wer,cer,cer_flow,moved,line_cer,lines_matched,line_end_recall,page_agree,dx_med,dy_med,dy_p95,ssim,pixel_diff_p1,size_agree,text_box_iou,fonts_missing,ts_word_recall,paged_word_recall"


class Measured(NamedTuple):
    fp: dict
    px: list
    ws: list


def measure(pdf: Path) -> Measured:
    return Measured(fingerprint(pdf), pages_px(pdf), read_words(pdf))


def versus(pdf: Path, a: Measured, r: Measured) -> dict:
    """Everything that compares a PDF (a) with its reference (r)."""
    checks, score = compare(a.fp, r.fp)
    ss = ssims(a.px, r.px)
    return {"checks": checks, "score": score, "pixel_diff_by_page": pixel_diffs(a.px, r.px), "ssim": fixed(sum(ss) / (len(ss) or 1), 3),
            "ssim_by_page": ss, "layout": layout_diff(a.ws, r.ws), "fonts": font_diff(pdf, a.fp, r.fp)}


MATH_TEX = re.compile(r"(?<!\\)\$\$?[^$]+?\$\$?|\\\(|\\\[|\\begin\{(?:equation|align|gather|multline|eqnarray|displaymath|math)\*?\}")


def formulas(c: str, paper: Path, out: Path, name: str) -> int | None:
    """Formulas that reach the output: math in the .tex that LaTeX compiled (halt-on-error, so all of them typeset), or KaTeX boxes Chromium printed (a katex-error is not one)."""
    f = out / f"{name}.print.html" if c == "paged" else paper if c == "ref" else out / f"{name}.tex"
    if not f.is_file():
        return None
    s = f.read_text(errors="replace")
    return s.count('class="katex"') if c == "paged" else len(MATH_TEX.findall(re.sub(r"(?<!\\)%.*", "", s)))


def log(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


def _rel(p: Path) -> str:
    return os.path.relpath(p, ROOT)


# ---- sample ----------------------------------------------------------------------------------------------------------------------------

def sample(only: str | None = None, arg: str | None = None) -> None:
    """only: one style (its sample alone, unless arg); arg: a paper substring, or "all" for every paper."""
    vs = venues()
    missing = {v.id for v in vs.values() if v.missing}  # the class and the sample are third-party and not in git
    for i in sorted(missing):
        log(f"skipping {i}: {vs[i].sample} is missing; see {vs[i].dir}/latex/SOURCE.txt")
    _warn_fonts([v for v in vs.values() if v.id not in missing and (not only or only == v.id)])
    papers = sorted(_rel(f) for d in (VENDOR / "examples", VENDOR / "papers", ROOT / "tests") for f in d.glob("*.html"))
    search = (CLASSES, *(STYLES / "venues" / x / "latex/class" for x in Rocs.XSLT.values()), VENDOR / "papers", VENDOR / "examples", *(d for v in vs.values() for d in v.dirs))  # the rocs engine's classes
    stem = lambda p: Path(p).name.removesuffix(".html").removesuffix(".tex")
    filt = (stem(vs[only].sample) if only in vs else "chr-sample") if only and not arg else "" if arg == "all" else arg
    templates = dict.fromkeys([*COMPILERS["ts"].templates(), *vs])
    jobs = [("ts", t) for t in templates] + [("rocs", t) for t in COMPILERS["rocs"].templates()] + [("ref", t) for t in vs] + [("paged", t) for t in vs] + [("layout", t) for t in vs]
    jobs = sorted([(c, t) for c, t in jobs if (not only or t == only) and t not in missing], key=lambda j: j[0] != "ref")  # reference first
    refs: dict[str, Measured] = {}
    pageds: dict[tuple[str, str], Measured] = {}  # layout is measured against the paged PDF of the same paper
    rows = [SAMPLE_COLUMNS]
    for c, t in jobs:
        v = vs.get(t)
        todo = [_rel(v.sample)] if c == "ref" else [p for p in [*papers, *([_rel(v.sample)] if v else [])] if not filt or filt in p]
        for p in todo:
            out, name = OUT / t / c, f"{stem(p)}.{t}.{c}"
            try:
                build = _sample_build(c, t, v, ROOT / p, out, name, search)
                row = f"{js(build.ok)},{build.pages or ''},{build.undefined_refs},"
                against = pageds.get((t, p)) if c == "layout" else refs.get(t)
                if build.ok and v and (c == "ref" or against):
                    m = measure(build.pdf)
                    if c == "ref":
                        refs[t] = against = m
                    if c == "paged":
                        pageds[t, p] = m
                    rep = versus(build.pdf, m, against)
                    rep |= {"fingerprint": m.fp, "reference": against.fp, "formulas": formulas(c, ROOT / p, out, name)}
                    (out / f"{name}.report.json").write_text(json.dumps(jsonable(rep), indent=2))
                    log(f"  pixel diff by page: {' '.join(rep['pixel_diff_by_page'])}")
                    log(f"  {name}: {', '.join(('ok  ' if ok else 'FAIL') + ' ' + k for k, ok in rep['checks'].items())}")
                    L = rep["layout"]
                    row += ",".join([fixed_str(rep["score"], 2), rep["pixel_diff_by_page"][0], *(js(L[k]) for k in ("wer", "cer", "line_cer", "lines_matched", "line_end_recall", "page_agree", "dy_p95")), js(rep["ssim"]), js(L["size_agree"]), js(L["text_box_iou"])])
                else:
                    row += "," * 11
            except Exception as e:  # one broken build is a row, not the end of the run
                row = "false" + "," * 14
                log(f"  {name}: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
            rows.append(f"{p},{t},{c},{row}")
            log(rows[-1])
    if not only:  # a partial run never overwrites the full table
        (RESULTS / "results.csv").write_text("\n".join(rows) + "\n")
    for t in dict.fromkeys(r.split(",")[1] for r in rows[1:]):
        if t in vs and t not in missing:
            report.readme(vs[t], [r.split(",") for r in rows[1:]])


def _sample_build(c: str, t: str, v: Venue | None, paper: Path, out: Path, name: str, search: tuple[Path, ...]) -> Build:
    out.mkdir(parents=True, exist_ok=True)
    rash, base = paper, paper.parent
    if paper.suffix == ".tex" and c != "ref":  # the reference sample, converted to RASH and kept next to the outputs: same content on both sides
        rash, base = out / f"{name}.rash.html", v.media
        rash.write_text(tex_to_rash(str(paper), t))
    job = Job(t, out, name, rash=rash, source=paper if c == "ref" else None, search=search, base=base, latex=v.engine if v else "pdflatex")
    return ENGINES[c].build(job)


def _warn_fonts(vs: list[Venue]) -> None:
    """A venue declares the fonts its reference PDF uses; Chromium (paged) can only match them if the container has them."""
    for v in vs:
        for f in v.fonts:
            got = subprocess.run(["fc-match", "-f", "%{family}", f], capture_output=True, text=True).stdout.split(",")[0]
            if got.lower() != f.lower():
                log(f'warning: {v.id}: font "{f}" is not in the container (fc-match gives "{got}"): the fonts check cannot pass; see Containerfile')


# ---- corpus ----------------------------------------------------------------------------------------------------------------------------

def corpus(style: str, only: list[str]) -> None:
    vs = venues()
    if style not in vs:
        raise SystemExit(f"usage: corpus <style: {'|'.join(vs)}> [paper ...]")
    v = vs[style]
    papers = [p for p in (re.sub(r"#.*", "", line).strip() for line in (DATA / "corpus-eval.txt").read_text().splitlines()) if p]
    rows = [CORPUS_COLUMNS]
    for pid in papers:
        if only and not any(o in pid for o in only):
            continue
        if not (CORPUS / pid / "rash.html").is_file():
            raise SystemExit(f"{CORPUS / pid / 'rash.html'} is missing: run make corpus-fetch")
        rows.append(_corpus_row(v, pid, CORPUS / pid / "rash.html"))
        log(rows[-1])
    if not only:
        (RESULTS / f"corpus-results-{style}.csv").write_text("\n".join(rows) + "\n")
    else:
        log("partial run: data/results/corpus-results-*.csv not written")


def _corpus_row(v: Venue, pid: str, file: Path) -> str:
    out, name, base = OUT / "corpus" / v.id / pid, f"{pid}.{v.id}", file.parent
    jobs = {"ts": Job(v.id, out / "ts", name, rash=file, search=(CLASSES, *v.dirs, base), latex=v.engine),
            "paged": Job(v.id, out / "paged", name, rash=file, base=base)}
    builds: dict[str, Build] = {}
    for role, job in jobs.items():
        try:
            builds[role] = ENGINES[role].build(job)
            if not builds[role].ok:
                log(f"  {pid}: LaTeX failed: {builds[role].first_error}")
        except Exception as e:
            log(f"  {pid}: {role}: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
    ok = {r: r in builds and builds[r].ok for r in jobs}
    row = f"{pid},{v.id},{js(ok['ts'])},{js(ok['paged'])},"
    if not all(ok.values()):
        return row + "," * 19
    a, r = measure(builds["paged"].pdf), measure(builds["ts"].pdf)
    rep = versus(builds["paged"].pdf, a, r)
    # does each PDF still hold the paper's words? (the RASH text without its formulas: both paths could lose the same block)
    src = _vocab(re.sub(r"<[^>]+>", " ", re.sub(r"<head>[\s\S]*</head>", " ", re.sub(r'<span role="math">[^<]*</span>', " ", file.read_text()), count=1)))
    (out / "report.json").write_text(json.dumps(jsonable({"layout": rep["layout"], "ssim_by_page": rep["ssim_by_page"], "pixel_diff_by_page": rep["pixel_diff_by_page"],
                                                          "fonts": rep["fonts"], "checks": rep["checks"], "words_in_source": len(src)}), indent=1))
    L = rep["layout"]
    cells = [builds["ts"].pages, builds["paged"].pages, *(L[k] for k in ("wer", "cer", "cer_flow", "moved", "line_cer", "lines_matched", "line_end_recall", "page_agree", "dx_med", "dy_med", "dy_p95")),
             rep["ssim"], rep["pixel_diff_by_page"][0], L["size_agree"], L["text_box_iou"], f'"{" ".join(rep["fonts"]["missing"])}"',
             fixed_str(_recall(src, r.ws), 3), fixed_str(_recall(src, a.ws), 3)]
    return row + ",".join(map(js, cells))


def _vocab(text: str) -> set[str]:
    """Words of 5 letters or more, letters only (a non-letter splits)."""
    s = "".join(c if unicodedata.category(c)[0] == "L" else " " for c in unicodedata.normalize("NFKC", text).lower())
    return {w for w in s.split() if len(w.encode("utf-16-le")) >= 10}


def _recall(src: set[str], ws: list) -> float:
    have, joined = {w.t for w in ws}, letters(" ".join(w.t for w in ws))
    return sum(w in have or w in joined for w in src) / (len(src) or 1)
