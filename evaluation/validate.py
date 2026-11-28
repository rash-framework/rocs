"""RASH files against the RASH grammar (vendor/rash/grammar/rash.rng) with xmllint: how many pass, and the first error of each failure.
With no files: the official papers in vendor/rash (they must pass: they show the check works) and every data/corpus/arxiv/*/rash.html."""
import subprocess

from .paths import CORPUS, ROOT, VENDOR


def main(files: list[str]) -> int:
    paths = files or [*sorted(VENDOR.glob("examples/*.html")), *sorted(VENDOR.glob("papers/*.html")), *sorted(CORPUS.glob("*/rash.html"))]
    bad = 0
    for f in paths:
        r = subprocess.run(["xmllint", "--noout", "--relaxng", str(VENDOR / "grammar/rash.rng"), str(f)], capture_output=True, text=True, cwd=ROOT)
        if r.returncode:
            bad += 1
            first = next((line for line in (r.stdout + r.stderr).splitlines() if "fails to validate" not in line), "")
            print(f"FAIL {f}: {first[:200]}")
    print(f"{len(paths) - bad} valid, {bad} invalid")
    return 1 if bad else 0
