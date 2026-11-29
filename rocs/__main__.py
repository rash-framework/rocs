"""rocs convert|pdf|check|import|styles|serve. Local (python3 -m rocs) or in the container (same command)."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from .engines import COMPILERS, ROOT, Rocs, UnknownTemplateError, latex_dir

LIB = ROOT / "libraries"
JARS = {".odt": "odt2rash.jar", ".docx": "docx2rash.jar"}


def convert(a) -> int:
    html = Path(a.file).read_text(encoding="utf-8")
    tex = COMPILERS[a.engine].latex(html, a.style)
    if not a.out:
        sys.stdout.write(tex)
        return 0
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{Path(a.file).stem}.tex").write_text(tex, encoding="utf-8")
    if a.engine == "rocs" and (d := latex_dir(Rocs.XSLT.get(a.style or "lncs", "-")) / "class").is_dir():  # the class files the .tex needs, next to it
        subprocess.run(["cp", "-R", f"{d}/.", str(out)], check=True)
    return 0


def pdf(a) -> int:
    # the browser route (Paged.js + Chromium); the LaTeX route is `convert` then latexmk
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    return subprocess.run(["node", "engine/cli.ts", "pdf", "--style", a.style, "--out", str(out), "--name", Path(a.file).stem, a.file], cwd=ROOT).returncode


def check(a) -> int:
    from lxml import etree  # the grammar is the RelaxNG schema of RASH
    schema = etree.RelaxNG(etree.parse(str(LIB / "rash.rng")))
    ok = schema.validate(etree.parse(a.file))
    for e in schema.error_log:
        print(f"{a.file}:{e.line}: {e.message}", file=sys.stderr)
    return 0 if ok else 1


def import_(a) -> int:
    f = Path(a.file)
    if f.suffix not in JARS:
        print(f"rocs import: {f.suffix or f.name} is not supported (supported: {', '.join(JARS)})", file=sys.stderr)
        return 2
    return subprocess.run(["java", "-jar", str(LIB / JARS[f.suffix]), "-i", str(f), "-o", a.out]).returncode


def styles(a) -> int:
    found = {}
    for e, c in COMPILERS.items():
        try:
            found[e] = c.templates()
        except FileNotFoundError:  # node is not installed: rocs works without the TypeScript part
            pass
    print(json.dumps(found, indent=None if a.json else 2))
    return 0


def serve(a) -> int:
    from .web import run
    run(a.port)
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="rocs", description="RASH conversion: LaTeX, PDF, validation, import.")
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("convert", help="RASH -> LaTeX (stdout, or a folder with the class files with -o)")
    c.add_argument("file"); c.add_argument("--style"); c.add_argument("-o", "--out")
    c.add_argument("--engine", choices=COMPILERS, default="rocs", help="rocs: the XSLT stylesheets (lncs, icps, acm-j-l, peerj); ts: the TypeScript part (engine/, needs node), the paper's own style, else rash")
    c.set_defaults(f=convert)
    d = s.add_parser("pdf", help="RASH -> PDF in the style's CSS (Paged.js, needs Chromium: CHROMIUM=/path)")
    d.add_argument("file"); d.add_argument("--style", default="rash"); d.add_argument("-o", "--out", default="out")
    d.set_defaults(f=pdf)
    k = s.add_parser("check", help="validate a RASH file against the grammar"); k.add_argument("file"); k.set_defaults(f=check)
    i = s.add_parser("import", help="ODT or DOCX -> RASH folder"); i.add_argument("file"); i.add_argument("-o", "--out", default="rash"); i.set_defaults(f=import_)
    l = s.add_parser("styles", help="the styles each engine knows, as JSON"); l.add_argument("--json", action="store_true"); l.set_defaults(f=styles)
    w = s.add_parser("serve", help="the web service (the original ROCS page)"); w.add_argument("port", nargs="?", type=int, default=9000); w.set_defaults(f=serve)
    a = p.parse_args()
    try:
        return a.f(a)
    except UnknownTemplateError as e:
        print(f"UnknownTemplateError: {e}", file=sys.stderr)
        return 2
    except FileNotFoundError as e:  # java or node missing
        print(f"rocs: {e.filename} not found" + (" (the ts engine and pdf need the TypeScript part: make setup)" if e.filename == "node" else ""), file=sys.stderr)
        return 1
    except (RuntimeError, subprocess.CalledProcessError) as e:  # a missing tool or a failed transform: one line, not a traceback
        print(e.stderr.strip() if isinstance(e, subprocess.CalledProcessError) and e.stderr else e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
