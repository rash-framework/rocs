"""LaTeX sample -> RASH, so the compiler under test and the reference LaTeX start from the same content.

Covers the article subset the official venue samples use (sections, lipsum, cite/ref, lists, figure, table, verbatim, quote, center,
footnotes, .bib). What differs per class is data in the style's venue.json ("tex": see venues.py), not code here: where the front matter
sits, how authors are written, which \\commands become writ:<id>.<field> meta. The ceurart form (\\author[1]{Name}[email=..] with
\\address[1]{..}) is "authors": "bracket"; the body is shared.

A line-for-line port of the legacy eval/tex2rash.ts: the output is the same, byte for byte. The regexes keep JavaScript's meaning
(\\w, \\d and \\b are ASCII there, `$` without the m flag is the end of the string: \\Z here).
shortcut: no macros, no nested environments, \\fbox{\\rule..} figures become figure1.png; extend per venue sample when a new one needs it.
"""

import os
import re
import subprocess

from .. import paths
from ..venues import venues

W = "[A-Za-z0-9_]"  # JavaScript's \w
B = "(?![A-Za-z0-9_])"  # JavaScript's \b after a command name
NOINDENT = rf"^\s*\\noindent{B}\s*"


def props(cls: str = "", **attrs: str) -> str:
    """name="value" for each non-empty value (class first), so f-strings stay free of backslashes for Python 3.11."""
    return "".join(f' {k}="{v}"' for k, v in [("class", cls), *attrs.items()] if v)


def typo(s: str) -> str:
    """TeX's ligatures."""
    s = s.replace("---", "\u2014").replace("--", "\u2013")
    s = re.sub(rf"({W})'(?={W}|\s|\Z)", "\\1\u2019", s)
    return s.replace("``", "\u201c").replace("''", "\u201d").replace("`", "\u2018").replace("'", "\u2019")


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(s: str) -> str:
    return esc(s).replace('"', "&quot;")


