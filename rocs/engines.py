"""The RASH -> LaTeX compilers, one Strategy each, behind one call: latex(html, engine, template).

  ts    ours (src/, TypeScript), run through its node entry point cli.ts: the one Writ uses and the one under evaluation
  rocs  the 2017 RASH XSLT (vendor/rash/xslt) run by Saxon-HE: the baseline, two templates only

The command line is __main__.py (python3 -m compiler). The evaluation (evaluation/engines.py) builds PDFs from what these return.
"""
import json
import os
import subprocess
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAXON = str(ROOT / "libraries/lib/saxon9he.jar")  # bundled, so no system Saxon is needed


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

    def latex(self, html: str, template: str | None = None) -> str:
        return self._node(*(["--template", template] if template else []), stdin=html)

    @staticmethod
    def _node(*args: str, stdin: str | None = None) -> str:
        r = subprocess.run(["node", "engine/cli.ts", *args], cwd=ROOT, input=stdin, capture_output=True, text=True)
        if r.returncode == 2 and r.stderr.startswith("UnknownTemplateError: "):
            raise UnknownTemplateError(r.stderr.removeprefix("UnknownTemplateError: ").strip())
        if r.returncode:
            raise RuntimeError(f"engine/cli.ts: {(r.stderr.strip().splitlines() or ['exit ' + str(r.returncode)])[-1]}")
        return r.stdout


class Rocs(Compiler):
    XSLT = {"lncs": "springer-lncs", "icps": "acm-icps", "acm-j-l": "acm-journal-large", "peerj": "peerj"}  # template -> libraries/<name>.xsl

    def templates(self) -> list[str]:
        return list(self.XSLT)

    def latex(self, html: str, template: str | None = None) -> str:
        template = template or "lncs"
        if template not in self.XSLT:
            raise UnknownTemplateError(f'rocs has no template "{template}" (it has: {", ".join(self.XSLT)})')
        xsl = ROOT / "libraries" / f"{self.XSLT[template]}.xsl"
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:  # Saxon reads a file; these two XSLTs load nothing relative to it
            f.write(html)
        try:
            out = subprocess.run(["java", "-cp", SAXON, "net.sf.saxon.Transform", "-warnings:silent", f"-s:{f.name}", f"-xsl:{xsl}"],
                                 check=True, capture_output=True, text=True).stdout
        finally:
            os.unlink(f.name)
        return out.replace("\r", "")  # the XSLT emits CRLF, which LaTeX reads as part of file names


COMPILERS: dict[str, Compiler] = {"ts": Ts(), "rocs": Rocs()}


def latex(html: str, engine: str = "ts", template: str | None = None) -> str:
    """LaTeX of a RASH paper. template: the compiler's default when None (ts: the paper's writ:style, else rash; rocs: lncs)."""
    return COMPILERS[engine].latex(html, template)
