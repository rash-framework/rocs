"""Line by line diff of a corpus paper's two PDFs (LaTeX = reference, Paged.js = ours), after `make corpus ARGS="<style> <paper>"`.
   python3 -m evaluation.diagnose.pagediff <style> [paper ...] [--images]
Every text line of both PDFs gets a class: ok (same line, same place), dy (same line, moved more than SHIFT pt), pg (same line, another
page), br (broken differently: its words are not exactly one line of the other PDF). Writes out/corpus/<style>/<paper>/pagediff.json and
prints per paper the score (share of LaTeX lines that are ok) and the first difference in reading order: fix that one first, as one early
difference moves everything after it. --images also renders the first difference's page of both PDFs and their ink overlay there."""
import difflib, html, json, re, subprocess, sys

from ..paths import OUT

SHIFT = 3  # pt
key = lambda t: t if t == "⏎" else re.sub(r"[^0-9a-z]", "", t.lower())  # the text layers differ in bullets, quotes and the TeX logo


def lines(pdf):
    """Text lines of a PDF in reading order: {pg, box [x0, y0, x1, y1] in pt, t}."""
    xml = subprocess.run(["pdftotext", "-bbox-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    out = []
    for pg, page in enumerate(re.findall(r"<page .*?</page>", xml, re.S), 1):
        for x0, y0, x1, y1, body in re.findall(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', page, re.S):
            t = html.unescape(" ".join(re.findall(r">([^<]*)</word>", body)))
            t = re.sub(r"\s+", " ", t.replace("­", "").replace("⁠", "").replace(" ", " ")).strip()
            t = t.replace("L A TEX", "LaTeX")  # how the TeX logo reads in pdflatex's text layer
            if t:
                out.append(dict(pg=pg, box=[round(float(v), 1) for v in (x0, y0, x1, y1)], t=t, c="br"))
    return out


def words_diff(a, b):
    """The two texts with the words only one side has wrapped in <mark>."""
    A, B = a.split(), b.split()
    ra, rb = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [key(w) for w in A], [key(w) for w in B], autojunk=False).get_opcodes():
        x, y = html.escape(" ".join(A[i1:i2])), html.escape(" ".join(B[j1:j2]))
        if op == "equal":
            ra.append(x); rb.append(y)
        else:
            ra += [f"<mark>{x}</mark>"] if x else []
            rb += [f"<mark>{y}</mark>"] if y else []
    return " ".join(ra), " ".join(rb)


def classify(T, P):
    """Set each line's class (and dy, other page) in place; return the passages that differ, LaTeX lines beside the Paged.js lines holding their words."""
    def pair(a, b):
        dy = b["box"][1] - a["box"][1]
        a["c"] = b["c"] = "pg" if a["pg"] != b["pg"] else "dy" if abs(dy) > SHIFT else "ok"
        a["dy"] = b["dy"] = round(dy, 1); a["other"] = b["pg"]; b["other"] = a["pg"]
    # align the two texts word by word; a line is the same line when its words are exactly one line's words on the other side
    W = [[(key(w), n) for n, l in enumerate(X) for w in l["t"].split() if key(w)] for X in (T, P)]
    to = [None] * len(W[0])
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [w for w, _ in W[0]], [w for w, _ in W[1]], autojunk=False).get_opcodes():
        if op == "equal":
            to[i1:i2] = range(j1, j2)
    of = [{}, {}]
    for r in (0, 1):
        for x, (_, n) in enumerate(W[r]):
            of[r].setdefault(n, []).append(x)
    partner = {}  # LaTeX line -> the Paged.js lines that hold its words
    for n, xs in of[0].items():
        partner[n] = sorted({W[1][to[x]][1] for x in xs if to[x] is not None})
        if len(partner[n]) == 1 and len(xs) == len(of[1].get(partner[n][0], [])) and all(to[x] is not None for x in xs):
            pair(T[n], P[partner[n][0]])
    left = {}  # a line out of the word sequence (a moved float) still pairs with its unique twin
    for j, b in enumerate(P):
        if b["c"] == "br" and len(key(b["t"])) >= 12:
            left.setdefault(key(b["t"]), []).append(j)
    for n, a in enumerate(T):
        if a["c"] == "br" and len(left.get(key(a["t"]), [])) == 1:
            j = left.pop(key(a["t"]))[0]; pair(a, P[j]); partner[n] = [j]
    for n, a in enumerate(T):  # a line broken differently: the page its words went to
        if a["c"] == "br" and partner.get(n):
            a["other"] = P[partner[n][0]]["pg"]
    runs, used, n = [], set(), 0
    while n < len(T):
        if T[n]["c"] != "br":
            n += 1; continue
        m = n
        while m + 1 < len(T) and T[m + 1]["c"] == "br":
            m += 1
        js = sorted({j for k in range(n, m + 1) for j in partner.get(k, []) if P[j]["c"] == "br"})
        js = [j for j in range(js[0], js[-1] + 1) if P[j]["c"] == "br"] if js else []
        used.update(js); runs.append((T[n:m + 1], [P[j] for j in js])); n = m + 1
    n = 0
    while n < len(P):  # Paged.js lines with no LaTeX words in them
        if P[n]["c"] != "br" or n in used:
            n += 1; continue
        m = n
        while m + 1 < len(P) and P[m + 1]["c"] == "br" and m + 1 not in used:
            m += 1
        runs.append(([], P[n:m + 1])); n = m + 1
    blocks = []
    for T1, P1 in runs:
        if any(key(l["t"]) for l in T1 + P1):
            ta, tb = words_diff(" ⏎ ".join(l["t"] for l in T1), " ⏎ ".join(l["t"] for l in P1))  # ⏎: a line end, so a break in another place shows
            blocks.append(dict(pages=sorted({l["pg"] for l in T1 + P1}), ts=ta, paged=tb, nts=len(T1), npaged=len(P1),
                               tsPg=sorted({l["pg"] for l in T1}), pagedPg=sorted({l["pg"] for l in P1})))
    return blocks


def diff(ts_pdf, paged_pdf):
    T, P = lines(ts_pdf), lines(paged_pdf)
    blocks = classify(T, P)
    pages = [max((l["pg"] for l in X), default=0) for X in (T, P)]
    first = next((l for l in T if l["c"] != "ok"), None)
    if first:  # the passage it starts, when it is broken differently
        first = dict(first, block=next((b for b in blocks if first["pg"] in b["tsPg"] and html.escape(first["t"].split()[0]) in b["ts"]), None))
    return dict(score=round(sum(l["c"] == "ok" for l in T) / max(len(T), 1), 3), pages=pages,
                counts={c: sum(l["c"] == c for l in T) for c in ("ok", "dy", "pg", "br")}, extra=sum(l["c"] == "br" for l in P),
                first=first, ts=T, paged=P, blocks=blocks)


def images(d, ts_pdf, paged_pdf, k, dpi=100):
    """Page k of both PDFs and their ink overlay (LaTeX-only ink red, Paged.js-only blue, shared black) as d/{ts,paged,overlay}-k.png."""
    for r, f in (("ts", ts_pdf), ("paged", paged_pdf)):
        subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-singlefile", "-f", str(k), "-l", str(k), str(f), str(d / f"{r}-{k}")], check=True)
    a, b = str(d / f"ts-{k}.png"), str(d / f"paged-{k}.png")  # channels R, G, B = Paged.js, the darker of both, LaTeX
    subprocess.run(["convert", b, "(", a, b, "-compose", "darken", "-composite", ")", a, "-combine", str(d / f"overlay-{k}.png")], check=True)

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    style, papers = args[0], args[1:] or sorted(p.name for p in (OUT / "corpus" / args[0]).iterdir() if p.is_dir())
    total = []
    for i in papers:
        d = OUT / "corpus" / style / i
        ts, paged = d / "ts" / f"{i}.{style}.pdf", d / "paged" / f"{i}.{style}.pdf"
        if not (ts.is_file() and paged.is_file()):
            print(f"{i}: no PDFs, run make corpus ARGS=\"{style} {i}\""); continue
        r = diff(ts, paged)
        (d / "pagediff.json").write_text(json.dumps(r, ensure_ascii=False))
        total.append(r["score"])
        f = r["first"]
        print(f"{i}: score {r['score']:.3f}  pages {r['pages'][0]}/{r['pages'][1]}  {r['counts']}  extra {r['extra']}")
        if f:
            what = f"moved {f['dy']:+}pt" if f["c"] == "dy" else f"on page {f['other']} in Paged.js" if f["c"] == "pg" else "broken differently"
            print(f"  first: p.{f['pg']} y{f['box'][1]:.0f} {what}: {f['t'][:90]}")
            if f.get("block"):
                print(f"    LaTeX:    {f['block']['ts'][:400]}\n    Paged.js: {f['block']['paged'][:400]}")
            if "--images" in sys.argv:
                images(d, ts, paged, f["pg"]); print(f"    images: {d}/{{ts,paged,overlay}}-{f['pg']}.png")
    if total:
        print(f"mean score {sum(total) / len(total):.3f}")


if __name__ == "__main__":
    main()
