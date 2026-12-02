"""The RASH -> LaTeX compilers, one Strategy each, behind one call: latex(html, engine, template).

  rocs  the RASH XSLT run by Saxon-HE: libraries/include/ (the body, shared) + styles/venues/<venue>/latex/rocs.xsl (that venue): ROCS itself, Python + Java only, the default
  ts    the attached TypeScript part (engine/, needs node): the one Writ runs online and the one the evaluation measures

The command line is __main__.py (python3 -m rocs). The evaluation (evaluation/engines.py) builds PDFs from what these return.
"""
import json
import os
import subprocess
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAXON = str(ROOT / "libraries/lib/saxon9he.jar")  # bundled, so no system Saxon is needed
STYLES = next((p.resolve() for p in (ROOT.parent / "styles", ROOT / "node_modules/@rash-framework/styles") if p.is_dir()), ROOT.parent / "styles")  # each venue's rocs.xsl and class/: the sibling repo first (the npm package leaves out the third-party class/ files)
XSLT_LIB = ROOT / "libraries/include"  # the RASH body -> LaTeX templates every venue's rocs.xsl uses
SHARED = ("container", "block", "milestone", "inline", "table", "named_templates")


def latex_dir(venue: str) -> Path:
    """A venue's LaTeX part in styles: rocs.xsl or export.xsl, class/, sample/."""
    return STYLES / "venues" / venue / "latex"


def stylesheet(venue: str) -> str:
    """The stylesheet Saxon runs for a venue: the shared templates, then the venue's rocs.xsl, so its own templates win as when it included them."""
    hrefs = [*(XSLT_LIB / f"{n}.xsl" for n in SHARED), latex_dir(venue) / "rocs.xsl"]
    return '<xsl:stylesheet version="2.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">' + "".join(f'<xsl:include href="{h.as_uri()}"/>' for h in hrefs) + "</xsl:stylesheet>\n"


class UnknownTemplateError(ValueError):
    pass


class Compiler(ABC):
    @abstractmethod
    def templates(self) -> list[str]: ...

    @abstractmethod
    def latex(self, html: str, template: str | None = None) -> str: ...


class Ts(Compiler):
    def templates(self) -> list[str]:
        return json.loads(self._node("--list"))

    def latex(self, html: str, template: str | None = None, images: Path | None = None) -> str:
        return self._node(*(["--template", template] if template else []), *(["--images", str(images)] if images else []), stdin=html)

    @staticmethod
    def _node(*args: str, stdin: str | None = None) -> str:
        r = subprocess.run(["node", "engine/cli.ts", *args], cwd=ROOT, input=stdin, capture_output=True, text=True)
        if r.returncode == 2 and r.stderr.startswith("UnknownTemplateError: "):
            raise UnknownTemplateError(r.stderr.removeprefix("UnknownTemplateError: ").strip())
        if r.returncode:
            raise RuntimeError(f"engine/cli.ts: {(r.stderr.strip().splitlines() or ['exit ' + str(r.returncode)])[-1]}")
        return r.stdout


class Rocs(Compiler):
    XSLT = {"lncs": "springer-lncs", "icps": "acm-icps", "acm-j-l": "acm-journal-large", "peerj": "peerj"}  # template -> styles/venues/<venue>/latex/ (rocs.xsl and class/)

    def templates(self) -> list[str]:
        return list(self.XSLT)

    def latex(self, html: str, template: str | None = None) -> str:
        template = template or "lncs"
        if template not in self.XSLT:
            raise UnknownTemplateError(f'rocs has no template "{template}" (it has: {", ".join(self.XSLT)})')
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f, tempfile.NamedTemporaryFile("w", suffix=".xsl", delete=False) as x:  # Saxon reads files; the XSLT loads nothing relative to the paper
            f.write(html)
            x.write(stylesheet(self.XSLT[template]))
        try:
            out = subprocess.run(["java", "-cp", SAXON, "net.sf.saxon.Transform", "-warnings:silent", f"-s:{f.name}", f"-xsl:{x.name}"],
                                 check=True, capture_output=True, text=True).stdout
        finally:
            os.unlink(f.name)
            os.unlink(x.name)
        return out.replace("\r", "")  # the XSLT emits CRLF, which LaTeX reads as part of file names


COMPILERS: dict[str, Compiler] = {"ts": Ts(), "rocs": Rocs()}


def latex(html: str, engine: str = "ts", template: str | None = None, images: Path | None = None) -> str:
    """LaTeX of a RASH paper (the tests and the evaluation call ts). template: the compiler's default when None (ts: the paper's writ:style, else rash; rocs: lncs).
    images (ts only): a folder to write the paper's inline images into, for the LaTeX to include; else they print as a placeholder."""
    return COMPILERS[engine].latex(html, template, images) if images else COMPILERS[engine].latex(html, template)
