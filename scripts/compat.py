"""Per style: how close the style's official sample comes to the official class (the metrics `make eval` writes in each style's README), and, for the badges, how many RASH sample papers compile.
   python3 scripts/compat.py            builds everything, writes COMPATIBILITY.md and compat.json (the README badges read it)
   python3 scripts/compat.py --check    (CI) writes them under out/compat/ only; fails when a style builds fewer papers than the committed compat.json says
Build logs: out/compat/<paper>.<style>/."""
import json, os, re, shlex, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STYLES_DIR = (ROOT.parent / "styles").resolve()
OUT = ROOT / "out/compat"
ROCS = shlex.split(os.environ.get("ROCS", f"{ROOT}/.venv/bin/python -m rocs"))
PAPERS = ["tests/sample.html", *(f"data/rash/papers/{p}.html" for p in ("rash-demo-iswc2015", "rash-poster-iswc2016", "rash-poster-www2016")),
          "data/rash/examples/evaluating-citation-functions-in-cito.html"]
# compiler style -> its folder in ../styles/venues
STYLES = {"lncs": "springer-lncs", "icps": "acm-icps", "acm-j-l": "acm-journal-large", "peerj": "peerj",
          **{f"ts-{v}": v for v in ("rash", "arxiv", "amsart", "cambridge", "ceur", "oup")}}
MISSING = re.compile(r"^! LaTeX Error: File `[^']*\.(cls|sty)' not found", re.M)


def build(paper: str, style: str) -> str:
    """'ok', 'fail', or 'missing' (a third-party class or package is not on this machine)."""
    n = Path(paper).stem
    d = OUT / f"{n}.{style}"
    d.mkdir(parents=True)
    tex = d / f"{n}.tex"
    with open(d / "convert.log", "w") as log:
        if style.startswith("ts-"):
            subprocess.run([*ROCS, "convert", paper, "--engine", "ts", "--style", style[3:]], cwd=ROOT, stdout=tex.open("w"), stderr=log)
        else:
            subprocess.run([*ROCS, "convert", paper, "--style", style, "-o", str(d)], cwd=ROOT, stdout=log, stderr=log)
    if not tex.is_file() or not tex.stat().st_size:
        return "fail"
    env = {**os.environ, "TEXINPUTS": f"{(ROOT / paper).parent}//:{STYLES_DIR}/venues//:"}
    with open(d / "latexmk.log", "w") as log:
        subprocess.run(["latexmk", "-g", "-pdf" if style.startswith("ts-") else "-xelatex", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", tex.name],
                       cwd=d, env=env, stdout=log, stderr=log)
    if (d / f"{n}.pdf").is_file():
        return "ok"
    texlog = d / f"{n}.log"
    return "missing" if texlog.is_file() and MISSING.search(texlog.read_text(errors="replace")) else "fail"


def metrics(venue: str) -> dict:
    """The 'Compilation check' table of the style's README, by output: {'LaTeX (our compiler)': {column: value}, ...} plus its date."""
    readme = STYLES_DIR / "venues" / venue / "README.md"
    block = re.search(r"<!-- metrics:start -->([\s\S]*)<!-- metrics:end -->", readme.read_text()) if readme.is_file() else None
    if not block:
        return {}
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in block[1].splitlines() if l.startswith("| ") ]
    out = {r[0]: dict(zip(rows[0], r)) for r in rows[1:]}
    date = re.search(r"Last run (\d{4}-\d\d-\d\d)", block[1])
    return {**out, "date": date[1] if date else ""}


OFFICIAL, LATEX, CSS = "reference (official class)", "LaTeX (our compiler)", "PDF (paged)"
# column -> (passes, threshold as written in the table); each takes the output's value and the official one
THRESHOLDS = {
    "Compiles": (lambda v, o: v == "true", "yes"),
    "Pages": (lambda v, o: v == o, "= official"),
    "Undefined refs": (lambda v, o: v == "0", "0"),
    "Formulas": (lambda v, o: v == o, "= official"),
    "Style score": (lambda v, o: float(v) >= 1, "1 (every check)"),
    "Text box IoU": (lambda v, o: float(v) >= 0.9, ">= 0.9"),
    "Word error rate": (lambda v, o: float(v) <= 0.05, "<= 0.05"),
    "SSIM": (lambda v, o: float(v) >= 0.7, ">= 0.7"),
}


