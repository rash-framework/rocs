// RASH -> PDF: a style's CSS and markup, laid out by Paged.js in headless Chromium (puppeteer-core), printed to PDF.
// Separate from the LaTeX export on purpose: this one needs Chromium (CHROMIUM, else a usual install path) and the dev dependencies pagedjs and katex.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { STYLES, pdfMarkup } from "@rash-framework/styles";
import { UnknownTemplateError, exportLaTeX } from "./venue.ts";
import { writeImages } from "./latex.ts";
import puppeteer from "puppeteer-core";
import { parseHTML } from "linkedom";
import katex from "katex";
import { measureLines, planBreaks, softHyphens, type Breaks, type TexWords } from "./linebreak.ts";

const root = new URL("../../", import.meta.url).pathname;

/** What a style supplies: the built stylesheet (@rash-framework/styles dist/<id>.css, linked from the page, not copied into it) and, if it needs one, the markup function that wraps a RASH document in what that CSS expects. */
export type PdfStyle = { id?: string; cssFile: string; markup?: (doc: Document, o: { math: (tex: string, display: boolean) => string }) => string };
const math = (tex: string, display: boolean) => katex.renderToString(tex, { throwOnError: false, displayMode: display });

// A style without markup of its own prints the paper as it is: the RASH body in a .paper-pdf box.
export const markup = (rash: string, style: PdfStyle) => { const doc = parseHTML(rash).document; return style.markup ? style.markup(doc as unknown as Document, { math }) : `<div class="paper-pdf">${doc.body.innerHTML}</div>`; };

// Page floats, after LaTeX's output routine. Paged.js has no page floats: a style asks for them with `figure { --page-float: tbp }` (placement letters, as
// \begin{figure}[tbp]; `top` is tp) and sets the class's \topfraction etc. as custom properties (floatPlan). The paper is laid out, the first page with a float
// not yet placed is settled (its floats go to the top, the bottom, or the next page), and the paper is loaded again with those moves made in the source,
// page after page. A paragraph cut where floats go is cut in the source too. A float page is made of floats deferred to a page, at its start.
// shortcut: the text a page holds after its floats move is estimated from this layout's heights (margins summed, not collapsed); a misjudged line is
// taken up by \flushbottom or the float lands a page later, where it is settled again.
type Role = "top" | "bottom" | "defer" | "page" | "here";
// From LaTeX (latexPlan): w is the mark (data-w) of the word the op is at ("" for the end of the paper), figs are data-f; brk are the floats that open a
// page, text that the text after them does, place that "here" floats move too.
type FloatOp = { at: string; offset: number; figs: [string, Role][]; opens?: boolean; breakAfter?: boolean; w?: string; brk?: string[]; text?: boolean; place?: boolean };
type Plan = { floats: FloatOp[]; heads: string[]; breaks?: Breaks[] };
/** Where each offset of the measured text m falls in the source text s, which may hold more whitespace: Paged.js loses a space
 * beside an inline element where it cuts a paragraph across pages. null if they differ otherwise. */
