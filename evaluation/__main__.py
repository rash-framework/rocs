"""python3 -m evaluation <command>   (in the writ-eval container for sample and corpus: they need LaTeX, poppler, Chromium and Saxon)

  sample [style [paper|all]]    every engine on the venues' official samples (and the RASH test papers), compared with the reference PDF
  corpus <style> [paper ...]    the paper corpus through one style: paged PDF against the LaTeX PDF of the same RASH
  report <style>                paper/ircdl/corpus-<style>.tex from data/results/corpus-results-<style>.csv
  validate [file.html ...]      RASH files against vendor/rash/grammar/rash.rng (default: vendor papers and the arXiv corpus)
"""
import argparse
import sys

from . import report, runner, validate

p = argparse.ArgumentParser(prog="python3 -m evaluation", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = p.add_subparsers(dest="command", required=True)
s = sub.add_parser("sample")
s.add_argument("style", nargs="?")
s.add_argument("paper", nargs="?")
c = sub.add_parser("corpus")
c.add_argument("style")
c.add_argument("papers", nargs="*")
sub.add_parser("report").add_argument("style")
sub.add_parser("validate").add_argument("files", nargs="*")
a = p.parse_args()

if a.command == "sample":
    runner.sample(a.style, a.paper)
elif a.command == "corpus":
    runner.corpus(a.style, a.papers)
elif a.command == "report":
    print(report.ircdl(a.style))
else:
    sys.exit(validate.main(a.files))
