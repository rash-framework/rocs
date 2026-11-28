"""Copy the papers shipped with upstream RASH (vendor/rash, a git submodule) into the corpus, in the same shape as the arXiv ones:
data/corpus/<name>/rash.html, the images it uses (paths kept, so its src attributes still resolve), meta.json.
   python3 -m evaluation.corpus.import_rash
"""
import json
import re
import shutil
from html import unescape

from evaluation.paths import CORPUS, VENDOR

PAPERS = ["examples/evaluating-citation-functions-in-cito.html", "papers/rash-demo-iswc2015.html", "papers/rash-poster-iswc2016.html", "papers/rash-poster-www2016.html"]


def import_paper(rel: str) -> str:
    src = VENDOR / rel
    html = src.read_text()
    d = CORPUS / src.stem
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    shutil.copy(src, d / "rash.html")
    for f in dict.fromkeys(re.findall(r'<img[^>]+src="([^"]+)"', html)):
        if f.startswith(("/", "..")) or ":" in f:  # stays inside the paper's own folder; ../css, ../js are RASH's viewer, not the paper
            continue
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src.parent / f, d / f)
    title = unescape(re.search(r"<title[^>]*>([\s\S]*?)</title>", html)[1])
    authors = [unescape(a) for a in re.findall(r'<meta [^>]*name="dc.creator"[^>]*content="([^"]*)"', html)]
    meta = {"id": src.stem, "source": "rash", "title": " ".join(title.split()), "authors": authors,
            "licence": "ISC (vendor/rash/LICENSE)", "url": f"https://github.com/essepuntato/rash/blob/master/{rel}"}
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    return src.stem


if __name__ == "__main__":
    for p in PAPERS:
        print(f"{import_paper(p)}: from vendor/rash/{p}")