export const align = (s: string, m: string): number[] | null => {
  const at: number[] = [];
  let i = 0;
  for (let j = 0; j <= m.length; j++, i++) {
    while (i < s.length && s[i] !== m[j] && /\s/.test(s[i])) i++;
    if (j < m.length && s[i] !== m[j]) return null;
    at.push(i);
  }
  return at.at(-1) === s.length ? at : null;
};
const prepare = (steps: Plan[]) => document.addEventListener("readystatechange", () => { // Paged.js starts on this event (interactive), before DOMContentLoaded; ours is registered first
  if (document.readyState !== "interactive") return;
  const box = document.querySelector(".paper-pdf");
  if (!box) return;
  let n = 0;
  box.querySelectorAll("*").forEach((e) => e.setAttribute("data-n", String(n++))); // Paged.js copies attributes to the pieces it cuts
  // Paged.js drops a text node of whitespace longer than one character (filterEmpty, outside <pre>): one space renders the same and
  // survives, so the text measured in its pages has the offsets of the text the line breaks are spliced into
  const ws = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  for (let t = ws.nextNode() as Text | null; t; t = ws.nextNode() as Text | null) if (t.data.length > 1 && !/[^\t\n\r ]/.test(t.data) && !t.parentElement?.closest("pre")) t.data = " ";
  for (const all of steps) {
  if (all.breaks) { // TeX's line breaks (linebreak.ts): each edit is a splice of an element's own text, made last offset first
    const text = (e: Element) => [...e.childNodes].filter((c): c is Text => c.nodeType === 3);
    const at = (k: string, o: number): [Text, number] | null => { // the text node and offset of offset o in element k's own text
      let from = 0;
      for (const t of text(box.querySelector(`[data-n="${k}"]`)!)) { if (o <= from + t.length) return [t, o - from]; from += t.length; }
      return null;
    };
    const planned: string[] = [];
    for (const { n, own, edits: measured, last: lastM } of all.breaks) {
      const p = box.querySelector<HTMLElement>(`[data-n="${n}"]`), src: Record<string, string> = {}, map: Record<string, number[] | null> = {};
      for (const k in own) src[k] = text(box.querySelector(`[data-n="${k}"]`) ?? box).map((t) => t.data).join(""), map[k] = align(src[k], own[k]);
      // the edits in the source's offsets: a deletion takes the spaces Paged.js lost after it too
      const edits = measured.map(([k, o, del, ins]): Breaks["edits"][number] => (o < 0 || !map[k] ? [k, o, del, ins] : [k, map[k]![o], del && map[k]![o + del] - map[k]![o], ins]));
      const last = lastM && map[lastM[0]] ? ([lastM[0], map[lastM[0]]![lastM[1]]] as [string, number]) : lastM;
      // the text measured, and each edit where it is meant to be (a space, a soft hyphen, after a hyphen, before a dash): else the paragraph is left alone
      const ok = (k: string, o: number, del: number) => o < 0 || (src[k] !== undefined && (del ? /^(\s+|\u00AD)$/.test(src[k].substr(o, del)) : /[-\u2013\u2014]/.test(src[k][o - 1] ?? "") || /[\u2013\u2014]/.test(src[k][o] ?? "")));
      if (!p || Object.values(map).some((m) => !m) || !edits.every(([k, o, del]) => ok(k, o, del)) || (last && src[last[0]] === undefined)) continue;
      planned.push(`[data-n="${n}"]`);
      p.style.hyphens = "manual"; // only the soft hyphens kept: no break of the browser's own
      p.style.wordSpacing = "-0.1111em"; // TeX's narrowest space (the font's less 1/9 em, linebreak.ts): the lines were planned for it
      p.querySelectorAll<HTMLElement>(".katex").forEach((k) => (k.style.whiteSpace = "nowrap"));
      for (const [k, o, del, ins] of [...edits].sort((a, b) => b[1] - a[1])) {
        if (o < 0) { box.querySelector(`[data-n="${k}"]`)?.remove(); continue; }
        const [t, i] = at(k, del ? o + 1 : o)!; // a deletion's node is the one holding its first letter
        t.replaceData(del ? i - 1 : i, del, ins);
      }
      if (last === undefined) continue;
      const lastAt = last && at(last[0], last[1] + edits.reduce((d, [k, o, del, ins]) => d + (k === last[0] && o >= 0 && o < last[1] ? ins.length - del : 0), 0));
      // TeX sets the last line's spaces at their natural width (\parfillskip takes the rest); a browser does not stretch a last line: it gets the font's space
      const r = document.createRange(), tail = document.createElement("span");
      if (lastAt) r.setStart(...lastAt); else r.setStart(p, 0);
      r.setEnd(p, p.childNodes.length);
      tail.style.wordSpacing = "0";
      tail.append(r.extractContents());
      p.append(tail);
    }
    // soft hyphens elsewhere (centred or ragged text, a paragraph left alone) are not TeX's to take: a browser would take any that fits
    const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT), keep = planned.join(",");
    for (let t: Node | null; (t = walker.nextNode()); ) if (t.textContent!.includes("\u00AD") && !(keep && t.parentElement!.closest(keep))) t.textContent = t.textContent!.replace(/\u00AD/g, "");
  }
  for (const h of all.heads) box.querySelector<HTMLElement>(`[data-n="${h}"]`)?.style.setProperty("margin-top", "0");
  for (const op of all.floats) {
    let { at, offset } = op;
    const { figs, opens, breakAfter, w } = op, sel = (f: string) => (w === undefined ? `[data-n="${f}"]` : `[data-f="${f}"]`);
    if (w) { // the word LaTeX put there: its paragraph, cut before it
      const s = box.querySelector(`[data-w="${w}"]`), b = s?.closest<HTMLElement>("p, li");
      if (!s || !b) continue;
      const r = document.createRange(); r.setStart(b, 0); r.setEndBefore(s);
      at = b.dataset.n!; offset = r.toString().length;
    }
    let t = w === "" ? box.lastElementChild as HTMLElement | null : box.querySelector<HTMLElement>(`[data-n="${at}"]`);
    if (!t) continue;
    if (offset > 0) {
      const walker = document.createTreeWalker(t, NodeFilter.SHOW_TEXT);
      let left = offset, node: Node | null;
      while ((node = walker.nextNode()) && left > (node.textContent ?? "").length) left -= (node.textContent ?? "").length;
      if (!node) continue;
      const range = document.createRange();
      range.setStart(node, Math.min(left, (node.textContent ?? "").length));
      const para = t.tagName === "P";
      if (!para) { // a list or quote Paged.js split: cut between its children, at the nearer edge of the one the count lands in (the count is off by the whitespace Paged.js drops)
        let c: Node = node;
        while (c.parentNode !== t) c = c.parentNode!;
        const head = document.createRange(); head.setStart(c, 0); head.setEnd(range.startContainer, range.startOffset);
        if (head.toString().length * 2 <= (c.textContent ?? "").length) range.setStartBefore(c); else range.setStartAfter(c);
      }
      range.setEndAfter(t.lastChild!);
      const rest = t.cloneNode(false) as HTMLElement;
      rest.setAttribute("data-n", `${at}c`);
      rest.style.textIndent = "0"; // the second half of a paragraph is not indented
      rest.append(range.extractContents());
      if (para) t.style.textAlignLast = "justify"; // and the first half's last line was a full line
      if (para && node.textContent!.endsWith("\u00AD")) node.textContent = node.textContent!.slice(0, -1) + "-"; // cut at a soft hyphen: a block's last one is not shown
      t.after(rest);
      t = rest;
    }
    const fs = figs.map(([fig, role]) => [box.querySelector<HTMLElement>(sel(fig)), role] as const).filter((f): f is [HTMLElement, Role] => !!f[0]);
    if (!fs.length && !op.text) continue;
    for (const [f, role] of fs) {
      for (const a of ["data-break-before", "data-float-break", "data-float-last", "data-float-bottom", "data-float-page", "data-deferred"]) f.removeAttribute(a);
      f.style.marginBottom = "";
      if (role !== "defer") f.setAttribute("data-float-done", ""); else f.setAttribute("data-deferred", "");
      if (role === "page") f.setAttribute("data-float-page", "");
    }
    const of = (r: Role) => fs.filter(([, role]) => role === r).map(([f]) => f);
    const brk = (e: Element | undefined, fill = false) => { e?.setAttribute("data-break-before", "page"); if (fill) e?.setAttribute("data-float-break", ""); };
    // they open a page, as they did in the layout planned: else a figure that starts above the page's foot is kept whole by pulling the text before it along
    if (opens) brk(fs[0][0]);
    of("top").at(-1)?.setAttribute("data-float-last", ""); // the style sets the space before the text apart from the space between floats (\textfloatsep, \floatsep)
    of("bottom")[0]?.setAttribute("data-float-bottom", ""); // and the space above bottom floats
    const foot = of("bottom").at(-1);
    if (foot) foot.style.marginBottom = "0"; // nothing after it on its page
    brk(of("defer")[0]); // floats deferred open the next page
    for (const f of op.brk ?? []) brk(box.querySelector(sel(f)) ?? undefined, true);
    // before the outermost block t opens: a page break before a first child is Paged.js's break before its parent, which it repeats without end. And
    // before a heading just above: its break-after: avoid on a float with a forced break makes Paged.js repeat the layout without end
    let lead: HTMLElement = t;
    for (let p: Element | null; ; ) {
      if ((p = lead.previousElementSibling) && /^H[1-6]$/.test(p.tagName)) lead = p as HTMLElement;
      else if (!p && lead.parentElement && lead.parentElement !== box) lead = lead.parentElement;
      else break;
    }
    if (w === "") box.append(...fs.map(([f]) => f)); // after the text: LaTeX's \\end{document} flushes them
    else if (op.place || fs.every(([, r]) => r !== "here")) lead.before(...fs.map(([f]) => f)); // in source order, also when t is one of them
    if (op.text) { // LaTeX's page starts here: and a heading that opens it loses its space above
      brk(lead, true);
      let h: Element | null = lead;
      while (h && !/^H[1-6]$/.test(h.tagName)) h = h.firstElementChild;
      (h as HTMLElement | null)?.style.setProperty("margin-top", "0");
    }
    let next: Element | null = fs.at(-1)?.[0] ?? null;
    while (next && !next.nextElementSibling && next !== box) next = next.parentElement;
    if (breakAfter && next?.nextElementSibling) brk(next.nextElementSibling, !!foot); // after a float page, or the bottom floats: the text goes on on the next page (and \flushbottom takes the bottom floats to the foot)
  }
  }
});
// A heading that opens a page loses its space above, as in LaTeX (and CSS, at a break the author did not force; Paged.js keeps it).
const floatPlan = (): Plan => {
  const pages = [...document.querySelectorAll(".pagedjs_page")], heads: string[] = [];
  const area = (pg: Element) => pg.querySelector(".pagedjs_page_content")!.getBoundingClientRect();
  const blocks = (c: Element | null) => [...(c?.querySelectorAll<HTMLElement>("[data-n]") ?? [])].filter((e) => e.tagName !== "SECTION" && (e.parentElement === c || e.parentElement?.tagName === "SECTION"));
  const contentOf = (pg: Element) => pg.querySelector(".pagedjs_page_content > div");
  // a block's text on the pages before page pi: where a cut in it falls in the source
  const before = (n: string, pi: number) => pages.slice(0, pi).reduce((sum, q) => sum + [...q.querySelectorAll(`[data-n="${n}"]`)].reduce((a, e) => a + (e.textContent ?? "").length, 0), 0);
  const spec = (f: Element) => { const v = getComputedStyle(f).getPropertyValue("--page-float").trim(); return v === "top" ? "tp" : v; };
  const open = (pg: Element) => [...pg.querySelectorAll<HTMLElement>("figure[data-n]:not([data-split-from]):not([data-float-done])")].filter((f) => spec(f));
  pages.forEach((pg, pi) => {
    let top = contentOf(pg)?.querySelector<HTMLElement>("[data-n]") ?? null;
    while (top && top.tagName === "SECTION") top = [...top.children].find((c): c is HTMLElement => c.hasAttribute("data-n")) ?? null; // the page's first block, through the sections
    if (top && /^H[1-6]$/.test(top.tagName) && pi > 0 && getComputedStyle(top).marginTop !== "0px") heads.push(top.dataset.n!);
  });
  let pi = pages.findIndex((pg) => open(pg).length);
  if (pi < 0) return { floats: [], heads };
  let cands = open(pages[pi]);
  // floats that open their page, not deferred there, came in the text of the page before: Paged.js took them over whole (with the text after them),
  // short of room at its foot, and left the foot empty. LaTeX meets them on that page: they are settled there (bottom, or deferred) and the text after them fills its foot
  const firsts = blocks(contentOf(pages[pi])), k = firsts.findIndex((b) => !cands.includes(b)), lead = firsts.slice(0, k < 0 ? firsts.length : k);
  const textEnd = (q: Element) => Math.max(area(q).top, ...blocks(contentOf(q)).map((b) => b.getBoundingClientRect().bottom));
  const pushed = pi > 0 && lead.length > 0 && !lead.some((f) => f.hasAttribute("data-deferred")) && area(pages[pi - 1]).bottom - textEnd(pages[pi - 1]) > 24;
  if (pushed) { cands = lead; pi--; }
  const pg = pages[pi], last = pi === pages.length - 1;
  const css = getComputedStyle(cands[0]);
  const px = (k: string, d: number) => { const v = css.getPropertyValue(k).trim(); return v ? parseFloat(v) * (v.endsWith("pt") ? 4 / 3 : 1) : d; };
  const num = (k: string, d: number) => { const v = css.getPropertyValue(k).trim(); return v ? parseFloat(v) : d; };
  // the class's float parameters; article's by default. \maketitle allows no top float on its page (\@topnum 0)
  // shortcut: pushed floats are not tried at the top of the page before, which LaTeX would; add it if such floats land a page late
  const tn = pi === 0 || pushed ? 0 : num("--topnumber", 2), bn = num("--bottomnumber", 1), totn = num("--totalnumber", 3);
  const tf = num("--topfraction", 0.7), bf = num("--bottomfraction", 0.3), xf = num("--textfraction", 0.2), fpf = num("--floatpagefraction", 0.5);
  const tfs = px("--textfloatsep", 26.7), H = Math.max(...pages.map((q) => area(q).height)), box = area(pg), pageH = box.height;
  // a float's height: all its pieces (Paged.js splits one taller than the room left)
  const h = (f: HTMLElement) => [...document.querySelectorAll(`.pagedjs_page [data-n="${f.dataset.n}"]`)].reduce((a, e) => a + e.getBoundingClientRect().height, 0), gap = (f: Element) => parseFloat(getComputedStyle(f).marginBottom); // \floatsep after a float that is followed by one
  const kind = (f: Element) => (f.querySelector(":scope > table") ? "table" : "figure");
  const id = (f: HTMLElement) => f.dataset.n!;
  // where the page's text starts (its first block not one of the floats; a block cut there, at its text on earlier pages)
  const textOf = (q: Element) => blocks(contentOf(q)).filter((b) => !cands.includes(b));
  const start = textOf(pg)[0];
  const startAt = start ? { at: id(start), offset: start.hasAttribute("data-split-from") ? before(id(start), pi) : 0 } : null;
  // a float page, of floats deferred here: as many as fit, if they fill \floatpagefraction of it (or one too big to go anywhere else)
  const deferred = cands.filter((f) => f.hasAttribute("data-deferred") && spec(f).includes("p"));
  let sum = 0, n = 0;
  for (const f of deferred) { if (sum + h(f) > pageH) break; sum += h(f) + gap(f); n++; }
  if (n && startAt && (sum >= fpf * H || h(deferred[0]) > Math.max(tf, bf) * H))
    return { floats: [{ ...(cands[0] === blocks(contentOf(pg))[0] ? { at: id(cands[0]), offset: 0 } : startAt), figs: deferred.slice(0, n).map((f) => [id(f), "page"]), opens: pi > 0, breakAfter: true }], heads };
  const tops: HTMLElement[] = [], bots: HTMLElement[] = [], rest: HTMLElement[] = [], here: HTMLElement[] = [], held = new Set<string>();
  let T = 0, B = 0, Th = 0, Bh = 0;
  for (const f of cands) {
    const s = spec(f), fh = h(f);
    if (held.has(kind(f)) && !last) { rest.push(f); continue; } // floats of a kind keep their order
    if ((s.includes("h") && !f.hasAttribute("data-deferred")) || fh > pageH) { here.push(f); continue; } // taller than a page: it stays in the text and breaks, as a longtable
    const t = fh + (tops.length ? gap(tops.at(-1)!) : tfs), b = fh + (bots.length ? gap(bots.at(-1)!) : tfs), n = tops.length + bots.length;
    if (s.includes("t") && tops.length < tn && n < totn && Th + fh <= tf * H && pageH - T - t - B >= xf * H) { tops.push(f); T += t; Th += fh; continue; }
    if (s.includes("b") && !last && bots.length < bn && n < totn && Bh + fh <= bf * H && pageH - T - B - b >= xf * H) { bots.push(f); B += b; Bh += fh; continue; }
    if (last) here.push(f); else { rest.push(f); held.add(kind(f)); }
  }
  const floats: FloatOp[] = [];
  if (bots.length || rest.length) {
    // the text the page holds once its floats are moved: L px of it. Find where that ends in this layout, on this page or the next
    const L = pageH - T - B - 2;
    const next = pages[pi + 1], spots: [HTMLElement, number, number][] = []; // block, its page, the text height above this layout's top of its page
    let removed = 0;
    for (const b of blocks(contentOf(pg))) {
      if (cands.includes(b)) { const cs = getComputedStyle(b); removed += h(b) + parseFloat(cs.marginTop) + parseFloat(cs.marginBottom); continue; }
      spots.push([b, pi, box.top + removed]);
    }
    const end = pushed ? textEnd(pg) - box.top : pageH - removed; // where this page's text ends: its foot, or above the gap the pushed floats left
    let skip = 0; // the pushed floats at the top of the next page: the text after them follows on from this page's
    for (const b of blocks(contentOf(next))) {
      if (pushed && cands.includes(b)) { const cs = getComputedStyle(b); skip += h(b) + parseFloat(cs.marginTop) + parseFloat(cs.marginBottom); continue; }
      if (open(next).includes(b)) break;
      spots.push([b, pi + 1, area(next).top + skip - end]);
    } // a float there would come before the cut: stop at it
    let cut: { at: string; offset: number } | null = null;
    for (const [b, q, o] of spots) {
      const r = b.getBoundingClientRect();
      if (r.bottom - o <= L) continue;
      let k = 0;
      if (b.tagName === "P" && r.top - o < L) { // a paragraph: cut after its last line that fits
        const walker = document.createTreeWalker(b, NodeFilter.SHOW_TEXT), rg = document.createRange();
        let found = false, fits = false;
        for (let t: Node | null; !found && (t = walker.nextNode()); ) for (let i = 0; i < t.textContent!.length; i++, k++) {
          rg.setStart(t, i); rg.setEnd(t, i + 1);
          const cr = rg.getBoundingClientRect();
          if (!cr.height) continue;
          if (cr.bottom - o > L) { found = true; break; }
          fits = true;
        }
        if (!found || !fits) k = 0;
      }
      const off = (b.hasAttribute("data-split-from") ? before(id(b), q) : 0) + k;
      cut = { at: id(b), offset: off };
      break;
    }
    if (!cut) cut = blocks(contentOf(pages[pi + 2] ?? next)).map((b) => ({ at: id(b), offset: b.hasAttribute("data-split-from") ? before(id(b), pi + 2) : 0 }))[0] ?? null;
    if (cut) floats.push({ ...cut, figs: [...bots.map((f) => [id(f), "bottom"] as [string, Role]), ...rest.map((f) => [id(f), "defer"] as [string, Role])], breakAfter: !rest.length });
    else here.push(...bots, ...rest);
  }
  if (tops.length) floats.push({ ...(startAt ?? { at: id(tops[0]), offset: 0 }), figs: tops.map((f) => [id(f), "top"]), opens: pi > 0 }); // after the cut at the foot: it may be in the same paragraph
  for (const f of here) floats.push({ at: id(f), offset: 0, figs: [[id(f), "here"]] });
  return { floats, heads };
};