def id_(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", s)


def ws(s: str) -> str:
    """Whitespace runs as one space, trimmed."""
    return re.sub(r"\s+", " ", s).strip()


def sub1(pattern: str, repl, s: str) -> str:
    """JavaScript's replace with a non-global regex: the first match, the replacement taken literally."""
    return re.sub(pattern, repl if callable(repl) else lambda _: repl, s, count=1)


def js_num(x: float) -> str:
    """A number as JavaScript prints it."""
    return str(int(x)) if x == int(x) else repr(x)


def char(s: str, i: int) -> str:
    return s[i] if 0 <= i < len(s) else ""


def group(s: str, i: int) -> int:
    """The index of the brace closing the group that opens at s[i]."""
    d, j = 0, i
    while j < len(s):
        if s[j] == "\\":
            j += 1
        elif s[j] == "{":
            d += 1
        elif s[j] == "}":
            d -= 1
            if d == 0:
                return j
        j += 1
    raise ValueError("unbalanced braces")


def arg(s: str, cmd: str) -> str:
    i = s.find(f"\\{cmd}{{")
    if i < 0:
        return ""
    o = i + len(cmd) + 1
    return s[o + 1 : group(s, o)]


def flat(s: str) -> str:
    p = None
    while p != s:
        p, s = s, re.sub(r"\\(?:orgdiv|orgname|orgaddress|street|postcode|state|country)\{([^{}]*)\}", r"\1", s)
    return s


VERBATIM = r"(\\begin\{(?:verbatim|lstlisting)\}[\s\S]*?\\end\{(?:verbatim|lstlisting)\})"


def nv(s: str, f) -> str:
    """f on the text outside verbatim blocks."""
    return "".join(p if i % 2 else f(p) for i, p in enumerate(re.split(VERBATIM, s)))


def unwrap(s: str) -> str:
    p = None
    while p != s:
        p, s = s, re.sub(r"\\(?:textit|underline|textbf|emph)\{([^{}]*)\}", r"\1", s)
    return ws(s)


def read(path) -> str:
    with open(path, encoding="utf8", newline="") as f:
        return f.read()


def sibling(tex_path: str, name: str) -> str:
    return sub1(r"[^/]*\Z", name, tex_path)


def tex_to_rash(tex_path: str, style: str) -> str:
    src = re.sub(r"(^|[^\\])%.*$", r"\1", read(tex_path), flags=re.M)
    parts = src.split("\\begin{document}")
    pre0, rest = parts[0], parts[1]
    # "frontAfterBegin" (ceurart): \title, \author, \address... come after \begin{document}, before \maketitle: they are the head, read
    # from there and taken out of the body.
    v = venues().get(style)
    cfg = v.tex if v else {}
    ceur, cut = cfg.get("authors") == "bracket", rest.find("\\maketitle")
    front = rest[:cut] if cfg.get("frontAfterBegin") and cut >= 0 else ""
    pre = sub1(r"\\title\[[^\]]*\]", "\\title", pre0 + front)  # the short title is not the title
    if front:
        cmds = cfg.get("frontCommands")
        for cmd in cmds if cmds is not None else ["title", "tnotetext", "address", "cortext", "fntext", "author", *cfg.get("fields", {}).values()]:
            i = front.find(f"\\{cmd}")
            while i >= 0:
                j = i + len(cmd) + 1
                if char(front, j) == "[":
                    j = front.find("]", j) + 1
                if char(front, j) != "{":
                    i = front.find(f"\\{cmd}", j)
                    continue
                j = group(front, j) + 1
                if cmd == "author" and char(front, j) == "[":
                    j = front.find("]", j) + 1
                front = front[:i] + front[j:]
                i = front.find(f"\\{cmd}", i)
    front = re.sub(r"\\(?:tnotemark|cormark|fnmark)\[[^\]]*\]", "", front)
    ltd = subprocess.run(["kpsewhich", "lipsum.ltd.tex"], capture_output=True, text=True, check=True).stdout.strip()
    lipsum = [ws(m[1]) for m in re.finditer(r"\\NewLipsumPar\{%[^\n]*\n([\s\S]*?)\}%", read(ltd))]
    whole = front + rest[cut:] if front else rest
    body = whole[: whole.rfind("\\end{document}")]
    body = re.sub(r"^[ \t]*\\maketitle[ \t]*$", "", body, flags=re.M)
    body = re.sub(r"\\begin\{math\}([\s\S]*?)\\end\{math\}", lambda m: "$" + m[1].strip() + "$", body)
    body = sub1(r"(?m)^\\appendix\s*$(?![\s\S]*^\\appendix\s*$)", "\\appendixmark", body)
    body = re.sub(r"^\\(?:cormark|fnmark)\[[^\]]*\]\s*$", "", body, flags=re.M)

    def layout(x: str) -> str:  # layout-only commands, a minipage that only sets a width, appendices as an \appendix
        x = re.sub(rf"\\(?:medskip|smallskip|bigskip|clearpage|newpage){B}", "", x)
        x = re.sub(r"\\(?:vspace|hspace)\*?\{[^}]*\}", "", x)
        x = re.sub(r"\\begin\{minipage\}\{[^}]*\}|\\end\{minipage\}|\\lstset\{[^}]*\}", "", x)
        x = sub1(r"\\begin\{appendices\}", "\n\\appendixmark\n", x)
        x = sub1(r"\\end\{appendices\}", "", x)
        return re.sub(r"\\(?:tabcolsep|arrayrulewidth)=\S+", "", x)

    body = nv(body, layout)
    # author-year labels of an inline thebibliography
    biblab = {m[3]: {"a": m[1].strip(), "y": m[2]} for m in re.finditer(r"\\bibitem\[([^\]]*?)\(([^)]*)\)[^\]]*\]\{([^}]*)\}", body)}

    # OUP: \abstract{..} is a macro, and the front matter has commands that are only data (journal, dates, key messages):
    # "metaCommands": { name: number of braced arguments }.
    def take(s0: str, cmd: str, n: int):
        """The first \\cmd[opt]{a}{b}.. in s0: its pieces and the text without it."""
        m = re.search(rf"\\{cmd}(?![A-Za-z])", s0)
        if not m:
            return None
        i = m.start()
        j, opt = i + len(cmd) + 1, ""
        if char(s0, j) == "[":
            e = s0.find("]", j)
            opt, j = s0[j + 1 : e], e + 1
        args = []
        for _ in range(n):
            while re.fullmatch(r"\s", char(s0, j)):
                j += 1
            if char(s0, j) != "{":
                break
            e = group(s0, j)
            args.append(s0[j + 1 : e])
            j = e + 1
        return opt, args, s0[:i] + s0[j:]

    metas: list[str] = []
    mc = list(cfg.get("metaCommands", {}).items())
    if mc:
        abs_m = take(body, "abstract", 1)
        if abs_m and not re.search(r"\\begin\{abstract\}", body):
            body = f"\\begin{{abstract}}{abs_m[1][0] if abs_m[1] else 'undefined'}\\end{{abstract}}\n" + abs_m[2]
        for cmd, n in mc:
            t = take(body, cmd, n)
            while t:
                opt, args, body = t
                content = "|".join(x for i, x in enumerate([opt, *args]) if i or x)
                metas.append(f'<meta property="writ:{style}.{cmd}" content="{attr(ws(typo(flat(content))))}"/>')
                t = take(body, cmd, n)

        def keywords(m) -> str:  # \keywords[Abbreviations]{..}: a second keyword list with its own label
            metas.append(f'<meta property="writ:{style}.keywords-{m[1].lower()}" content="{attr(m[2].strip())}"/>')
            return ""

        body = re.sub(r"\\keywords\[([^\]]*)\]\{([^{}]*)\}", keywords, body)

    # ---- head ----
    title_arg = arg(pre, "title")
    thanks = arg(title_arg, "thanks")
    title = unwrap(title_arg.replace(f"\\thanks{{{thanks}}}", "", 1))
    # ceurart: \author[affiliation numbers]{Name}[options] and \address[n]{text}
    groups = [] if ceur else [[ln for ln in (x.strip() for x in g.split("\\\\")) if ln] for g in re.split(r"\\And|\\AND", arg(pre, "author"))]
    head = [f"<title>{esc(title)}</title>"]
    n = 0
    if ceur:

        def after(i: int) -> str:  # what follows an \author up to the next one: its marks
            e = pre.find("\\author", i)
            return pre[i:] if e < 0 else pre[i:e]

        for m in re.finditer(r"\\author\[([^\]]*)\]\{((?:[^{}]|\{[^{}]*\})*)\}(?:\[([\s\S]*?)\])?", pre):
            n += 1
            tail, opts = after(m.end()).split("\\address")[0], m[3] or ""
            marks = ["*" for x in m[1].split(",") if re.search(r"\\ast|\*", x)]
            marks += [x for x in ["*" if re.search(r"\\cormark\[", tail) else "", "\u2020" if re.search(r"\\fnmark\[", tail) else ""] if x]
            if marks:
                head.append(f'<meta about="#author_{n}" property="writ:{style}.marks" content="{",".join(marks)}"/>')
            email = re.search(r"email=([^,\s\]]+)", opts)
            orcid = re.search(r"orcid=([^,\s\]]+)", opts) or re.search(r"\\ORCID\{([^}]*)\}", m[2])
            url = re.search(r"url=([^,\s\]]+)", opts)
            creator = sub1(r"\\ORCID\{[^}]*\}", "", m[2]).strip()
            head.append(f'<meta about="#author_{n}" name="dc.creator" content="{attr(creator)}"/>')
            if email:
                head.append(f'<meta about="#author_{n}" property="schema:email" content="{attr(email[1])}"/>')
            if orcid:
                head.append(f'<link about="#author_{n}" property="schema:sameAs" href="https://orcid.org/{attr(orcid[1])}"/>')
            if url:
                head.append(f'<link about="#author_{n}" property="schema:sameAs" href="{attr(url[1])}"/>')
            for a in m[1].split(","):
                if re.fullmatch(r"\s*[0-9]+\s*", a):
                    head.append(f'<link about="#author_{n}" property="schema:affiliation" href="#aff_{a.strip()}"/>')
        for m in re.finditer(r"\\address\[([0-9]+)\]\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", pre):
            head.append(f'<meta about="#aff_{m[1]}" typeof="schema:Organization" property="schema:name" content="{attr(typo(ws(flat(m[2]))))}"/>')
        for prop, cmd in cfg.get("fields", {}).items():
            if v := arg(pre, cmd):
                head.append(f'<meta property="writ:{style}.{prop}" content="{attr(typo(ws(v)))}"/>')
        for cmd in ("cortext", "fntext"):
            if m := re.search(rf"\\{cmd}\[[0-9]+\]\{{([^}}]*)\}}", pre):
                head.append(f'<meta property="writ:{style}.{cmd}" content="{attr(typo(m[1].strip()))}"/>')
    for gi, g in enumerate(groups):
        tt = next((ln for ln in g if ln.startswith("\\texttt")), "")
        email = re.sub(r"\\([{}])", r"\1", arg(tt, "texttt"))  # the sample's line as printed, braces included
        lines = [ln for ln in g[1:] if not ln.startswith("\\texttt")]
        for name in (x.strip() for x in g[0].split(",")):
            if not name:
                continue
            n += 1
            head.append(f'<meta about="#author_{n}" name="dc.creator" content="{attr(name)}"/>')
            if email and name == g[0].split(",")[0].strip():
                head.append(f'<meta about="#author_{n}" property="schema:email" content="{attr(email)}"/>')
            head.append(f'<link about="#author_{n}" property="schema:affiliation" href="#aff_{gi + 1}"/>')
        aff = attr("\n".join(lines)).replace("\n", "&#10;")
        head.append(f'<meta about="#aff_{gi + 1}" typeof="schema:Organization" property="schema:name" content="{aff}"/>')
    kw_env = re.search(r"\\begin\{keywords\}([\s\S]*?)\\end\{keywords\}", body)
    kw = kw_env[1] if kw_env else arg(body, "keywords")
    body = body.replace(kw_env[0], "", 1) if kw_env else body.replace(f"\\keywords{{{kw}}}", "", 1)
    for k in re.split(r"\\and|\\sep", kw):
        if k.strip():
            head.append(f'<meta property="prism:keyword" content="{attr(ws(k))}"/>')
    head += [*metas, f'<meta property="writ:style" content="{style}"/>']
    _ = arg(pre, "tnotetext") or arg(pre, "tnotetext[1]")  # unused, but it raises on unbalanced braces as the TS does
    if thanks:
        head.append(f'<meta property="writ:cite" content="{attr(unwrap(thanks))}"/>')
    elif ceur:
        if t := re.search(r"\\tnotetext\[[0-9]+\]\{((?:[^{}]|\{[^{}]*\})*)\}", pre):
            head.append(f'<meta property="writ:cite" content="{attr(unwrap(t[1]))}"/>')

    # ---- numbering and citation order, before any text is written ----
    num: dict[str, str] = {}
    cited: list[str] = []
    c, f = [0, 0, 0], {"figure": 0, "table": 0}
    last = ""
    scan = re.sub(r"\\begin\{(verbatim|lstlisting)\}[\s\S]*?\\end\{\1\}|\\verb([^a-zA-Z*\s]).*?\2", "", body)
    for m in re.finditer(
        r"\\(section|subsection|subsubsection)(\*?)\{|\\begin\{(?:sideways)?(figure|table)\*?\}|\\label\{([^}]*)\}|\\cite[pt]?\{([^}]*)\}", scan
    ):
        if m[1] and not m[2]:
            lv = ["section", "subsection", "subsubsection"].index(m[1])
            c[lv] += 1
            c[lv + 1 :] = [0] * (2 - lv)
            last = ".".join(map(str, c[: lv + 1]))
        elif m[3]:
            f[m[3]] += 1
            last = str(f[m[3]])
        elif m[4]:
            num[m[4]] = last
        elif m[5]:
            for k in m[5].split(","):
                if k.strip() not in cited:
                    cited.append(k.strip())
    notes: list[str] = []
    thm: dict[str, int] = {}
    eq = 0  # an equation environment is numbered, which RASH expresses with an id

    def txt(s: str) -> str:
        return typo(esc(s))

    inline_re = re.compile(
        "|".join(
            [
                r"(?:(?P<kind>Section|Figure|Table)[ ~])?\\ref\{(?P<ref>[^}]*)\}",
                r"\\lipsum\[(?P<lip>[0-9]+)\]",
                r"\\(?P<cm>cite[pt]?)\{(?P<cite>[^}]*)\}",
                r"\\verb(?P<vd>[^a-zA-Z*\s])(?P<verb>.*?)(?P=vd)",
                r"\\url\{(?P<url>[^}]*)\}",
                r"\\href\{(?P<href>[^}]*)\}\{(?P<hrefText>(?:[^{}]|\{[^{}]*\})*)\}",
                r"\\footnote\{(?P<fn>(?:[^{}]|\{[^{}]*\})*)\}",
                r"\\(?P<fmt>textbf|textit|emph)\{(?P<fmtText>[^{}]*)\}",
                r"\{\\(?P<sw>itshape|em)\s+(?P<swText>[^{}]*)\}",
                r"\\texttt\{(?P<tt>(?:[^{}]|\{[^{}]*\})*)\}",
                r"\\\$(?P<dollar>)",
                r"\$\^\{(?P<sup>[^{}$]*)\}\$",
                r"\$(?P<math>[^$]*)\$",
                r"\\(?P<logo>LaTeX|TeX)(?:\{\})?",
                rf"\\(?P<ch>dots|ldots|O|newline|break|sep|upshape|medskip){B}\s*",
                r"\\(?P<sym>[&%_ ])",
                r"(?P<tilde>~)",
            ]
        )
    )
    chars = {"dots": "\u2026", "ldots": "\u2026", "O": "\u00d8", "newline": "<br/>", "break": "<br/>", "sep": ", ", "upshape": "", "medskip": ""}

    def cite_ay(cm: str, ks: list[str]) -> str:
        if cm == "citep":
            return (
                "("
                + "; ".join(
                    f'<a href="#{id_(k)}">{esc(biblab[k]["a"] if k in biblab else k)}, {biblab[k]["y"] if k in biblab else ""}</a>' for k in ks
                )
                + ")"
            )
        return "; ".join(f'<a href="#{id_(k)}">{esc(biblab[k]["a"] if k in biblab else k)} ({biblab[k]["y"] if k in biblab else ""})</a>' for k in ks)

    def piece(g: dict) -> str:
        if g["ref"]:
            return f'<a href="#{id_(g["ref"])}">{g["kind"] + " " if g["kind"] else ""}{num.get(g["ref"], "?")}</a>'
        if g["lip"]:
            i = int(g["lip"]) - 1
            if not 0 <= i < len(lipsum):
                raise TypeError(f"no lipsum paragraph {g['lip']}")
            return esc(lipsum[i])
        if g["cite"] and biblab:
            return cite_ay(g["cm"], [k.strip() for k in g["cite"].split(",")])
        if g["cite"]:
            return ", ".join(
                f'<a href="#{id_(k.strip())}">[{cited.index(k.strip()) + 1 if k.strip() in cited else 0}]</a>' for k in g["cite"].split(",")
            )
        if g["verb"] is not None:
            return f"<code>{esc(g['verb'])}</code>"
        if g["url"]:
            return f'<a href="{attr(g["url"])}">{esc(g["url"])}</a>'
        if g["href"]:
            return f'<a href="{attr(g["href"])}">{txt(g["hrefText"])}</a>'
        if g["fn"]:
            notes.append(inl(g["fn"]))
            return f'<a href="#fn-{len(notes)}">{len(notes)}</a>'
        if g["fmt"]:
            tag = "strong" if g["fmt"] == "textbf" else "em"
            return f"<{tag}>{esc(g['fmtText'])}</{tag}>"
        if g["sw"]:
            return f"<em>{inl(g['swText'])}</em>"
        if g["dollar"] is not None:
            return "$"
        if g["tt"] is not None:
            return "<code>" + esc(re.sub(r"[{}]", "", g["tt"].replace("{\\char'134}", "\\"))) + "</code>"
        if g["sup"] is not None:
            return f"<sup>{esc(g['sup'])}</sup>"
        if g["math"] is not None:
            return f'<span role="math">{esc(g["math"])}</span>'
        if g["logo"]:  # the logo is markup, as the class prints it
            return '<span class="latex">L<sup>a</sup>T<sub>e</sub>X</span>' if g["logo"] == "LaTeX" else '<span class="latex">T<sub>e</sub>X</span>'
        if g["ch"]:
            return chars[g["ch"]]
        return g["sym"] if g["sym"] else " "

    def inl(s: str) -> str:
        out, at = "", 0
        for m in inline_re.finditer(s):
            out += txt(s[at : m.start()])
            at = m.end()
            out += piece(m.groupdict())
        return out + txt(s[at:])

    def par(s: str) -> str:  # \noindent starts a paragraph that is not indented
        ni = ' style="text-indent:0"' if re.match(rf"\s*\\noindent{B}", s) else ""
        return f"<p{ni}>{inl(ws(sub1(NOINDENT, '', s)))}</p>"

    # ---- body ----
    out: list[str] = []
    open_ = 0

    def close(to: int) -> None:
        nonlocal open_
        while open_ > to:
            out.append("</section>")
            open_ -= 1

    def section(level: int, h: str, idv: str, role: str = "") -> None:
        nonlocal open_
        close(level - 1)
        out.append(f'<section id="{id_(idv)}"{props(role=role)}><h1>{inl(h)}</h1>')
        open_ += 1

    def caption(s: str) -> str:
        return re.sub(r"\\label\{[^}]*\}", "", arg(s, "caption")).strip()

    def img_src(n: str) -> str:  # a PDF figure is shown by its PNG next to it
        if os.path.exists(sibling(tex_path, n)):
            return n
        return next((x for x in (n + ".png", n + ".jpg") if os.path.exists(sibling(tex_path, x))), n)

    htmls: list[str] = []

    def item(s: str) -> str:  # a list item may hold listings or verbatim blocks: text, <pre>, text
        res = []
        for part in re.split(r"(\\begin\{(?:lstlisting|verbatim)\}[\s\S]*?\\end\{(?:lstlisting|verbatim)\}|@@Ht?[0-9]+@@)", s):
            if h := re.fullmatch(r"@@Ht?([0-9]+)@@", part):
                res.append(htmls[int(h[1])])
            elif m := re.fullmatch(r"\\begin\{(lstlisting|verbatim)\}([\s\S]*)\\end\{(?:lstlisting|verbatim)\}", part):
                code = re.sub(r"\s+\Z", "", sub1(r"^\s*\n", "", m[2]))
                res.append(f"<pre{props('lst' if m[1] == 'lstlisting' else '')}>{esc(code)}</pre>")
            else:
                res.append(par(part) if part.strip() else "")
        return "".join(res)

    def split_items(s: str) -> list[str]:  # the items of a list body: top-level \item splits, nested lists already placeholders
        return [item(sub1(r"^\[[^\]]*\]", "", x)) for x in s.split("\\item")[1:]]

    def list_html(name: str, opt: str, s: str) -> str:
        items = "".join(f"<li>{x}</li>" for x in split_items(s))
        tag = "ol" if name == "enumerate" else "ul"
        ty = "" if re.match(r"[0-9]", opt) else "lower-roman" if re.match(r"[ivx]+\.", opt) else "lower-alpha" if re.match(r"[a-z]\.", opt) else ""
        return f"<{tag}{props('unlist' if name == 'unlist' else '', style=f'list-style-type:{ty}' if ty else '')}>{items}</{tag}>"

    def lists(b: str) -> str:
        """Lists nest, and the environment scan below is not recursive: render each outermost list here and leave a placeholder paragraph."""
        opener = re.compile(r"\\begin\{(itemize|enumerate|unlist)\}(\[[^\]]*\])?")
        # same offsets; a list command shown inside a listing is not a list
        mb = re.sub(r"\\begin\{(verbatim|lstlisting)\}[\s\S]*?\\end\{\1\}|\\verb([^a-zA-Z*\s]).*?\2", lambda x: " " * len(x[0]), b)
        res, at = "", 0
        m = opener.search(mb)
        while m:
            d, j = 1, m.end()
            for e in re.finditer(r"\\(begin|end)\{(?:itemize|enumerate|unlist)\}", mb[j:]):
                d += 1 if e[1] == "begin" else -1
                if not d:
                    j += e.start()
                    break
            inner = lists(b[m.end() : j])
            end = j + b[j:].find("}") + 1
            htmls.append(list_html(m[1], (m[2] or "")[1:-1], inner))
            tight = not re.search(r"\n\s*\n\s*\Z", b[at : m.start()]) and re.search(r"\S", b[: m.start()])
            res += b[at : m.start()] + f"\n\n@@H{'t' if tight else ''}{len(htmls) - 1}@@\n\n"
            at = end
            m = opener.search(mb, end)
        return res + b[at:]

    def env(name: str, s: str) -> str:
        nonlocal eq
        star, sideways = name.endswith("*"), name.startswith("sideways")
        name = sub1(r"^sideways", "", name.replace("*", "", 1))
        raw = re.sub(r"\s+\Z", "", sub1(r"^[ \t]*\n", "", s))  # verbatim keeps its first line's indent
        s = s.strip()

        def eq_id() -> str:
            nonlocal eq
            if lab := arg(s, "label"):
                return id_(lab)
            eq += 1
            return id_(f"eq-{eq}")

        if name == "equation":
            math = ws(sub1(r"\\label\{[^}]*\}", "", s))
            return f'<div class="display_formula" id="{eq_id()}"><span role="math">{esc(math)}</span></div>'
        if name in ("itemize", "enumerate"):
            tag = "ul" if name == "itemize" else "ol"
            return f"<{tag}>{''.join(f'<li>{item(i)}</li>' for i in s.split(chr(92) + 'item')[1:])}</{tag}>"
        if name in ("math", "displaymath"):
            return f'<div class="display_formula"><span role="math">{esc(ws(s))}</span></div>'
        if name in ("verbatim", "lstlisting"):  # a listing's [options] are not text; a listing and a verbatim block get different space
            text = sub1(r"^[ \t]*\n", "", sub1(r"^\[[^\]]*\]", "", raw)) if name == "lstlisting" else raw
            return f"<pre{props('lst' if name == 'lstlisting' else '')}>{esc(text)}</pre>"
        if name == "quote":
            return f"<blockquote>{par(s)}</blockquote>"
        if name == "center":
            return "".join(par(p).replace("<p>", '<p style="text-align:center">', 1) for p in re.split(r"\n\s*\n", s))
        lab, cap = arg(s, "label"), caption(s)
        cls = " ".join(x for x in ["wide" if star else "", "sideways" if sideways else ""] if x)
        if name == "figure" and not re.search(r"\\includegraphics", s):  # a grey placeholder drawn with \rule: a block of that size
            r = re.search(r"\\rule(?:\[[^\]]*\])?\{([^}]*)\}\{([^}]*)\}", s)  # \rule[raise]{width}{height}
            w = r[1] if re.fullmatch(r"[0-9.]+(pt|cm|mm|in)", r[1] if r else "") else "100%"
            return f'<figure id="{id_(lab)}"{props(cls)}><div class="ph" style="width:{w};height:{r[2] if r else "37pt"}"></div><figcaption>{inl(cap)}</figcaption></figure>'
        if name == "figure":
            g = re.search(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", s)
            wm = re.search(r"\\includegraphics\[[^\]]*width=([^,\]]*)", s)
            w = wm[1].strip() if wm else ""
            fm, mm = re.fullmatch(r"([0-9.]*)\\(?:line|text)width", w), re.fullmatch(r"\\(?:line|text)width\s*-\s*([0-9.]+pt)", w)
            if fm:
                try:
                    width = js_num(float(fm[1] or 1) * 100)
                except ValueError:
                    width = "NaN"
                style_ = f' style="width:{width}%"'
            else:
                style_ = f' style="width:calc(100% - {mm[1]})"' if mm else ' style="width:50%"' if "\\fbox" in s else ""
            src = img_src(g[1] if g else "figure1.png")
            return f'<figure id="{id_(lab)}"><p><img src="{src}"{style_} alt="{attr(cap)}"/></p><figcaption>{inl(cap)}</figcaption></figure>'
        if name == "table":
            e = re.search(r"\\(?:bottomrule|botrule)", s)
            midrule = r"\\(?:cmidrule(?:\([a-z]\))?\{[^}]*\}|cline\{[^}]*\}|midrule)"
            rows = [
                x
                for x in (
                    re.sub(midrule, lambda m: "§" if m[0] == "\\midrule" else "", r).strip()
                    for r in s[s.find("\\toprule") + 8 : e.start() if e else -1].split("\\\\")
                )
                if x
            ]
            head_ = True
            spec = ""
            if tb := re.search(r"\\begin\{tabular(\*?)\}", s):
                j = tb.end()
                if tb[1]:
                    j = group(s, j) + 1
                spec = s[j + 1 : group(s, j)]
            cols = re.sub(
                r"[^lcr]", "", re.sub(r"p\{[^}]*\}", "l", re.sub(r"@\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "", spec))
            )  # the column spec, as alignments

            def align(i: int) -> str:
                a = char(cols, i)
                return ' style="text-align:center"' if a == "c" else ' style="text-align:right"' if a == "r" else ""

            trs = []
            for r in rows:
                if "§" in r:
                    head_ = False
                tag, cells = "th" if head_ else "td", [x.strip() for x in r.replace("§", "", 1).split("&")]
                tds = []
                for ci, x in enumerate(cells):
                    sp = re.fullmatch(r"\\multicolumn\{([0-9]+)\}\{(?:[^{}]|\{[^{}]*\})*\}\{([\s\S]*)\}", x)
                    tds.append(f'<{tag}{props(colspan=sp[1], style="text-align:center") if sp else align(ci)}>{inl(sp[2] if sp else x)}</{tag}>')
                trs.append(f"<tr>{''.join(tds)}</tr>")
            tnotes = "".join(
                f"<p>{inl(m[1]) if m[1] else ''}{inl(ws(m[2]))}</p>"
                for m in re.finditer(r"\\item(?:\[([^\]]*)\])?\s*((?:(?!\\item|\\end\{tablenotes\})[\s\S])*)", s)
            )
            tnotes = f'<div class="tablenotes">{tnotes}</div>' if tnotes else ""
            return f'<figure id="{id_(lab)}"{props(cls)}><figcaption>{inl(cap)}</figcaption><table>{"".join(trs)}</table>{tnotes}</figure>'
        if name in ("align", "eqnarray", "gather"):
            rows = " \\\\ ".join(x for x in (ws(r) for r in re.sub(r"\\nonumber", "", re.sub(r"\\label\{[^}]*\}", "", s)).split("\\\\")) if x)
            return f'<div class="display_formula" id="{eq_id()}"><span role="math">\\begin{{aligned}} {esc(rows)} \\end{{aligned}}</span></div>'
        if name == "thebibliography":
            li = []
            for x in sub1(r"^\{[0-9]+\}", "", s).split("\\bibitem")[1:]:
                k = re.match(r"\[(?:[^\]]*)\]\{([^}]*)\}([\s\S]*)\Z", x)
                li.append(f'<li id="{id_(k[1])}" role="doc-biblioentry"><p>{inl(ws(k[2].replace(chr(92) + "newblock", " ")))}</p></li>' if k else "")
            return f'<section role="doc-bibliography"><h1>References</h1><ul>{"".join(li)}</ul></section>'
        if name in ("theorem", "proposition", "example", "remark", "definition"):
            kind = "one" if name in ("theorem", "proposition") else "two"
            grp = "theorem" if name == "proposition" else name
            thm[grp] = thm.get(grp, 0) + 1
            sub = re.match(r"\[([^\]]*)\]", s)
            subh = f' <span class="thm-sub">({inl(sub[1])})</span>' if sub else ""
            text = inl(ws(sub1(r"^\[[^\]]*\]", "", s)))
            return f'<div class="thm thm-{name} thm-{kind}"><p><span class="thm-name">{name[0].upper() + name[1:]} {thm[grp]}</span>{subh} {text}</p></div>'
        if name == "proof":
            sub = re.match(r"\[((?:[^\]]|\][^\s])*)\]", s)
            subh = inl(sub[1]) if sub else "Proof"
            return f'<div class="proof"><p><em class="proof-name">{subh}</em> {inl(ws(s.replace(sub[0] if sub else "", "", 1)))}<span class="qed"></span></p></div>'
        if name == "boxtext":
            t = re.match(r"\[([^\]]*)\]", s)
            parts = re.split(r"\\(section|subsection|subsubsection)\{([^}]*)\}", sub1(r"^\[[^\]]*\]", "", s))
            h = f'<p class="box-title">{inl(t[1])}</p>' if t and t[1] else ""
            for i in range(0, len(parts), 3):
                if i:
                    lv = {"section": 2, "subsection": 3, "subsubsection": 4}[parts[i - 2]]
                    h += f'<h{lv} class="box-h">{inl(parts[i - 1])}</h{lv}>'
                h += "".join(par(x) for x in re.split(r"\n\s*\n", parts[i]) if x.strip())
            return f'<aside class="boxtext">{h}</aside>'
        if name == "tabular":  # a bare tabular in the text (the theorem-style table): a table with rules
            rows = [x for x in (r.replace("\\hline", "").strip() for r in s[s.find("}", max(s.find("{"), 0)) + 1 :].split("\\\\")) if x]
            return f'<table class="plain">{"".join("<tr>" + "".join(f"<td>{inl(x.strip())}</td>" for x in r.split("&")) + "</tr>" for r in rows)}</table>'
        if name == "biography":  # {image}{\author{Name.} text}: a grey block stands for the photo
            img = s[1 : group(s, 0)]
            r = re.search(r"\\rule\{([^}]*)\}\{([^}]*)\}", img)
            j = group(s, 0) + 1
            who, rest = re.sub(r"\s+", " ", sub1(r"\\author\{([^}]*)\}", lambda m: f"<strong>{m[1]}</strong>@@", s[j + 1 : group(s, j)])).split("@@")[
                :2
            ]
            ph = f'<div class="ph" style="width:{r[1]};height:{r[2]}"></div>' if r else ""
            return f'<aside class="biography">{ph}<p>{who}{inl(rest.strip())}</p></aside>'
        if name == "algorithm":
            lines: list[str] = []
            ind = n_ = 0

            def kw(x: str) -> str:
                return f"<strong>{x}</strong>"

            def row(h: str, numbered: bool = True) -> None:
                nonlocal n_
                if numbered:
                    n_ += 1
                nh = f'<span class="alg-n">{n_}:</span> ' if numbered else ""
                lines.append(f'<p class="alg-line" style="margin-left:{js_num(ind * 1.5)}em">{nh}{h}</p>')

            for ln in s[s.find("\\begin{algorithmic}") :].split("\n")[1:]:
                t = ln.strip()
                if not t or t.startswith("\\end{algorithmic}"):
                    continue
                if m := re.fullmatch(r"\\(Require|Ensure)\s*(.*)", t):
                    row(f"{kw('Require:' if m[1] == 'Require' else 'Ensure:')} {inl(m[2])}", False)
                elif m := re.fullmatch(r"\\State\s*(.*)", t):
                    row(inl(m[1]))
                elif m := re.fullmatch(r"\\(If|While|For)\{(.*)\}", t):
                    row(f"{kw(m[1].lower())} {inl(m[2])} {kw('then' if m[1] == 'If' else 'do')}")
                    ind += 1
                elif m := re.fullmatch(r"\\Else(?:\[(.*)\])?", t):
                    ind -= 1
                    row(f"{kw('else')}{f' {inl(m[1])}' if m[1] else ''}")
                    ind += 1
                elif m := re.fullmatch(r"\\End(If|While|For)", t):
                    ind -= 1
                    row(kw("end " + m[1].lower()))
            lab, cap = arg(s, "label"), caption(s)
            return f'<figure class="algorithm" id="{id_(lab)}"><figcaption>{inl(cap)}</figcaption><div class="algorithmic">{"".join(lines)}</div></figure>'
        raise ValueError(f"unsupported environment: {name}")

    # The references go where \bibliography is (a class may put them before an appendix): a placeholder now, the section below.
    in_app = False

    def text(s: str) -> None:
        nonlocal in_app
        for p in re.split(r"\n\s*\n", s):
            t = p.strip()
            if re.match(rf"\s*\\appendixmark{B}", p):
                close(0)
                in_app = True
            elif re.search(r"^\\bibliography\{", p, re.M):
                close(0)
                out.append("@@BIB@@")
            elif re.fullmatch(r"\s*@@Ht?[0-9]+@@\s*", p):
                h = htmls[int(re.search(r"[0-9]+", p)[0])]
                out.append(sub1(r"^<(ul|ol)", lambda m: f'<{m[1]} class="tight"' if "@@Ht" in p else f"<{m[1]}", h))
            elif t and not re.fullmatch(r"\\noindent\s*", t) and not re.match(rf"\\bibliographystyle{B}", t):
                out.append(par(p))

    body = lists(body)  # not through nv: a list may hold listings
    at, pending = 0, ""

    def flush(s: str) -> None:
        nonlocal pending
        m = re.match(r"\s*\\label\{([^}]*)\}", s)
        if m and pending:
            out[-1] = sub1(r'id="[^"]*"', f'id="{id_(m[1])}"', out[-1])
            s = s[m.end() :]
        pending = ""
        text(s)

    # the last alternative only steps over \verb|...| so a \begin inside it is not an environment
    block_re = rf"\\begin\{{({W}+\*?)\}}([\s\S]*?)\\end\{{\1\}}|\\(section|subsection|subsubsection|paragraph|subparagraph)(\*?)\{{([^}}]*)\}}|\\verb([^a-zA-Z*\s]).*?\6"
    for m in re.finditer(block_re, body):
        if m[0].startswith("\\verb"):
            continue
        before = body[at : m.start()]
        flush(before)
        at = m.end()
        if m[1] in ("abstract", "acknowledgments"):
            role, h = ("doc-abstract", "Abstract") if m[1] == "abstract" else ("doc-acknowledgements", "Acknowledgments")
            close(0)
            ps = "".join(par(p) for p in re.split(r"\n\s*\n", m[2]) if p.strip())
            out.append(f'<section role="{role}"><h1>{h}</h1>{ps}</section>')
        elif m[1]:  # a list straight after text (no blank line) gets less space in LaTeX: no \partopsep
            loose = re.search(r"\n\s*\n\s*\Z", before)
            out.append(sub1(r"^<(ul|ol)>", lambda x: f"<{x[1]}>" if loose else f'<{x[1]} class="tight">', env(m[1], m[2])))
        else:
            lvl = ["section", "subsection", "subsubsection", "paragraph", "subparagraph"].index(m[3]) + 1
            ack = m[4] and re.match(r"acknowledg", m[5], re.I)
            section(lvl, m[5], m[5].lower() if m[4] else f"sec-{m[5].lower()}", "doc-acknowledgements" if ack else "doc-appendix" if in_app else "")
            pending = m[5]
    flush(body[at:])
    close(0)
    if notes:
        lis = "".join(f'<li id="fn-{i + 1}" role="doc-endnote"><p>{t}</p></li>' for i, t in enumerate(notes))
        out.append(f'<section role="doc-endnotes"><h1>Notes</h1><ol>{lis}</ol></section>')

    # ---- bibliography from the .bib next to the sample ----
    # the last \bibliography: a verbatim example earlier in the text may show one too
    bibs = re.findall(r"^\\bibliography\{([^}]*)\}", body, re.M)
    bib = sibling(tex_path, f"{bibs[-1] if bibs else ''}.bib")
    if cited and os.path.exists(bib):
        entries = {}
        for m in re.finditer(rf"@({W}+)\{{([^,]+),([\s\S]*?)\n\}}", read(bib)):
            entries[m[2]] = {"type": m[1], **{x[1]: x[2] for x in re.finditer(rf"({W}+)=\{{((?:[^{{}}]|\{{[^{{}}]*\}})*)\}}", m[3])}}

        # BibTeX `unsrt` look: "First Last, ... and First Last. Sentence-case title. In <em>Venue</em>, pages a-b. Org, year."
        def who(a: str) -> str:
            ns = []
            for p in a.split(" and "):
                lf = [x.strip() for x in p.split(",")]
                ns.append(f"{lf[1] if len(lf) > 1 else ''} {lf[0]}".strip())
            return " and ".join(ns) if len(ns) < 3 else f"{', '.join(ns[:-1])}, and {ns[-1]}"

        def lower(t: str) -> str:
            t = sub1(r"^.", lambda m: m[0].upper(), t.lower())
            return re.sub(r"(: )(.)", lambda m: m[1] + m[2].upper(), t)

        # The reference build's .bbl holds each entry as the class's bibliography style printed it: take that text (as an import from
        # LaTeX does), not our guess of it.
        bbl: dict[str, str] = {}
        stem = re.sub(r"^.*/|\.tex\Z", "", tex_path)
        try:
            for x in re.sub(r"^%.*$", "", read(paths.OUT / style / "ref" / f"{stem}.{style}.ref.bbl"), flags=re.M).split("\\bibitem")[1:]:
                m = re.match(r"\[\{[\s\S]*?\}\]\{([^}]*)\}([\s\S]*)\Z", x)
                if not m:
                    continue
                t = re.sub(r"\{(\\(?:La)?TeX)\}", r"\1", re.sub(r"\\end\{thebibliography\}[\s\S]*\Z", "", m[2]))
                for _ in range(3):
                    t = re.sub(r"\\bibinfo\{[^}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", t)
                t = t.replace("\\newblock", "\u2005")
                t = re.sub(r"(?<![A-Za-z}])\{([^{}\\]*)\}", r"\1", t)
                t = re.sub(r"\\DOIprefix\s*\\doi\{([^}]*)\}", lambda m: f"doi:\\href{{https://doi.org/{m[1]}}}{{{m[1]}}}", t)
                t = re.sub(r"\\URLprefix\s*\\url", lambda _: "URL: \\url", t)
                t = re.sub(r"\\emph\{((?:[^{}]|\{[^{}]*\})*)\}", lambda m: f"{{\\em {m[1]}}}", t)
                t = re.sub(r"~(?![^{}]*\})", " ", t)
                bbl[m[1]] = ws(t)
        except Exception:  # no reference build yet: the guess below
            pass
        li = []
        for k in cited:
            if k in bbl:
                li.append(f'<li id="{id_(k)}" role="doc-biblioentry"><p>{inl(bbl[k])}</p></li>')
                continue
            e = entries.get(k, {})
            year = e.get("year", "undefined")
            pages = f", pages {e['pages'].replace('--', '–', 1)}" if e.get("pages") else ""
            org = esc(e["organization"]) + ", " if e.get("organization") else ""
            venue = (
                f"In <em>{esc(e['booktitle'])}</em>{pages}. {org}{year}."
                if e.get("booktitle")
                else f"<em>{esc(e.get('journal', ''))}</em>{pages}, {year}."
            )
            li.append(
                f'<li id="{id_(k)}" role="doc-biblioentry"><p>{esc(who(e.get("author", "")))}. {esc(lower(e.get("title", "")))}. {venue}</p></li>'
            )
        refs = f'<section role="doc-bibliography"><h1>References</h1><ul>{"".join(li)}</ul></section>'
        if "@@BIB@@" in out:
            out[out.index("@@BIB@@")] = refs
        else:
            out.append(refs)
    if "@@BIB@@" in out:  # \bibliography with nothing cited
        out.remove("@@BIB@@")
    return (
        '<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" prefix="schema: http://schema.org/ prism: http://prismstandard.org/namespaces/basic/2.0/ writ: urn:writ:">\n'
        f'<head>\n<meta charset="UTF-8"/>\n{chr(10).join(head)}\n</head>\n<body>\n{chr(10).join(out)}\n</body>\n</html>\n'
    )
