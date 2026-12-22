"""The compilers under evaluation, one Strategy each: a Job (a paper, a style) in, a PDF out. The evaluation only measures what they make.

  ref    the venue's official sample, compiled by its own class: the PDF the others should look like
  ts     our compiler (the compiler package, engine ts): RASH -> LaTeX, then latexmk
  rocs   the 2017 RASH XSLT (the compiler package, engine rocs): RASH -> LaTeX, then latexmk
  paged  the browser emulation (engine/cli.ts pdf): RASH -> HTML + the style's CSS -> Paged.js -> PDF, no LaTeX
  layout paged's other output, <name>.tex (LaTeX told paged's line, page and float breaks), compiled: measured against paged, not ref

The LaTeX routes share one Template Method (Latex.build): write the .tex, run latexmk, keep the log only when it fails.
"""
import os
import re
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from pathlib import Path

from rocs.engines import latex

from .metrics.pdf import pages
from .paths import ROOT

LATEXMK = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}
TIMEOUT = 240  # seconds per LaTeX build: a looping macro must not stall the whole run


@dataclass(frozen=True)
class Job:
    style: str  # the compiler template, also the style id
    out: Path  # this engine's folder for this paper
    name: str  # file stem of every output
    rash: Path | None = None  # the paper as RASH (not for ref)
    source: Path | None = None  # ref only: the official .tex
    search: tuple[Path, ...] = ()  # folders LaTeX searches, recursively (class, .bib, images)
    base: Path | None = None  # paged: where the paper's relative image paths resolve
    latex: str = "pdflatex"  # the venue's LaTeX engine

    @property
    def pdf(self) -> Path:
        return self.out / f"{self.name}.pdf"


@dataclass(frozen=True)
class Build:
    ok: bool
    pdf: Path
    log: str = ""

    @property
    def pages(self) -> int | None:
        return pages(self.pdf) if self.ok else None

    @property
    def undefined_refs(self) -> int:
        return len(re.findall(r"(Reference|Citation) .*undefined", self.log, re.I))

    @property
    def first_error(self) -> str:
        return (re.search(r"^!.*$", self.log, re.M) or ["no log"])[0]


class Engine(ABC):
    role: str

    @abstractmethod
    def build(self, job: Job) -> Build: ...


class Latex(Engine):
    @abstractmethod
    def tex(self, job: Job) -> str: ...

    def build(self, job: Job) -> Build:
        job.out.mkdir(parents=True, exist_ok=True)
        (job.out / f"{job.name}.tex").write_text(self.tex(job))
        path = ":".join(f"{d}//" for d in job.search) + ":"
        cmd = ["latexmk", "-g", LATEXMK[job.latex], "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", f"{job.name}.tex"]
        try:
            r = subprocess.run(cmd, cwd=job.out, capture_output=True, timeout=TIMEOUT, env={**os.environ, "TEXINPUTS": path, "BIBINPUTS": path})
            ok = r.returncode == 0 and job.pdf.is_file()
        except subprocess.TimeoutExpired:
            ok = False
        log_file = job.out / f"{job.name}.log"
        log = log_file.read_text(errors="replace") if log_file.is_file() else ""
        if ok:  # drop aux files and the log; a failed build keeps its log to read
            subprocess.run(["latexmk", "-c", f"{job.name}.tex"], cwd=job.out, capture_output=True)
        return Build(ok, job.pdf, log)


class Reference(Latex):
    role = "ref"

    def tex(self, job: Job) -> str:
        return job.source.read_text()


class Ts(Latex):
    role = "ts"

    def tex(self, job: Job) -> str:
        job.out.mkdir(parents=True, exist_ok=True)
        return latex(job.rash.read_text(), "ts", job.style, images=job.out)


class Rocs(Latex):
    role = "rocs"

    def tex(self, job: Job) -> str:
        return latex(job.rash.read_text(), "rocs", job.style)


class Paged(Engine):
    role = "paged"

    def build(self, job: Job) -> Build:
        job.out.mkdir(parents=True, exist_ok=True)
        node("engine/cli.ts", "pdf", "--style", job.style, "--out", str(job.out), "--name", job.name, "--base", str(job.base), str(job.rash))
        return Build(True, job.pdf)


class Layout(Latex):
    role = "layout"

    def build(self, job: Job) -> Build:  # its images are next to paged's .tex
        return super().build(replace(job, search=(self._paged(job).parent, *job.search)))

    def tex(self, job: Job) -> str:
        return self._paged(job).read_text()

    @staticmethod
    def _paged(job: Job) -> Path:
        return job.out.parent / "paged" / f"{job.name.removesuffix('.layout')}.paged.tex"


def node(script: str, *args: str, stdin: str | None = None) -> str:
    r = subprocess.run(["node", script, *args], cwd=ROOT, input=stdin, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{script}: {(r.stderr.strip().splitlines() or ['exit ' + str(r.returncode)])[-1]}")
    return r.stdout


ENGINES: dict[str, Engine] = {e.role: e for e in (Reference(), Ts(), Rocs(), Paged(), Layout())}