// \flushbottom: TeX stretches a page's glue until its last line sits on the bottom of the text area. A style gives each
// block the stretch of the glue above it, `p { --tex-stretch: 1pt }` (registered with @property, so it does not inherit);
// the gap at the foot of each page is shared out in proportion. The last page, and a page before a forced break, keep theirs (\clearpage).
// A block with `--tex-shrink` was laid out that much nearer (the style's margin takes it off, so a page holds what TeX's shrunk page holds):
// every page gives it back first, as far as its gap allows.
const flushBottom = () => {
  const pages = [...document.querySelectorAll(".pagedjs_page")];
  const len = (e: Element, p: string) => parseFloat(getComputedStyle(e).getPropertyValue(p)) || 0;
  pages.forEach((pg, pi) => {
    const box = pg.querySelector(".pagedjs_page_content"), content = box?.querySelector<HTMLElement>(":scope > div");
    if (!box || !content) return;
    const r = document.createRange(); r.selectNodeContents(content);
    // the page content box ends where the footnote area starts (Paged.js sizes it 100% minus the notes), so the free space is between it and the text
    const top = box.getBoundingClientRect().top;
    let gap = box.getBoundingClientRect().bottom - r.getBoundingClientRect().bottom;
    const all = [...content.querySelectorAll<HTMLElement>("*")].map((e) => [e, len(e, "--tex-stretch"), len(e, "--tex-shrink")] as const)
      .filter(([e, s, k]) => (s > 0 || k > 0) && e.getBoundingClientRect().top - top > 1); // glue at the top of a page is discarded
    // a container's glue is its children's too: padding both would count it twice
    const glue = all.filter(([e]) => !all.some(([f]) => f !== e && e.contains(f)));
    const added = new Map<HTMLElement, number>();
    const add = (e: HTMLElement, d: number) => { e.style.paddingTop = `${parseFloat(getComputedStyle(e).paddingTop) + d}px`; added.set(e, (added.get(e) ?? 0) + d); };
    const shrunk = glue.reduce((a, [, , k]) => a + k, 0), back = Math.max(0, Math.min(gap, shrunk));
    if (back) { glue.forEach(([e, , k]) => k && add(e, back * k / shrunk)); gap -= back; }
    // a page before a forced break is left as it is (a float page too, and the page before floats that open one); a page that ends in bottom floats is filled (data-float-break)
    const fill = !(pi === pages.length - 1 || pages[pi + 1].querySelector("[data-break-before=page]:not([data-float-break])") || content.querySelector("[data-float-page]"));
    const total = glue.reduce((a, [, s]) => a + s, 0);
    // shortcut: no ratio cap, so a page with little glue and a big gap spreads it all (TeX would call it underfull and still stretch); cap it if pages look loose
    if (fill && gap > 0 && total) glue.forEach(([e, s]) => s && add(e, gap * s / total));
    // layoutTeX keeps LaTeX's glue natural (\raggedbottom): the glue's distance from natural (px; minus the shrink the style took off) goes there as a rigid kern
    glue.forEach(([e, , k]) => { const d = (added.get(e) ?? 0) - k; if (Math.abs(d) > 0.01) e.dataset.vs = String(d); });
  });
};

