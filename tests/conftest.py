"""Helpers: the compiler through its Python front (the compiler package, engine ts), and the PDF markup through engine/cli.ts markup."""
import os, pathlib, subprocess
import pytest
from rocs.engines import UnknownTemplateError, latex

ROOT = pathlib.Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/sample.html").read_text()


def third_party(path):
    """A third-party file that is not in git. Required: a missing one fails the test and says where to get it (skips it in CI, which has none)."""
    path = ROOT / path
    if not path.is_file():
        (pytest.skip if os.environ.get("CI") else pytest.fail)(f"missing {path}: get it as described in {path.parent / 'SOURCE.txt'}")
    return path


def _run(args, html):
    r = subprocess.run(["node", *args], input=html, capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        raise RuntimeError(r.stderr)
    return r.stdout


def tex(html, template=None, box=False):
    """LaTeX of `html`, or with `box` (True = arxiv, or a style id) the style's PDF markup instead."""
    if box:
        return _run(["engine/cli.ts", "markup", "--style", "arxiv" if box is True else box], html)
    return latex(html, "ts", template)


def page(body, head=""):
    return f"<html><head><title>T</title>{head}</head><body>{body}</body></html>"


def sec(inner):
    return page(f"<section><h1>S</h1>{inner}</section>")


def has(text, *parts):
    for p in parts:
        assert p in text, p
