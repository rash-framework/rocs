"""arXiv HTML (LaTeXML) -> RASH, and the paper's references as data.
   python3 -m evaluation.corpus.html2rash [id ...]   every arXiv paper of data/corpus/ (the folders with an index.html; or the given ids): writes <paper>/rash.html,
                                                    data/corpus-arxiv-references.json and prints one row per paper
Same RASH as tex2rash writes (head metas, doc-abstract, nested <section><h1>, <span role="math"> with the TeX, doc-bibliography, doc-endnotes).
Reads LaTeXML's classes (ltx_*); a paper whose conversion failed in arXiv's own build (ltx_ERROR, no title, no bibliography) is flagged, not repaired.
A figure is content then caption (<table|img|pre> then <figcaption>): Writ's schema is `(image | table | code_block) figcaption`.
Port of the legacy eval/html2rash.ts, byte-identical output: the page is parsed as linkedom (htmlparser2) does, not as a browser does, and the
string handling follows JavaScript (its \\s, trim, ASCII \\d \\w \\b, Math.round, Number()).
shortcut: no theorem/algorithm environments (their paragraphs are kept, their titles dropped), tikz/picture drawings are dropped and counted.
"""
import html, json, math, re, subprocess, sys
from dataclasses import dataclass
from html.entities import html5
from html.parser import HTMLParser

from evaluation.paths import CORPUS, DATA

# ---- JavaScript string semantics ----
S = "\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"  # JS \s (Python's \s differs: \x1c-\x1f, \x85, no \ufeff)
SPACES, EDGES, INVISIBLE = re.compile(f"[{S}]+"), re.compile(f"^[{S}]+|[{S}]+\\Z"), re.compile("[\u200b\u00ad]")  # zero-width space, soft hyphen
TAGS = re.compile(r"<[^>]+>")


def trim(s): return EDGES.sub("", s)
def ws(s): return trim(SPACES.sub(" ", INVISIBLE.sub("", s)))
def esc(s): return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def attr(s): return esc(s).replace('"', "&quot;")
def dashes(s): return re.sub(r"[^A-Za-z0-9_-]", lambda m: "-" * (1 + (ord(m[0]) > 0xFFFF)), s)  # one per UTF-16 unit, as JS
def rid0(s): return re.sub(r"\A[^A-Za-z_]", r"x\g<0>", dashes(s))  # an xsd:ID starts with a letter
def js_round(x): return math.floor(x + 0.5) if math.isfinite(x) else x