def both(m: dict, col: str, official: bool = False) -> str:
    """One cell, the same column of several outputs: "LaTeX / CSS" (official first if asked); * marks a value below the threshold."""
    o = m.get(OFFICIAL, {}).get(col, "-")
    out = [o] if official else []
    for r in (LATEX, CSS):
        v = m.get(r, {}).get(col, "-")
        try:
            bad = col in THRESHOLDS and v != "-" and not THRESHOLDS[col][0](v, o)
        except ValueError:
            bad = False
        out.append(num(v) + ("*" if bad else ""))
    return " / ".join(out)


def num(x: str) -> str:
    """The READMEs keep floats as Python prints them (0.9520000000000001): 3 significant digits."""
    return f"{float(x):.3g}" if re.fullmatch(r"-?\d+\.\d+", x) else x


def main() -> None:
    check = "--check" in sys.argv
    if OUT.exists():
        subprocess.run(["rm", "-rf", str(OUT)])
    OUT.mkdir(parents=True)
    badges = {}
    for style in STYLES:  # the badges and the CI check: the repo's RASH papers that compile with each style
        res = [build(p, style) for p in PAPERS]
        badges[style] = f"{res.count('ok')}/{len(PAPERS)}" + (", class not here" if "missing" in res else "")
        print(style, badges[style], flush=True)
    lines = [
        "# Compatibility",
        "",
        "Each style's official LaTeX sample is converted to RASH and printed two ways: **LaTeX**, our `.tex` compiled with the venue's own class, and **CSS**, the style's stylesheet printed by Chromium (what Writ shows).",
        "Both are compared with the **official** PDF, the sample compiled by the venue's class. Each cell reads LaTeX / CSS. From `make eval`; every column is in the style's README.",
        "",
        "- **Builds**: the output compiled. **Pages**, **Undefined refs**, **Formulas** (math that reaches the output): official / LaTeX / CSS.",
        "- **Style score**: share of page checks that match the official PDF (page size, fonts, margins, leading, header/footer, title); **Failed checks** names the others.",
        "- **Text box IoU**: overlap of the text area on each page with the official one (1 = same place). **WER**: word error rate, words that differ (0 = same text). **SSIM**: page image similarity (1 = identical).",
        "- **Papers**: the RASH papers of this repo (`tests/sample.html`, `data/rash/`) that compile with the style, out of those tested; the badges show the same number.",
        "",
        "**\\*** marks a value to correct. Thresholds: " + "; ".join(f"{c.replace('Compiles', 'Builds').replace('Word error rate', 'WER')} {t}" for c, (_, t) in THRESHOLDS.items()) + "; Papers all of them.",
        "",
        "| Style | Papers | Builds | Pages | Undefined refs | Formulas | Style score | Failed checks | Text box IoU | WER | SSIM |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for venue in sorted(p.name for p in (STYLES_DIR / "venues").iterdir() if p.is_dir()):
        m = metrics(venue)
        built = [b for st, b in badges.items() if STYLES[st] == venue]
        papers = " / ".join(b if b.startswith(f"{len(PAPERS)}/") else b.replace(f"/{len(PAPERS)}", f"/{len(PAPERS)}*") for b in built) or "-"
        if not m:
            lines.append(f"| {venue} | {papers} | no official sample yet | | | | | | | | |")
            continue
        cells = [papers, both(m, "Compiles"), both(m, "Pages", True), both(m, "Undefined refs", True), both(m, "Formulas", True),
                 *(both(m, c) for c in ("Style score", "Failed checks", "Text box IoU", "Word error rate", "SSIM"))]
        lines.append(f"| {venue} | " + " | ".join(cells).replace("true", "yes").replace("false", "no") + " |")
    md = "\n".join(lines) + "\n"
    (OUT / "COMPATIBILITY.md").write_text(md)
    (OUT / "compat.json").write_text(json.dumps(badges) + "\n")
    if not check:
        (ROOT / "COMPATIBILITY.md").write_text(md)
        (ROOT / "compat.json").write_text(json.dumps(badges) + "\n")
        return
    old = json.loads((ROOT / "compat.json").read_text())
    built = lambda s: int(s.split("/")[0])
    worse = [s for s, v in badges.items() if s in old and "class not here" not in v and built(v) < built(old[s])]
    if worse:
        sys.exit(f"compat: fewer sample papers build than in compat.json for {', '.join(worse)}")
    print("compat: no regressions")


if __name__ == "__main__":
    main()