// LaTeX's own pages, for Paged.js to follow: the paper is compiled as the LaTeX route compiles it, with a mark before each word of the text (an empty
// <span data-w>) and on each float (data-f) that writes its page and height at shipout (\\pdfsavepos). A page starts at its first word; a float above a
// page's first line is a top float, below its last a bottom one, between them in the text; a float on a page with no words is a float page.
// The marks stay in the paper Paged.js lays out: each paragraph also takes LaTeX's lines (words: planBreaks). Null when LaTeX fails (the floats are then planned by floatPlan).
// shortcut: a page that starts with display maths or a citation starts at the next word marked; two-column classes are not handled (one column's y)
const MARKS = `\\newwrite\\rocsout\\immediate\\openout\\rocsout=\\jobname.marks\\relax\\newcount\\rocspg
\\AddToHook{shipout/before}{\\global\\advance\\rocspg 1\\relax}
\\protected\\def\\rocsw#1{\\ifvmode\\leavevmode\\fi\\pdfsavepos\\write\\rocsout{w#1 \\the\\rocspg\\space\\the\\pdflastypos\\space\\the\\pdflastxpos}}
\\protected\\def\\rocsf#1{\\ifhmode\\unskip\\fi\\pdfsavepos\\write\\rocsout{f#1 \\the\\rocspg\\space\\the\\pdflastypos}}
`;
/** The paper with position marks: an empty span[data-w] before each word a line can start with, data-f on each figure. */
export function mark(rash: string): string {
  const doc = parseHTML(rash).document, bib = new Set([...doc.querySelectorAll('[role="doc-biblioentry"][id]')].map((e) => e.id));
  let k = 0;
  doc.querySelectorAll("figure").forEach((f, i) => f.setAttribute("data-f", String(i)));
  const skip = 'figure, table, pre, h1, h2, h3, h4, h5, h6, [role="doc-endnote"], [role="math"], .display_formula';
  const span = () => { const e = doc.createElement("span"); e.setAttribute("data-w", String(k++)); return e; };
  const walk = (e: Element) => {
    for (const c of [...e.childNodes]) {
      if (c.nodeType === 3) {
        const parts = (c.textContent ?? "").split(/(\S+)/);
        if (parts.length < 2) continue;
        // not before punctuation: "\\cite{a}, \\cite{b}" is merged into one \\cite (latex.ts), and no line starts with it
        c.replaceWith(...parts.flatMap((x, i) => (i % 2 && /^[\p{L}\p{N}(\[“‘"']/u.test(x) ? [span(), x] : x ? [x] : [])));
      } else if (c.nodeType === 1) {
        const el = c as Element;
        if (el.matches(skip)) { if (el.matches('[role="math"]')) el.before(span()); continue; }
        if (el.localName === "a") {
          const href = el.getAttribute("href") ?? "";
          // an external link with its own text is marked inside (\\href{..}{text} takes breaks); a citation (the markup rewrites its brackets), a cross-reference or a bare URL stays one unit
          if (!href.startsWith("#") && el.textContent?.trim() !== href) walk(el); else if (!bib.has(href.slice(1))) el.before(span());
          continue;
        }
        walk(el);
      }
    }
  };
  doc.querySelectorAll("p, li").forEach((b) => { if (!b.closest(skip) && !b.parentElement?.closest("p, li, head")) walk(b); });
  return doc.toString();
}
async function latexPlan(rash: string, id: string, base: string): Promise<{ rash: string; ops: FloatOp[]; words: TexWords } | null> {
  const doc = parseHTML(mark(rash)).document;
  const styles = `${root}node_modules/@rash-framework/styles/venues/${id}/latex/`;
  const venue = existsSync(`${styles}venue.json`) ? JSON.parse(readFileSync(`${styles}venue.json`, "utf8")) : {};
  const dir = mkdtempSync(join(tmpdir(), "rocs-tex-"));
  try {
    let tex: string;
    try { tex = await exportLaTeX(writeImages(doc.toString(), dir), id); } catch { return null; }
    writeFileSync(join(dir, "m.tex"), tex.replace("\\begin{document}", MARKS + "\\begin{document}"));
    const path = [...(venue.dirs ?? []).map((d: string) => styles + d), base].map((d) => `${d}//`).join(":") + ":" + (process.env.TEXINPUTS ?? "");
    const engine = { xelatex: "-xelatex", lualatex: "-lualatex" }[venue.engine as string] ?? "-pdf";
    spawnSync("latexmk", ["-g", engine, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "m.tex"], { cwd: dir, env: { ...process.env, TEXINPUTS: path, BIBINPUTS: path }, timeout: 600000 });
    if (!existsSync(join(dir, "m.pdf")) || !existsSync(join(dir, "m.marks"))) return null;
    const ms = readFileSync(join(dir, "m.marks"), "utf8").split("\n").map((l) => /^([wf])(\d+) (\d+) (-?\d+)(?: (-?\d+))?$/.exec(l.trim())).filter((m) => !!m).map((m) => ({ f: m[1] === "f", k: m[2], p: +m[3], y: +m[4], x: +(m[5] ?? 0) }));
    const words: TexWords = new Map(ms.filter((m) => !m.f).map((m) => [m.k, { line: `${m.p} ${m.y}`, x: m.x }]));
    return { rash: doc.toString(), ops: planFromMarks(ms), words };
  } finally { rmSync(dir, { recursive: true, force: true }); }
}
type Mark = { f: boolean; k: string; p: number; y: number; x?: number };
export function planFromMarks(ms: Mark[]): FloatOp[] {
  const ops: FloatOp[] = [], last = Math.max(0, ...ms.map((m) => m.p));
  let pending: [string, Role][] = [], brks: string[] = [], started = false;
  const op = (w: string, o: Partial<FloatOp>): FloatOp => ({ at: "", offset: 0, figs: [], w, ...o });
  for (let p = 1; p <= last; p++) {
    const ws = ms.filter((m) => !m.f && m.p === p), fs = ms.filter((m) => m.f && m.p === p);
    if (!ws.length) { if (fs.length) { brks.push(fs[0].k); pending.push(...fs.map((f): [string, Role] => [f.k, "page"])); } continue; }
    const top = ws[0].y, bot = ws.at(-1)!.y; // y grows up the page
    const tops = fs.filter((f) => f.y > top), bots = fs.filter((f) => f.y < bot), mids = fs.filter((f) => f.y <= top && f.y >= bot);
    const figs: [string, Role][] = [...pending, ...tops.map((f): [string, Role] => [f.k, "top"])];
    if (started) ops.push(op(ws[0].k, { figs, brk: [...brks, ...tops.slice(0, 1).map((f) => f.k)], text: !tops.length }));
    else if (figs.length) ops.push(op(ws[0].k, { figs, brk: brks }));
    started = true;
    for (const m of mids) { const at = ws.find((w) => w.y < m.y); if (at) ops.push(op(at.k, { figs: [[m.k, "here"]], place: true })); }
    pending = bots.map((f): [string, Role] => [f.k, "bottom"]); brks = [];
  }
  if (pending.length) ops.push(op("", { figs: pending, brk: brks }));
  return ops;
}

/** In the page: where Paged.js broke lines and pages before the marked words, and where each figure went (by which word, top/bottom/here/float page). */
export const pagedLayout = () => {
  const brk: Record<string, string> = {}, at: Record<string, [string, string]> = {}, hy: Record<string, [string, string]> = {}, seen = new Set<string>();
  const pg = (e: Element) => +((e.closest(".pagedjs_page") as HTMLElement)?.dataset.pageNumber ?? 0);
  const box = (w: Element) => { const t = w.nextSibling; if (t?.nodeType !== 3 || !t.textContent) return w.getBoundingClientRect(); const r = document.createRange(); r.setStart(t, 0); r.setEnd(t, 1); return r.getBoundingClientRect(); };
  const ws = [...document.querySelectorAll<HTMLElement>("span[data-w]")].filter((w) => !seen.has(w.dataset.w!) && seen.add(w.dataset.w!));
  const pages = new Map<number, { first: string; top: number; bottom: number }>();
  let prev: { p: number; top: number } | null = null;
  for (const w of ws) {
    // a mark last in its piece of paragraph: Paged.js split the paragraph there and the word went to the next page, where it starts the first line
    const lone = !w.nextSibling, k = w.dataset.w!, b = w.parentElement!.closest<HTMLElement>("p, li")!, p = pg(w) + +lone, s = getComputedStyle(b);
    const r = lone ? document.querySelectorAll(".pagedjs_page_content")[p - 1]?.getBoundingClientRect() ?? box(w) : box(w);
    const before = document.createRange(); before.setStart(b, 0); before.setEndBefore(w);
    const start = !b.hasAttribute("data-split-from") && !b.dataset.n?.endsWith("c") && !before.toString().trim(); // the block's first word (not of a piece Paged.js or prepare cut): a break goes before the block
    const atLine = lone || Math.abs(r.left - (b.getBoundingClientRect().left + parseFloat(s.paddingLeft) + parseFloat(s.borderLeftWidth))) < 1;
    if (prev && p !== prev.p && (start || atLine)) brk[k] = start ? "page" : "pageline"; // a line that goes on after a hyphen is left to LaTeX
    else if (prev && !start && atLine && r.top > prev.top + 1) brk[k] = "line";
    // a word the browser hyphenated at the end of a line, or of a page: its first part, so LaTeX breaks the word there too
    const t = w.nextSibling, word = t?.nodeType === 3 ? /^\S+/.exec(t.textContent!)?.[0] : undefined;
    if (t && word && !lone) {
      const rs = document.createRange(), top = (i: number) => { rs.setStart(t, i); rs.setEnd(t, i + 1); return rs.getBoundingClientRect().top; };
      const i = Array.from(word, (_, j) => j).findIndex((j) => j > 0 && top(j) > top(0) + 1), clean = (x: string) => x.replace(/[\u00ad\u2010\u2011-]+$/, "").replace(/\u00ad/g, "");
      if (i > 0) hy[k] = [clean(word.slice(0, i)), "line"];
      else if (word === t.textContent && !t.nextSibling) { // the word ends the piece: Paged.js cut the paragraph inside it when the next piece goes on with no space
        const next = b.dataset.ref && [...document.querySelectorAll(`[data-split-from="${b.dataset.ref}"]`)].find((x) => pg(x) === pg(w) + 1);
        const last = document.createTreeWalker(b, NodeFilter.SHOW_TEXT); let n: Node | null, l: Node | null = null; while ((n = last.nextNode())) if (n.textContent) l = n;
        const first = next && document.createTreeWalker(next, NodeFilter.SHOW_TEXT); let f: Node | null = null; while (first && (f = first.nextNode()) && !f.textContent);
        const m = next && next.querySelector("span[data-w]");
        if (l === t && f && /^\S/.test(f.textContent!) && (!m || m.compareDocumentPosition(f) & Node.DOCUMENT_POSITION_PRECEDING)) hy[k] = [clean(word), "pageline"];
      }
    }
    const q = pages.get(p); if (q) q.bottom = r.bottom; else pages.set(p, { first: k, top: r.top, bottom: r.bottom });
    prev = { p, top: r.top };
  }
  for (const f of document.querySelectorAll<HTMLElement>("figure[data-f]")) {
    const k = f.dataset.f!, p = pg(f), r = f.getBoundingClientRect(), q = pages.get(p);
    if (k in at) continue;
    if (!q) { const b = [...pages.keys()].filter((n) => n < p).at(-1); if (b) at[k] = [pages.get(b)!.first, "p!"]; continue; } // a page of floats: after the page before
    if (r.bottom <= q.top + 1) at[k] = [q.first, "t!"];
    else if (r.top >= q.bottom - 1) at[k] = [q.first, "b!"];
    else at[k] = [ws.find((w) => pg(w) === p && f.compareDocumentPosition(w) & Node.DOCUMENT_POSITION_FOLLOWING)?.dataset.w ?? q.first, "H"];
  }
  // flushBottom's kerns (data-vs, px -> pt), at the first word of the block LaTeX writes them before: a heading has no words, so the next one (latex.ts section)
  const vs: Record<string, Record<string, number>> = {};
  for (const e of document.querySelectorAll<HTMLElement>("[data-vs]")) {
    const t = e.localName, kind = /^h[1-6]$/.test(t) ? "h" : t === "p" || t === "li" ? t : /^(ul|ol|blockquote)$/.test(t) ? "b" : null; // floats keep LaTeX's own spacing
    const w = kind === "h" ? ws.find((x) => e.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING) : e.querySelector<HTMLElement>("span[data-w]");
    if (!kind || !w) continue;
    const o = (vs[w.dataset.w!] ??= {}); // two headings, one under the other, share the word: summed, latex.ts writes it before the outer one
    o[kind] = Math.round(((o[kind] ?? 0) + parseFloat(e.dataset.vs!) * 0.75) * 100) / 100;
  }
  return { brk, at, hy, vs };
};
// Lets LaTeX follow the forced breaks: any line may stretch, floats may fill a page, a page may run long (latex.ts BREAKS); [H] needs float. \rocsw/\rocsf are no-ops unless MARKS defines them.
export const LAYOUT = `\\usepackage{float}\\usepackage{xurl}\\tolerance=10000\\hbadness=10000\\renewcommand{\\topfraction}{1}\\renewcommand{\\bottomfraction}{1}\\renewcommand{\\textfraction}{0}\\renewcommand{\\floatpagefraction}{0.01}
\\setcounter{topnumber}{9}\\setcounter{bottomnumber}{9}\\setcounter{totalnumber}{20}\\raggedbottom\\AtBeginDocument{\\enlargethispage{10\\baselineskip}}\\providecommand\\rocsw[1]{}\\providecommand\\rocsf[1]{}
`;
/** LaTeX that breaks lines and pages, and places floats, where Paged.js did (pagedLayout on the marked paper): the browser's layout is the master. */
export async function layoutTeX(marked: string, lay: ReturnType<typeof pagedLayout>, id: string): Promise<string> {
  const doc = parseHTML(marked).document;
  for (const w of doc.querySelectorAll("span[data-w]")) {
    const k = w.getAttribute("data-w")!, b = lay.brk[k];
    if (b) w.setAttribute("data-brk", b);
    for (const [kind, pt] of Object.entries(lay.vs?.[k] ?? {})) w.setAttribute(`data-v-${kind}`, String(pt)); // latex.ts kern
  }
  for (const w of doc.querySelectorAll("span[data-w]")) { // a word broken with a hyphen: the break goes inside it (latex.ts data-h)
    const h = lay.hy?.[w.getAttribute("data-w")!], t = w.nextSibling;
    if (!h || t?.nodeType !== 3 || !h[0] || !t.textContent!.startsWith(h[0]) || /^\s/.test(t.textContent!.slice(h[0].length))) continue;
    const e = doc.createElement("span"); e.setAttribute("data-h", h[1]);
    t.textContent = t.textContent!.slice(h[0].length); t.before(doc.createTextNode(h[0]), e);
  }
  for (const f of doc.querySelectorAll("figure[data-f]")) { const a = lay.at[f.getAttribute("data-f")!]; if (a) { f.setAttribute("data-at", a[0]); f.setAttribute("data-place", a[1]); } }
  return (await exportLaTeX(doc.toString(), id)).replace("\\begin{document}", LAYOUT + "\\begin{document}");
}

/**
 * Prints `<name>.pdf` into `out` (a directory path ending in "/"). `base` is where the paper's relative image paths resolve.
 * Also writes `<name>.tex` (LaTeX with the same line, page and float breaks: layoutTeX), `<name>.print.html` (absolute paths, what Chromium loads) and `<name>.view.html` (relative paths, for a browser: `make view`).
 */
export async function exportPdf(rash: string, style: PdfStyle, out: string, name: string, base: string) {
  if (!existsSync(style.cssFile)) throw new Error(`${style.cssFile} is missing: run \`pnpm build\` in the styles package`);
  const tex = style.id && process.env.ROCS_TEX_PLAN !== "0" ? await latexPlan(rash, style.id, base) : null;
  rash = tex ? tex.rash : mark(rash);
  const html = (to: (p: string) => string, view = false) => {
    return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${name}</title>${view ? "" : `<base href="${to(base)}/">`}<link rel="stylesheet" href="${to(root + "node_modules/katex/dist/katex.min.css")}"><link rel="stylesheet" href="${to(style.cssFile)}"></head><body>${view ? softHyphens(markup(rash, style)).replace(/(<img\b[^>]*\ssrc=")(?![a-z]+:|\/)([^"]+)"/gi, (_, a, src) => `${a}${to(base)}/${src}"`) : softHyphens(markup(rash, style))}<script>window.PagedConfig = { after: () => { window.__paged = true; } };</script><script src="${to(root + "node_modules/pagedjs/dist/paged.polyfill.js")}"></script></body></html>`;
  };
  // Paged.js reports when the last page is laid out (PagedConfig.after); printing before that gave 2 or 3 pages from one input.
  const page = `${out}${name}.print.html`;
  writeFileSync(page, html((p) => `file://${p}`));
  // For a browser: relative paths, and no <base> (it would also redirect the Paged.js script and the KaTeX fonts); images are pointed at explicitly.
  writeFileSync(`${out}${name}.view.html`, html((p) => relative(out, p), true));
  const browser = await puppeteer.launch({ executablePath: chromium(), headless: true, args: ["--no-sandbox", "--disable-gpu", "--allow-file-access-from-files"] });
  try {
    const laidOut = async (plan: Plan[]) => {
      const q = await browser.newPage();
      await q.evaluateOnNewDocument(`const align = ${align}; (${prepare})(${JSON.stringify(plan)})`); // prepare runs in the page: align goes with it
      await q.goto(`file://${page}`);
      await q.waitForFunction("window.__paged === true", { timeout: 60000 });
      return q;
    };
    const steps: Plan[] = [];
    let p = await laidOut(steps);
    // the paragraphs' line breaks first: they set the paragraphs' heights, which the floats' places depend on
    const breaks = planBreaks(await p.evaluate(measureLines), tex?.words);
    if (breaks.length) { steps.push({ floats: [], heads: [], breaks }); await p.close(); p = await laidOut(steps); }
    if (tex) { steps.push({ floats: tex.ops, heads: [] }); await p.close(); p = await laidOut(steps); }
    else for (let i = 0; i < 60; i++) { // a page settled per layout; the bound only guards against a loop
      const step = await p.evaluate(floatPlan);
      if (!step.floats.length && !step.heads.length) break;
      steps.push(step);
      await p.close();
      p = await laidOut(steps);
    }
    await p.evaluate(flushBottom);
    await p.pdf({ path: `${out}${name}.pdf`, preferCSSPageSize: true, printBackground: true });
    // The other way round: <name>.tex lays the paper out as this PDF does (images next to it). Not for a style without LaTeX.
    if (style.id) await layoutTeX(writeImages(rash, out), await p.evaluate(pagedLayout), style.id).then((t) => writeFileSync(`${out}${name}.tex`, t), (e) => { if (!(e instanceof UnknownTemplateError)) throw e; });
  } finally { await browser.close(); }
}

/** A style of @rash-framework/styles by id (default: the paper's own `writ:style`, else rash), ready to print: its built CSS and its PDF markup. */
// CHROMIUM, else the first usual install found (Linux, then macOS).
const BROWSERS = ["/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"];
function chromium(): string {
  const path = process.env.CHROMIUM || BROWSERS.find(existsSync);
  if (!path) throw new Error(`No Chromium or Chrome found: set CHROMIUM to its executable (looked in ${BROWSERS.join(", ")})`);
  return path;
}

export function pdfStyle(rash: string, id?: string): PdfStyle {
  id ||= parseHTML(rash).document.querySelector('meta[property="writ:style"]')?.getAttribute("content") || "rash";
  if (!(id in STYLES)) throw new UnknownTemplateError(`Unknown style "${id}"; use ${Object.keys(STYLES).join(", ")}`);
  return { id, cssFile: `${root}node_modules/@rash-framework/styles/dist/${id}.css`, markup: pdfMarkup(id as keyof typeof STYLES) };
}

/** The PDF bytes of a paper, for a server: printed in a temporary folder that is removed after. Images must be inline (data:) or under `base`. */
export async function printPdf(rash: string, style = pdfStyle(rash), base?: string): Promise<Buffer> {
  const out = mkdtempSync(join(tmpdir(), "rocs-pdf-")) + "/";
  try { await exportPdf(rash, style, out, "paper", base ?? out); return readFileSync(`${out}paper.pdf`); } finally { rmSync(out, { recursive: true, force: true }); }
}