def js_number(v):
    """+v of a string: 0 when blank, NaN when not a number."""
    v = trim(v)
    if not v: return 0
    if re.fullmatch("0[xX][0-9a-fA-F]+", v): return float(int(v, 16))
    return float(v) if re.fullmatch(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?|[+-]?Infinity", v) else math.nan


# ---- a DOM as linkedom builds it: htmlparser2's tree rules, one text node per text run and per decoded entity ----
class Node:
    __slots__ = ("type", "tag", "attrs", "kids", "parent", "data")

    def __init__(self, type, tag="", attrs=None, data=""):
        self.type, self.tag, self.attrs, self.kids, self.parent, self.data = type, tag, attrs or {}, [], None, data

    def get(self, k): return self.attrs.get(k)
    def has(self, c): return self.type == 1 and c in SPACES.split(self.attrs.get("class", ""))  # classList

    @property
    def text(self):  # textContent: a comment's is its data, an element's skips comments
        return self.data if self.type != 1 else "".join(d.data for d in self.iter() if d.type == 3)

    def iter(self):  # descendants in document order (querySelectorAll)
        for k in self.kids:
            yield k
            if k.type == 1: yield from k.iter()

    def all(self, pred): return [d for d in self.iter() if d.type == 1 and pred(d)]
    def first(self, pred): return next((d for d in self.iter() if d.type == 1 and pred(d)), None)

    def next_element(self):
        sibs = self.parent.kids
        return next((x for x in sibs[sibs.index(self) + 1:] if x.type == 1), None)


VOID = {"area", "base", "basefont", "br", "col", "command", "embed", "frame", "hr", "img", "input", "isindex", "keygen", "link", "meta", "param",
        "source", "track", "wbr"}
FORM = {"input", "option", "optgroup", "select", "button", "datalist", "textarea"}
IMPLIES_CLOSE = {"tr": {"tr", "th", "td"}, "th": {"th"}, "td": {"thead", "th", "td"}, "body": {"head", "link", "script"}, "li": {"li"},
                 "option": {"option"}, "optgroup": {"optgroup", "option"}, "dd": {"dd", "dt"}, "dt": {"dd", "dt"}, "rt": {"rt", "rp"},
                 "rp": {"rt", "rp"}, "tbody": {"thead", "tbody"}, "tfoot": {"thead", "tbody"}}
IMPLIES_CLOSE |= {t: FORM for t in ("select", "input", "output", "button", "datalist", "textarea")}
IMPLIES_CLOSE |= {t: {"p"} for t in "p h1 h2 h3 h4 h5 h6 address article aside blockquote details div dl fieldset figcaption figure footer form hr "
                  "main nav ol pre section table ul".split()}
FOREIGN, INTEGRATION = {"math", "svg"}, {"mi", "mo", "mn", "ms", "mtext", "annotation-xml", "foreignobject", "desc", "title"}


class Builder(HTMLParser):
    """htmlparser2's Parser (HTML mode) on top of html.parser's tokens, appending as linkedom does."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.doc = self.node = Node(9)
        self.stack, self.foreign, self.run = [], [False], []  # stack and foreign: innermost first, as htmlparser2

    # text: plain chunks of one run join; a decoded entity is a node of its own
    def flush(self):
        if self.run: self.append(Node(3, data="".join(self.run)))
        self.run = []

    def handle_data(self, d): self.run.append(d)
    def handle_entityref(self, name): self.entity(html5.get(name + ";"), f"&{name};")
    def handle_charref(self, name): self.entity(html.unescape(f"&#{name};"), f"&#{name};")

    def entity(self, char, raw):
        if char is None: return self.run.append(raw)
        self.flush()
        self.append(Node(3, data=char))

    def handle_comment(self, d): self.flush(); self.append(Node(8, data=d))
    def unknown_decl(self, d): self.flush(); self.append(Node(8, data=f"[{d}]]") if d.startswith("CDATA[") else None)
    def handle_decl(self, d): self.flush()
    def handle_pi(self, d): self.flush()

    def append(self, n):
        if n: n.parent = self.node; self.node.kids.append(n)
        return n

    def onclose(self): self.node = self.node.parent

    def open(self, name, attrs):  # emitOpenTag
        while self.stack and self.stack[0] in IMPLIES_CLOSE.get(name, ()):
            self.stack.pop(0); self.onclose()
        if name not in VOID:
            self.stack.insert(0, name)
            if name in FOREIGN: self.foreign.insert(0, True)
            elif name in INTEGRATION: self.foreign.insert(0, False)
        el = Node(1, name, {})
        for k, v in attrs: el.attrs.setdefault(k, "" if v is None else v)
        self.node = self.append(el)
        if name in VOID: self.onclose()

    def handle_starttag(self, name, attrs): self.flush(); self.open(name, attrs)

    def handle_startendtag(self, name, attrs):
        self.flush(); self.open(name, attrs)
        if self.foreign and self.foreign[0] and self.stack and self.stack[0] == name: self.stack.pop(0); self.onclose()

    def handle_endtag(self, name):
        self.flush()
        if (name in FOREIGN or name in INTEGRATION) and self.foreign: self.foreign.pop(0)
        if name in VOID:
            if name == "br": self.open("br", [])
        elif name in self.stack:
            for _ in range(self.stack.index(name) + 1): self.stack.pop(0); self.onclose()
        elif name == "p": self.open("p", []); self.stack.pop(0); self.onclose()


def parse(page):
    b = Builder()
    b.feed(page); b.close(); b.flush()
    return b.doc


# ---- the conversion ----
# A figure LaTeXML drew itself (TikZ, inline SVG) has no image file: a placeholder keeps it a figure (RASH counts a figure with a <pre> as a listing).
PLACEHOLDER = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
KW = re.compile(f"^[{S}]*(Key ?words|Index Terms)[{S}]*[:.]", re.I | re.A)
KW_STRIP = re.compile(f"^[{S}]*(Key ?words|Index Terms)[{S}]*[:.]?", re.I | re.A)
DATE = re.compile(f"^[0-9]{{1,2}}[{S}]+\\w+[{S}]+[0-9]{{4}}\\Z|^\\w+[{S}]+[0-9]{{1,2}},?[{S}]+[0-9]{{4}}\\Z"
                  "|^[0-9]{4}-[0-9][0-9]-[0-9][0-9]\\Z", re.A)
NAME_SPLIT = re.compile(f"[{S}]*(?:,|;|\\band\\b|&)[{S}]*", re.A)
DOI = re.compile(f'\\b10\\.[0-9]{{4,9}}/[^{S}"<>]+', re.A)
BLOCKY = re.compile(r"(div|p|ul|ol|table|figure|section|blockquote|pre|dl)\Z")
HEADING = re.compile(r"h[1-6]\Z")
SECTION_CLASS = re.compile(r"ltx_(sub)*section|ltx_appendix|ltx_paragraph")


@dataclass
class Result:
    rash: str
    refs: list  # {key, label, text, doi?, url?}: the bibliography as LaTeXML printed it
    flags: list
    missing_citations: list
    stats: dict


def html_to_rash(page, merge=None):
    """merge(srcs, key) -> src: stacks a figure's panels into one picture; without it the first panel stands for them (flagged)."""
    used = set()

    def rid(s):  # ids are unique in RASH (an href to an id is made with rid0)
        k, i = rid0(s), 1
        while k in used and not s.startswith("bib") and not s.startswith("fn-"):
            i += 1; k = f"{rid0(s)}-{i}"
        used.add(k)
        return k

    doc = parse(page)
    flags, notes, acks, missing = [], [], [], {}
    n_ = dict(pictures=0, math=0, figures=0, tables=0, sections=0)
    kids = lambda n: n.kids
    has = lambda n, c: n.has(c)
    cls = lambda c: lambda e: e.has(c)
    tag = lambda t: lambda e: e.tag == t
    tabular = lambda e: e.tag == "table" and e.has("ltx_tabular")

    # ---- inline ----
    def inl(n):
        if n.type == 3: return esc(SPACES.sub(" ", INVISIBLE.sub("", n.data)))
        if n.type != 1: return ""
        t, c = n.tag, n.has
        if c("ltx_ERROR") or c("ltx_tag") or c("ltx_note_mark") or c("ltx_rdf") or c("ltx_nodisplay") or t in ("script", "style"): return ""
        if t == "math":
            n_["math"] += 1
            return f'<span role="math">{esc(n.get("alttext") or "")}</span>'
        if c("ltx_note"):  # a footnote: a call here, the text in the endnotes
            if c("ltx_note_frontmatter"): return ""
            body = n.first(cls("ltx_note_content"))
            if not body: return ""
            k = len(notes) + 1
            notes.append(trim("".join(inl(x) for x in kids(body) if not has(x, "ltx_note_mark") and not has(x, "ltx_note_type"))))
            return f'<a href="#fn-{k}">{k}</a>'
        if c("ltx_missing_citation"): missing[ws(n.text)] = 1; return esc(ws(n.text))
        if t == "a":
            h, inner = n.get("href") or "", "".join(map(inl, kids(n)))
            if h.startswith("#"): return f'<a href="#{rid0(h[1:])}">{inner}</a>'
            return f'<a href="{attr(h)}">{inner}</a>' if re.match(r"https?:|mailto:", h) else inner
        if t == "img":
            alt = n.get("alt")
            return f'<img src="{attr(n.get("src"))}" alt="{attr("" if alt == "Refer to caption" else alt or "")}"/>' if n.get("src") else ""
        if t == "object" and re.search(r"\.svg\Z", n.get("data") or ""):  # arXiv draws many figures as external SVG; fetch_arxiv rasterises them
            return f'<img src="{attr(n.get("data"))}.png" alt=""/>'
        if t == "br": return " "
        if c("ltx_picture") or c("ltx_tikzmatrix") or t == "svg": n_["pictures"] += 1; return ""
        inner = "".join(map(inl, kids(n)))
        if not trim(inner): return inner
        if t in ("em", "i") or c("ltx_emph") or c("ltx_font_italic"): return f"<em>{inner}</em>"
        if t in ("strong", "b") or c("ltx_font_bold"): return f"<strong>{inner}</strong>"
        if t == "code" or c("ltx_font_typewriter"): return f"<code>{inner}</code>"
        if t == "sup" or c("ltx_sup"): return f"<sup>{inner}</sup>"
        if t == "sub" or c("ltx_sub"): return f"<sub>{inner}</sub>"
        return inner

    def text(n): return ws("".join(x.text for x in kids(n) if not has(x, "ltx_note") and not has(x, "ltx_tag")))
    def inline(n): return trim("".join(map(inl, kids(n))))

    # ---- blocks ----
    def table(t):
        rows = []
        for tr in t.all(tag("tr")):
            cells = []
            for c in kids(tr):
                if c.tag not in ("td", "th"): continue
                a = "".join(f' {k}="{c.get(k)}"' for k in ("colspan", "rowspan") if js_number(c.get(k) if c.get(k) is not None else "1") > 1)
                cells.append(f"<th{a}>{inline(c)}</th>" if c.tag == "th" else f"<td{a}><p>{inline(c)}</p></td>")  # RASH: td holds blocks, th inline
            if cells: rows.append(f"<tr>{''.join(cells)}</tr>")
        return f"<table>{''.join(rows) or '<tr><td><p></p></td></tr>'}</table>"

    def caption(f):  # RASH figures always end with a caption (it may be empty)
        c = f.first(tag("figcaption"))
        return f"<figcaption>{inline(c) if c else ''}</figcaption>"

    def id_or(n, fallback): return n.get("id") if n.get("id") is not None else fallback

    consumed = set()

    def block(n):
        if id(n) in consumed: return ""
        if n.type == 3: return f"<p>{inl(n)}</p>" if ws(n.data) else ""
        if n.type != 1: return ""
        t, c = n.tag, n.has
        if c("ltx_ERROR") or c("ltx_rdf") or c("ltx_nodisplay") or t in ("script", "style"): return ""
        if c("ltx_picture") or c("ltx_tikzmatrix") or t == "svg": n_["pictures"] += 1; return ""
        if c("ltx_equation") or c("ltx_equationgroup") or c("ltx_eqn_table"):
            ms = [m.get("alttext") for m in n.all(tag("math")) if m.get("alttext")]
            n_["math"] += len(ms)
            if not ms: return ""
            tex = f"\\begin{{aligned}} {' \\\\ '.join(ms)} \\end{{aligned}}" if len(ms) > 1 else ms[0]
            return f'<figure id="{rid(id_or(n, f"eq-{n_["math"]}"))}"><p><span role="math">{esc(tex)}</span></p></figure>'  # RASH formula box
        if c("ltx_itemize") or c("ltx_enumerate") or c("ltx_description") or t in ("ul", "ol"):
            li = [f"<li>{''.join(block(y) for y in kids(x) if not has(y, 'ltx_tag')) or f'<p>{inl(x)}</p>'}</li>" for x in kids(n) if x.tag == "li"]
            lt = "ol" if c("ltx_enumerate") or t == "ol" else "ul"
            return f"<{lt}>{''.join(li)}</{lt}>" if li else ""
        if t == "dl":
            out = []
            for x in kids(n):
                if x.tag == "dt": out.append(f"<li><p><strong>{inline(x)}</strong></p>")
                elif x.tag == "dd": out.append(f"{''.join(map(block, kids(x)))}</li>")
            return f"<ul>{''.join(out)}</ul>"
        if t == "figure" and (c("ltx_table") or any(tabular(x) or (x.has("ltx_inline-block") and any(map(tabular, kids(x)))) for x in kids(n))):
            n_["tables"] += 1
            tb, nxt = n.first(tabular), n.next_element()
            # LaTeXML sometimes closes the figure after its caption and puts the table in the next block (\captionof, p-columns): take that one
            if not tb and nxt and id(nxt) not in consumed:
                tb = nxt.first(tabular)
                if tb: consumed.add(id(nxt))
            if not tb: return f"<p>{inline(n.first(tag('figcaption')) or n)}</p>"  # no table anywhere: a caption alone would be read as a listing
            return f'<figure id="{rid(id_or(n, f"tab-{n_["tables"]}"))}">{table(tb)}{caption(n)}</figure>'
        if t == "figure":
            n_["figures"] += 1
            panels = [i.get("src") if i.get("src") is not None else f"{i.get('data')}.png" if re.search(r"\.svg\Z", i.get("data") or "") else ""
                      for i in n.all(lambda e: e.tag in ("img", "object"))]
            panels = [p for p in panels if p]
            # RASH: a figure holds one image. Panels are stacked into one picture when the caller can (merge), else the first stands for them.
            # shortcut: LaTeXML's width is in px with \linewidth = 476 (the article class); another text width gets a slightly wrong share.
            img = n.first(tag("img"))
            px = js_number(img.get("width") if img and img.get("width") is not None else "0") if len(panels) == 1 else 0
            pct = min(100, js_round(px / 4.76)) if px == px else px
            src = merge(panels, id_or(n, f"fig-{n_['figures']}")) if len(panels) > 1 and merge else panels[0] if panels else ""
            imgs = f'<p><img src="{attr(src)}"{f" style=\"width:{pct}%\"" if pct >= 20 else ""} alt=""/></p>' if panels else ""
            if len(panels) > 1 and not merge: flags.append(f"panels-dropped:{len(panels) - 1}")
            if not imgs and n.first(tabular):  # a figure holding a table
                n_["tables"] += 1
                return f'<figure id="{rid(id_or(n, f"tab-{n_["tables"]}"))}">{table(n.first(tabular))}{caption(n)}</figure>'
            listing = n.first(lambda e: e.has("ltx_listing") or e.has("ltx_verbatim"))
            if not imgs and listing:  # a listing: code, then caption
                return f'<figure id="{rid(id_or(n, f"lst-{n_["figures"]}"))}">{block(listing)}{caption(n)}</figure>'
            if n.first(lambda e: e.tag == "svg" or e.has("ltx_picture") or e.has("ltx_tikzmatrix")): n_["pictures"] += 1
            body = imgs or f'<p><img src="{PLACEHOLDER}" alt="(drawing not converted)"/></p>'
            return f'<figure id="{rid(id_or(n, f"fig-{n_["figures"]}"))}">{body}{caption(n)}</figure>'
        if t == "table":  # RASH has no table outside a figure
            if n.get("id") is None: n_["tables"] += 1
            return f'<figure id="{rid(id_or(n, f"tab-{n_["tables"]}"))}">{table(n)}<figcaption></figcaption></figure>'
        if c("ltx_listing") or c("ltx_verbatim") or t == "pre":
            code = "\n".join(l.text.replace("\u200b", "") for l in n.all(cls("ltx_listingline"))) or trim(n.text)
            return f"<pre><code>{esc(code)}</code></pre>"
        if t == "blockquote" or c("ltx_quote"): return f"<blockquote>{''.join(map(block, kids(n))) or f'<p>{inl(n)}</p>'}</blockquote>"
        if t == "p": return f"<p>{h}</p>" if (h := inline(n)) else ""
        if HEADING.match(t) or c("ltx_title") or c("ltx_tag") or t == "nav": return ""
        if c("ltx_acknowledgements"): acks.append(section(n)); return ""  # LaTeXML nests them in the last section; RASH has them after all sections
        if t == "section" or any(map(c, ("ltx_section", "ltx_subsection", "ltx_subsubsection", "ltx_paragraph", "ltx_appendix"))): return section(n)
        if not any(x.type == 1 and BLOCKY.match(x.tag) for x in kids(n)): return f"<p>{h}</p>" if (h := inline(n)) else ""
        return "".join(map(block, kids(n)))

    def section(n):
        head = next((x for x in kids(n) if HEADING.match(x.tag) and has(x, "ltx_title")), None)
        title = ws(TAGS.sub("", "".join(map(inl, kids(head))))) if head else ""
        role = ' role="doc-acknowledgements"' if has(n, "ltx_acknowledgements") else ' role="doc-appendix"' if has(n, "ltx_appendix") else ""
        n_["sections"] += 1
        h = (inline(head) if head else "") or esc(title or ("Acknowledgments" if has(n, "ltx_acknowledgements") else "Untitled"))
        sid = rid(id_or(n, f"sec-{n_['sections']}"))
        body = "".join(block(x) for x in kids(n) if x is not head) or "<p></p>"  # RASH: a section is a heading and at least one block
        return f'<section id="{sid}"{role}><h1>{h}</h1>{body}</section>'

    def tabular_authors(a, n):
        """\\author{\\begin{tabular}...}: a row of names, then rows of e-mails or affiliations under them, column by column; a full-width cell
        belongs to every author of the table. [(name, [emails], [affiliations])], or None when the creator is not a table."""
        t = (a.first(cls("ltx_personname")) or a).first(cls("ltx_tabular"))
        if not t or len(t.first(cls("ltx_tr")).all(cls("ltx_td"))) < 2: return None  # a one-column table is a letter built in TeX (S, with a comma accent)
        out, cols, under = [], [], False  # under: the last row was names, so a plain row below them is their affiliations
        for r in t.all(cls("ltx_tr")):
            cells = [ws(text(c)) for c in r.all(cls("ltx_td"))]
            if len(cells) == 1 and r.first(cls("ltx_colspan")) and out:
                for o in out: o[2].append(cells[0])
            elif cols and (under or any("@" in c for c in cells)):
                for j, c in enumerate(cells):
                    if c and j < len(cols): cols[j][1 if "@" in c else 2].append(c)
            else:
                cols = [(c, [], []) for c in cells if c]; out += cols
                under = True; continue
            under = False
        return out or None

    # ---- head: title, authors, keywords ----
    root = doc.first(lambda e: e.tag == "article" and e.has("ltx_document")) or doc.first(tag("body")) or doc
    title_el = root.first(lambda e: e.tag == "h1" and e.has("ltx_title_document"))
    title = text(title_el) if title_el else ""
    if not title or title == "Untitled Document": flags.append("no-title")
    head, affs = [f"<title>{esc(title)}</title>"], []

    def aff(a, n):
        if a not in affs: affs.append(a)
        head.append(f'<link about="#author_{n}" property="schema:affiliation" href="#aff_{affs.index(a) + 1}"/>')

    # No \author block: the byline is centred paragraphs right after the title (names, affiliation, date) and a "Keywords:" paragraph.
    logical = None if root.first(cls("ltx_creator")) else root.first(cls("ltx_logical-block"))
    loose = [s for s in map(text, logical.all(tag("p"))) if s] if logical else []
    kw_para = next((x for x in kids(root) if KW.search(x.text)), None)
    names = [trim(re.sub(r"[0-9*†‡§¶]+\Z", "", s)) for l in loose[:1] for s in NAME_SPLIT.split(l)]
    for i, name in enumerate(filter(None, names)):
        head.append(f'<meta about="#author_{i + 1}" name="dc.creator" content="{attr(name)}"/>')
        for a in loose[1:]:
            if not DATE.search(a): aff(a, i + 1)
    n = 0
    for a in root.all(lambda e: e.has("ltx_creator") and e.has("ltx_role_author") and ancestor_has(e, "ltx_authors")):
        if grid := tabular_authors(a, n):
            for name, emails, af in grid:
                n += 1
                head.append(f'<meta about="#author_{n}" name="dc.creator" content="{attr(name)}"/>')
                head += [f'<meta about="#author_{n}" property="schema:email" content="{attr(m)}"/>' for m in emails]
                for t in af: aff(t, n)
            continue
        n, name = n + 1, text(a.first(cls("ltx_personname")) or a)
        head.append(f'<meta about="#author_{n}" name="dc.creator" content="{attr(name)}"/>')
        for m in a.all(lambda e: e.has("ltx_contact") and e.has("ltx_role_email")):
            head.append(f'<meta about="#author_{n}" property="schema:email" content="{attr(ws(re.sub(f"^Email:[{S}]*", "", m.text)))}"/>')
        for o in a.all(lambda e: e.tag == "a" and "orcid.org" in (e.get("href") or "")):
            head.append(f'<link about="#author_{n}" property="schema:sameAs" href="{attr(o.get("href"))}"/>')
        for m in a.all(lambda e: e.has("ltx_contact") and e.has("ltx_role_affiliation")):
            if t := ws("".join(x.text for x in kids(m) if not has(x, "ltx_contact_name"))): aff(t, n)
    head += [f'<meta about="#aff_{i + 1}" typeof="schema:Organization" property="schema:name" content="{attr(a)}"/>' for i, a in enumerate(affs)]
    kw = root.first(cls("ltx_keywords")) or kw_para
    for k in re.split("[;,·]", ws(KW_STRIP.sub("", kw.text, count=1))) if kw else []:
        if trim(k): head.append(f'<meta property="prism:keyword" content="{attr(trim(k))}"/>')

    # ---- body ----
    bib_at = -1  # where the bibliography sat among the sections: appendices after it stay after it
    secs, strays, abs_ = [], [], root.first(cls("ltx_abstract"))
    abstract = "".join(block(x) for x in kids(abs_) if not has(x, "ltx_title")) or "<p></p>" if abs_ else ""
    if abs_: abstract = f'<section role="doc-abstract"><h1>Abstract</h1>{abstract}</section>'
    skip = ("ltx_note", "ltx_abstract", "ltx_authors", "ltx_keywords", "ltx_dates", "ltx_title_document", "ltx_classification", "ltx_pubnotes")
    for x in kids(root):
        if has(x, "ltx_bibliography"): bib_at = len(secs); continue
        if any(has(x, k) for k in skip) or x is logical or x is kw_para: continue
        if has(x, "ltx_acknowledgements"): acks.append(section(x))
        elif x.tag == "section" or SECTION_CLASS.search(x.get("class") or ""): secs.append(section(x))
        else: strays.append(block(x))
    # RASH's body is: abstract, sections, acknowledgements, references, appendices, notes. Text before the first section has to be in a section.
    if trim("".join(strays)):
        if bib_at >= 0: bib_at += 1
        secs.insert(0, f'<section id="{rid("front")}"><h1>{esc("Summary" if title else "Untitled")}</h1>{"".join(strays)}</section>')
    if bib_at < 0: bib_at = len(secs)  # no bibliography: every section before the references
    if not secs: secs.append(f'<section id="{rid("empty")}"><h1>Untitled</h1><p></p></section>'); bib_at = 1
    out, after = [s for s in [abstract, *secs[:bib_at], *acks] if s], secs[bib_at:]

    # ---- references: the bibliography as LaTeXML printed it ----
    refs, bib = [], []
    for li in root.all(lambda e: e.tag == "li" and e.has("ltx_bibitem")):
        lab, body = li.first(cls("ltx_tag")), [x for x in kids(li) if has(x, "ltx_bibblock") and not has(x, "ltx_bib_cited")]
        plain = ws(" ".join(b.text for b in body))
        url = next((h for a in li.all(lambda e: e.tag == "a" and (e.get("href") or "").startswith("http")) if (h := a.get("href"))), None)
        doi = DOI.search(url if url is not None else plain)
        ref = {"key": li.get("id") or "", "label": ws(lab.text if lab else ""), "text": plain}
        if doi: ref["doi"] = re.sub(r"[.,;)]+\Z", "", doi[0])
        if url is not None: ref["url"] = url
        refs.append(ref)
        bib.append(f'<li id="{rid(ref["key"])}" role="doc-biblioentry"><p>{" ".join(inline(b) for b in body)}</p></li>')
    if refs: out.append(f'<section role="doc-bibliography"><h1>References</h1><ul>{"".join(bib)}</ul></section>')
    elif missing: flags.append("references-not-in-html")
    out += after
    if notes:
        endnotes = "".join(f'<section role="doc-endnote" id="fn-{i}"><p>{t}</p></section>' for i, t in enumerate(notes, 1))
        out.append(f'<section role="doc-endnotes">{endnotes}</section>')

    if errors := len(root.all(cls("ltx_ERROR"))): flags.append(f"latexml-errors:{errors}")
    if n_["pictures"]: flags.append(f"drawings-dropped:{n_['pictures']}")
    if not n_["sections"]: flags.append("no-sections")
    prefix = "schema: http://schema.org/ prism: http://prismstandard.org/namespaces/basic/2.0/ writ: urn:writ:"
    rash = (f'<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" prefix="{prefix}">\n<head>\n<meta charset="UTF-8"/>\n'
            + "\n".join(head) + "\n</head>\n<body>\n" + "\n".join(out) + "\n</body>\n</html>\n")
    stats = dict(words=len(ws(TAGS.sub(" ", rash)).split(" ")), sections=n_["sections"], figures=n_["figures"], tables=n_["tables"], math=n_["math"],
                 notes=len(notes), refs=len(refs))
    return Result(rash, refs, flags, list(missing), stats)


def ancestor_has(e, c):
    while (e := e.parent) is not None:
        if e.has(c): return True
    return False


def main(ids):
    manifest_file = DATA / "corpus-arxiv-references.json"
    manifest = json.loads(manifest_file.read_text()) if ids and manifest_file.exists() else {}  # some papers: update the others' entries
    ids = ids or sorted(d.name for d in CORPUS.iterdir() if (d / "index.html").exists())
    print("id          words  sec fig tab math note refs  flags")
    for pid in ids:
        d = CORPUS / pid

        def merge(srcs, key):  # stack the panels of a figure into one picture, next to the paper's files
            files = [d / u for u in srcs]
            if not all(f.exists() for f in files): return srcs[0]
            out = f"merged-{dashes(key)}.png"
            args = [f"{f}[0]" for f in files] + ["-background", "white", "-gravity", "center", "-append", str(d / out)]
            subprocess.run(["convert", *args], check=True)
            return out

        r = html_to_rash((d / "index.html").read_bytes().decode("utf-8", "replace"), merge)
        s = r.stats
        (d / "rash.html").write_bytes(r.rash.encode())
        manifest[pid] = {"references": r.refs, "missing_citation_keys": r.missing_citations, "flags": r.flags}
        row = f"{s['words']:5}  {s['sections']:3} {s['figures']:3} {s['tables']:3} {s['math']:4} {s['notes']:4} {s['refs']:4}"
        print(f"{pid}  {row}  {' '.join(r.flags)}")
    manifest_file.write_text(json.dumps(dict(sorted(manifest.items())), indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
