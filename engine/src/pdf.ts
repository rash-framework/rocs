// RASH -> PDF: a style's CSS and markup, laid out by Paged.js in headless Chromium (puppeteer-core), printed to PDF.
// Separate from the LaTeX export on purpose: this one needs Chromium (CHROMIUM, else a usual install path) and the dev dependencies pagedjs and katex.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { STYLES, pdfMarkup } from "@rash-framework/styles";
import { UnknownTemplateError } from "./venue.ts";
import puppeteer from "puppeteer-core";
import { parseHTML } from "linkedom";
import katex from "katex";
import { measureLines, planBreaks, softHyphens, type Breaks } from "./linebreak.ts";

const root = new URL("../../", import.meta.url).pathname;

/** What a style supplies: the built stylesheet (@rash-framework/styles dist/<id>.css, linked from the page, not copied into it) and, if it needs one, the markup function that wraps a RASH document in what that CSS expects. */
export type PdfStyle = { cssFile: string; markup?: (doc: Document, o: { math: (tex: string, display: boolean) => string }) => string };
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
type FloatOp = { at: string; offset: number; figs: [string, Role][]; opens?: boolean; breakAfter?: boolean };
type Plan = { floats: FloatOp[]; heads: string[]; breaks?: Breaks[] };
const prepare = (steps: Plan[]) => document.addEventListener("readystatechange", () => { // Paged.js starts on this event (interactive), before DOMContentLoaded; ours is registered first
  if (document.readyState !== "interactive") return;
  const box = document.querySelector(".paper-pdf");
  if (!box) return;
  let n = 0;
  box.querySelectorAll("*").forEach((e) => e.setAttribute("data-n", String(n++))); // Paged.js copies attributes to the pieces it cuts
  for (const all of steps) {
  if (all.breaks) { // TeX's line breaks (linebreak.ts): each edit is a splice of an element's own text, made last offset first
    const text = (e: Element) => [...e.childNodes].filter((c): c is Text => c.nodeType === 3);
    const at = (k: string, o: number): [Text, number] | null => { // the text node and offset of offset o in element k's own text
      let from = 0;
      for (const t of text(box.querySelector(`[data-n="${k}"]`)!)) { if (o <= from + t.length) return [t, o - from]; from += t.length; }
      return null;
    };
    const planned: string[] = [];
    for (const { n, lens, edits, last } of all.breaks) {
      const p = box.querySelector<HTMLElement>(`[data-n="${n}"]`), src: Record<string, string> = {};
      for (const k in lens) src[k] = text(box.querySelector(`[data-n="${k}"]`) ?? box).map((t) => t.data).join("");
      // the text measured, and each edit where it is meant to be (a space, a soft hyphen, after a hyphen, before a dash): else the paragraph is left alone
      const ok = (k: string, o: number, del: number) => o < 0 || (src[k] !== undefined && (del ? /^(\s+|\u00AD)$/.test(src[k].substr(o, del)) : /[-\u2013\u2014]/.test(src[k][o - 1] ?? "") || /[\u2013\u2014]/.test(src[k][o] ?? "")));
      if (!p || Object.keys(lens).some((k) => src[k].length !== lens[k]) || !edits.every(([k, o, del]) => ok(k, o, del)) || (last && src[last[0]] === undefined)) continue;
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
  for (const { at, offset, figs, opens, breakAfter } of all.floats) {
    let t = box.querySelector<HTMLElement>(`[data-n="${at}"]`);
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
    const fs = figs.map(([fig, role]) => [box.querySelector<HTMLElement>(`[data-n="${fig}"]`), role] as const).filter((f): f is [HTMLElement, Role] => !!f[0]);
    if (!fs.length) continue;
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
    if (fs.every(([, r]) => r !== "here")) t.before(...fs.map(([f]) => f)); // in source order, also when t is one of them
    let next: Element | null = fs.at(-1)![0];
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
  const pi = pages.findIndex((pg) => open(pg).length);
  if (pi < 0) return { floats: [], heads };
  const pg = pages[pi], cands = open(pg), last = pi === pages.length - 1;
  const css = getComputedStyle(cands[0]);
  const px = (k: string, d: number) => { const v = css.getPropertyValue(k).trim(); return v ? parseFloat(v) * (v.endsWith("pt") ? 4 / 3 : 1) : d; };
  const num = (k: string, d: number) => { const v = css.getPropertyValue(k).trim(); return v ? parseFloat(v) : d; };
  // the class's float parameters; article's by default. \maketitle allows no top float on its page (\@topnum 0)
  const tn = pi === 0 ? 0 : num("--topnumber", 2), bn = num("--bottomnumber", 1), totn = num("--totalnumber", 3);
  const tf = num("--topfraction", 0.7), bf = num("--bottomfraction", 0.3), xf = num("--textfraction", 0.2), fpf = num("--floatpagefraction", 0.5);
  const tfs = px("--textfloatsep", 26.7), H = Math.max(...pages.map((q) => area(q).height)), box = area(pg), pageH = box.height;
  const h = (f: Element) => f.getBoundingClientRect().height, gap = (f: Element) => parseFloat(getComputedStyle(f).marginBottom); // \floatsep after a float that is followed by one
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
    if (s.includes("h") && !f.hasAttribute("data-deferred")) { here.push(f); continue; }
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
    const end = pageH - removed;
    for (const b of blocks(contentOf(next))) { if (open(next).includes(b)) break; spots.push([b, pi + 1, area(next).top - end]); } // a float there would come before the cut: stop at it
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
    const glue = [...content.querySelectorAll<HTMLElement>("*")].map((e) => [e, len(e, "--tex-stretch"), len(e, "--tex-shrink")] as const)
      .filter(([e, s, k]) => (s > 0 || k > 0) && e.getBoundingClientRect().top - top > 1); // glue at the top of a page is discarded
    const add = (e: HTMLElement, d: number) => { e.style.paddingTop = `${parseFloat(getComputedStyle(e).paddingTop) + d}px`; };
    const shrunk = glue.reduce((a, [, , k]) => a + k, 0), back = Math.max(0, Math.min(gap, shrunk));
    if (back) { glue.forEach(([e, , k]) => k && add(e, back * k / shrunk)); gap -= back; }
    // a page before a forced break is left as it is (a float page too, and the page before floats that open one); a page that ends in bottom floats is filled (data-float-break)
    if (pi === pages.length - 1 || pages[pi + 1].querySelector("[data-break-before=page]:not([data-float-break])") || content.querySelector("[data-float-page]")) return;
    const total = glue.reduce((a, [, s]) => a + s, 0);
    if (gap <= 0 || !total) return;
    // shortcut: no ratio cap, so a page with little glue and a big gap spreads it all (TeX would call it underfull and still stretch); cap it if pages look loose
    glue.forEach(([e, s]) => s && add(e, gap * s / total));
  });
};

/**
 * Prints `<name>.pdf` into `out` (a directory path ending in "/"). `base` is where the paper's relative image paths resolve.
 * Also writes `<name>.print.html` (absolute paths, what Chromium loads) and `<name>.view.html` (relative paths, for a browser: `make view`).
 */
export async function exportPdf(rash: string, style: PdfStyle, out: string, name: string, base: string) {
  if (!existsSync(style.cssFile)) throw new Error(`${style.cssFile} is missing: run \`pnpm build\` in the styles package`);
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
      await q.evaluateOnNewDocument(prepare, plan);
      await q.goto(`file://${page}`);
      await q.waitForFunction("window.__paged === true", { timeout: 60000 });
      return q;
    };
    const steps: Plan[] = [];
    let p = await laidOut(steps);
    // the paragraphs' line breaks first: they set the paragraphs' heights, which the floats' places depend on
    const breaks = planBreaks(await p.evaluate(measureLines));
    if (breaks.length) { steps.push({ floats: [], heads: [], breaks }); await p.close(); p = await laidOut(steps); }
    for (let i = 0; i < 60; i++) { // a page settled per layout; the bound only guards against a loop
      const step = await p.evaluate(floatPlan);
      if (!step.floats.length && !step.heads.length) break;
      steps.push(step);
      await p.close();
      p = await laidOut(steps);
    }
    await p.evaluate(flushBottom);
    await p.pdf({ path: `${out}${name}.pdf`, preferCSSPageSize: true, printBackground: true });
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
  return { cssFile: `${root}node_modules/@rash-framework/styles/dist/${id}.css`, markup: pdfMarkup(id as keyof typeof STYLES) };
}

/** The PDF bytes of a paper, for a server: printed in a temporary folder that is removed after. Images must be inline (data:) or under `base`. */
export async function printPdf(rash: string, style = pdfStyle(rash), base?: string): Promise<Buffer> {
  const out = mkdtempSync(join(tmpdir(), "rocs-pdf-")) + "/";
  try { await exportPdf(rash, style, out, "paper", base ?? out); return readFileSync(`${out}paper.pdf`); } finally { rmSync(out, { recursive: true, force: true }); }
}
