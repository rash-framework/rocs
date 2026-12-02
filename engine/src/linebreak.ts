// Line breaking as TeX does it, for the PDF export. TeX's own hyphenation patterns (Liang's, plain TeX's hyphen.tex: what pdfLaTeX's english uses) put
// soft hyphens in the text; TeX's paragraph builder (Knuth–Plass) picks each justified paragraph's breaks from widths measured in the laid-out page;
// then Chromium is held to them: a space that is not a break becomes a no-break space (it still stretches), a soft hyphen that is not one goes,
// and a word joiner guards a hyphen or dash that is not one. A browser cannot shrink a space: the paragraph gets TeX's narrowest space (pdf.ts sets its word-spacing to -1/9 em) and justification
// stretches it from there, so a line may be set tighter than the font's space as TeX's are.
import { readFileSync } from "node:fs";
import { parseHTML } from "linkedom";

// shipped unmodified, as its licence asks: hyph-utf8's hyph-en-us is the larger ushyphmax set, which pdfLaTeX does not load
const tex = readFileSync(new URL("./hyph/hyphen.tex", import.meta.url), "utf8").replace(/%.*/g, "");
const read = (cmd: string) => tex.match(new RegExp(`\\\\${cmd}\\{([^}]*)\\}`))![1].split(/\s+/).filter(Boolean);
const patterns = new Map<string, number[]>();
for (const p of read("patterns")) {
  let letters = "";
  const digits = [0];
  for (const c of p) if (c >= "0" && c <= "9") digits[digits.length - 1] = +c; else { letters += c; digits.push(0); }
  patterns.set(letters, digits);
}
const exceptions = new Map(read("hyphenation").map((w) => {
  const at: number[] = [];
  w.split("-").reduce((n, part, i) => (i && at.push(n), n + part.length), 0);
  return [w.replace(/-/g, ""), at];
}));

/** Where `word` may break, as indices of the letter a break goes before; TeX's English hyphenmins: 2 letters before, 3 after. */
export function hyphenPoints(word: string, left = 2, right = 3): number[] {
  const lw = word.toLowerCase(), ex = exceptions.get(lw);
  if (ex) return ex.filter((i) => i >= left && i <= word.length - right);
  const s = `.${lw}.`, pts = new Array<number>(s.length + 1).fill(0);
  for (let i = 0; i < s.length; i++) for (let j = i + 1; j <= s.length; j++) patterns.get(s.slice(i, j))?.forEach((v, k) => { if (v > pts[i + k]) pts[i + k] = v; });
  const out: number[] = [];
  for (let i = left; i <= word.length - right; i++) if (pts[i + 1] % 2) out.push(i); // pts[k] sits before s[k], and s[i + 1] is word[i]
  return out;
}

// Not hyphenated: code, math, URLs, headings (a browser would break them greedily where TeX, with centred or ragged lines, rarely does).
const SKIP = "code, pre, kbd, samp, script, style, math, .katex, .p-bare, h1, h2, h3, h4, h5, h6";
// a word as TeX finds one: letters only, after a space or opening punctuation, before a space or closing punctuation
const WORD = /(^|[\s(\[“‘"'])([A-Za-z]{5,})(?=$|[\s.,;:!?)\]”’"'])/g;
/** The markup with soft hyphens (U+00AD) at every hyphenation point. */
export function softHyphens(html: string): string {
  const { document } = parseHTML(`<!doctype html><html><body>${html}</body></html>`);
  const walk = (n: Node): void => {
    for (const c of [...n.childNodes]) {
      if (c.nodeType === 1) { if (!(c as Element).matches(SKIP)) walk(c); }
      else if (c.nodeType === 3) c.textContent = c.textContent!.replace(WORD, (_, pre: string, w: string) => {
        let out = "", from = 0;
        for (const i of hyphenPoints(w)) { out += w.slice(from, i) + "­"; from = i; }
        return pre + out + w.slice(from);
      });
    }
  };
  walk(document.body);
  return document.body.innerHTML;
}

// A paragraph as measured in the page: TeX's boxes, glue and penalties, in CSS px. k says where in the source each break opportunity is:
// [data-n of the element whose own text holds it, offset in that text (all its pieces across pages), length].
export type Item =
  | { t: "box"; w: number }
  | { t: "glue"; w: number; y: number; z?: number; k?: [string, number, number] }
  | { t: "pen"; w: number; p: number; f: boolean; soft?: boolean; k?: [string, number, number]; kind?: "shy" | "hy" | "dash" | "wbr" }
  | { t: "mark"; w: 0; m: string }; // where a LaTeX position mark (<span data-w>) sits: before a word
export type Para = { n: string; first: number; width: number; items: Item[]; dups: [string, number, number][]; own: Record<string, string> };
/** The source edits of one paragraph: [data-n, offset, letters removed, text inserted]; offset -1 removes the element. own: each element's own text as measured, which the offsets count in. */
/** last: where the last line starts ([data-n, offset] of the break before it), null if the paragraph is one line, absent if unknown (a <wbr> break). */
export type Breaks = { n: string; own: Record<string, string>; edits: [string, number, number, string][]; last?: [string, number] | null };

const INF = 10000;
/** TeX's paragraph builder: the break positions (item indices) of least total demerits, or null if no set of lines fits `tol`. */
/** `only`: the item indices that may break (LaTeX's own lines); then no line is dropped for being overfull, as TeX set it so. */
export function knuthPlass(items: Item[], first: number, width: number, tol: number, hyph: boolean, only?: Set<number>): number[] | null {
  type Node = { at: number; line: number; fit: number; w: number; y: number; z: number; d: number; flagged: boolean; prev: Node | null };
  let active: Node[] = [{ at: -1, line: 0, fit: 1, w: 0, y: 0, z: 0, d: 0, flagged: false, prev: null }];
  let W = 0, Y = 0, Z = 0;
  for (let b = 0; b < items.length; b++) {
    const it = items[b];
    const legal = only ? only.has(b) || (it.t === "pen" && it.p <= -INF) : it.t === "glue" ? items[b - 1]?.t === "box" : it.t === "pen" && it.p < INF && (hyph || !it.soft);
    if (legal) {
      const pen = it.t === "pen" ? it : null, forced = !!pen && pen.p <= -INF, best: Node[] = [];
      active = active.filter((a) => {
        const w = W - a.w + (pen?.w ?? 0), y = Y - a.y, z = Z - a.z, l = (a.line ? width : first) - 0.25; // a quarter px spare: Chromium's widths round differently
        if (!only && w - z > l) return false; // overfull even at the narrowest, for good: lines only get longer
        const r = w > l ? (l - w) / z : y > 0 ? (l - w) / y : w === l ? 0 : Infinity, bad = Math.min(INF, 100 * Math.abs(r) ** 3);
        if (bad <= tol) {
          const p = pen?.p ?? 0, fl = !!pen?.f, fit = r > 1 ? 3 : r > 0.5 ? 2 : r >= -0.5 ? 1 : 0;
          // \linepenalty 10, \doublehyphendemerits 10000, \finalhyphendemerits 5000, \adjdemerits 10000
          const d = a.d + (10 + bad) ** 2 + (forced ? 0 : Math.sign(p) * p * p) + (fl && a.flagged ? 10000 : 0) + (forced && a.flagged ? 5000 : 0) + (Math.abs(fit - a.fit) > 1 ? 10000 : 0);
          if (!best[fit] || d < best[fit].d) best[fit] = { at: b, line: a.line + 1, fit, w: 0, y: 0, z: 0, d, flagged: fl, prev: a };
        }
        return !forced;
      });
      // the next line starts after the break and the glue and penalties that follow it (TeX discards them)
      let w = W, y = Y, z = Z;
      for (let k = b; k < items.length; k++) {
        const x = items[k];
        if (x.t === "box" || (k > b && x.t === "pen" && x.p <= -INF)) break;
        if (x.t === "glue") { w += x.w; y += x.y; z += x.z ?? 0; }
      }
      for (const n of best) if (n) { n.w = w; n.y = y; n.z = z; active.push(n); }
      if (!active.length) return null;
    }
    if (it.t === "box") W += it.w;
    else if (it.t === "glue") { W += it.w; Y += it.y; Z += it.z ?? 0; }
  }
  let end: Node | null = active.reduce<Node | null>((m, a) => (!m || a.d < m.d ? a : m), null);
  const out: number[] = [];
  for (end = end?.prev ?? null; end && end.prev; end = end.prev) out.unshift(end.at);
  return out;
}

/** Where LaTeX set each marked word: its line (page and baseline) and x, in sp. */
export type TexWords = Map<string, { line: string; x: number }>;

/** The breaks LaTeX took in a paragraph, from its marks: between two marked words on different lines lies one break. If the second word starts
 * its line (at the paragraph's left edge), it is the space before it; else LaTeX broke inside the words between (a hyphen, or a line that opens
 * with an unmarked citation): any break there but that space, the paragraph builder picks. Undefined if the paragraph has no marks. */
export function texOnly(items: Item[], tex: TexWords): Set<number> | undefined {
  const ms = items.flatMap((it, i) => (it.t === "mark" && tex.has(it.m) ? [{ i, ...tex.get(it.m)! }] : []));
  if (!ms.length) return undefined;
  const left = Math.min(...ms.slice(1).map((m) => m.x)), only = new Set<number>();
  for (let j = 1; j < ms.length; j++) {
    const a = ms[j - 1], b = ms[j];
    if (a.line === b.line) continue;
    const g = items[b.i - 1]?.t === "glue" ? b.i - 1 : -1;
    if (g >= 0 && b.x <= left + 3 * 65536) { only.add(g); continue; } // within 3pt of the left edge: microtype hangs an opening quote ~1.3pt into the margin, and a syllable is wider
    for (let i = a.i + 1; i < b.i; i++) if (i !== g && (items[i].t === "glue" || items[i].t === "pen")) only.add(i);
  }
  return only;
}

/** Each paragraph's breaks as TeX would choose them (\pretolerance 100 without hyphens, then \tolerance 200, then any badness), as source edits.
 * With `tex`, a marked paragraph takes LaTeX's own lines instead. */
export function planBreaks(paras: Para[], tex?: TexWords): Breaks[] {
  return paras.flatMap(({ n, first, width, items, dups, own }) => {
    while (items.at(-1)?.t === "glue" || items.at(-1)?.t === "mark") items = items.slice(0, -1); // the space before the paragraph's end is no break
    const all: Item[] = [...items, { t: "glue", w: 0, y: 1e6 }, { t: "pen", w: 0, p: -INF, f: false }]; // \parfillskip, the end
    const only = tex && texOnly(items, tex);
    const one = items.reduce((w, it) => w + (it.t === "pen" ? 0 : it.w), 0) <= first; // fits on one line
    const tx = only && knuthPlass(all, first, width, INF, true, only);
    // LaTeX's lines, unless they would make a long paragraph one unbreakable line (marks misread)
    const at = (tx && (tx.length || one) ? tx : null) || (knuthPlass(all, first, width, 100, false) ?? knuthPlass(all, first, width, 200, true) ?? knuthPlass(all, first, width, INF, true));
    if (!at) return []; // a word wider than the line: left to the browser
    const chosen = new Set(at), edits: Breaks["edits"] = dups.map(([k, o, l]) => [k, o, l, ""]); // a space the browser collapsed into the one before
    items.forEach((it, i) => {
      if (chosen.has(i) || it.t === "box" || it.t === "mark" || !it.k) return;
      const [k, o, l] = it.k;
      if (it.t === "glue") edits.push([k, o, l, " "]);
      else if (it.kind === "shy") edits.push([k, o, l, ""]);
      else if (it.kind === "wbr") edits.push([k, -1, 0, ""]);
      else { edits.push([k, o, 0, "⁠"]); if (it.kind === "dash") edits.push([k, o - 1, 0, "⁠"]); } // a dash breaks before it too
    });
    const b = items[at.at(-1)!];
    // from the break itself (the space, soft hyphen or hyphen): Paged.js takes a page break at offset 0 of a text node for none, and moves the paragraph whole
    let last: Breaks["last"] = !at.length ? null : b?.t === "glue" && b.k ? [b.k[0], b.k[1]] : b?.t === "pen" && b.k && b.kind !== "wbr" ? [b.k[0], b.k[1] - (b.kind === "shy" ? 0 : 1)] : undefined;
    // the last line goes back to the font's space only if it fits so (TeX may have shrunk it too)
    const tail = items.slice(at.length ? at.at(-1)! + 1 : 0).reduce((w, it) => w + (it.t === "pen" ? 0 : it.w), 0);
    if (tail > (at.length ? width : first) - 0.25) last = undefined;
    return [{ n, own, edits, last }];
  });
}

/** In the page (Paged.js laid out): every justified paragraph of the paper as TeX's items. Self-contained: it runs in Chromium. */
export const measureLines = (): Para[] => {
  const out: Para[] = [], seen = new Set<string>(), ctx = document.createElement("canvas").getContext("2d")!;
  const widthOf = (r: Range | Element) => [...r.getClientRects()].reduce((a, x) => a + x.width, 0);
  const pseudo = (e: Element) => ["::before", "::after"].some((p) => !/^(none|normal)$/.test(getComputedStyle(e, p).content));
  for (const el of document.querySelectorAll<HTMLElement>(".pagedjs_page [data-n]")) {
    const n = el.dataset.n!, cs = getComputedStyle(el);
    // a reference: its paragraph runs on inline after the list item's [n] label (the item's ::before), which sets the lines
    const li = cs.display === "inline" && el.parentElement?.tagName === "LI" && [...el.parentElement.childNodes].every((c) => c === el || (c.nodeType === 3 && !c.textContent!.trim())) ? el.parentElement : null;
    const ps = li ? getComputedStyle(li) : cs;
    if (seen.has(n) || ps.textAlign !== "justify" || !(li || /^(block|list-item)$/.test(cs.display)) || pseudo(el) || el.closest("table")) continue; // a table cell's width is set by its text: unbreakable lines would widen it
    if ([...el.querySelectorAll("*")].some((c) => !getComputedStyle(c).display.startsWith("inline") && !c.closest(".katex"))) continue; // blocks inside: their own paragraphs are measured
    seen.add(n);
    const items: Item[] = [], dups: Para["dups"] = [], off: Record<string, string> = {};
    let last: "start" | "box" | "glue" = "start", bad = false;
    const text = (t: Text) => {
      const e = t.parentElement!, k = e.dataset.n, s = getComputedStyle(e), base = k ? off[k]?.length ?? 0 : 0;
      // a word cut across pages: Paged.js appended a hyphen (hyphenateAtBreak) that is not in the source
      const str = e.classList.contains("pagedjs_hyphen") && t.data.endsWith("‑") ? t.data.slice(0, -1) : t.data;
      if (k) off[k] = (off[k] ?? "") + str;
      const box = (i: number, j: number) => { const r = document.createRange(); r.setStart(t, i); r.setEnd(t, j); items.push({ t: "box", w: widthOf(r) }); last = "box"; };
      if (/^(nowrap|pre)$/.test(s.whiteSpace)) return void (str.trim() && box(0, str.length));
      ctx.font = `${s.fontStyle} ${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
      const em = parseFloat(s.fontSize), space = ctx.measureText(" ").width, hyphen = ctx.measureText("-").width; // the font's own space: pdf.ts replaces the style's word-spacing
      const key = (o: number, l: number): [string, number, number] | undefined => (k ? [k, base + o, l] : undefined);
      for (let i = 0; i < str.length; ) {
        if (/[ \t\n\r\f]/.test(str[i])) {
          let j = i;
          while (j < str.length && /[ \t\n\r\f]/.test(str[j])) j++;
          if (last === "glue") { if (k) dups.push([k, base + i, j - i]); }
          else if (last === "box") { items.push({ t: "glue", w: space, y: em / 6, z: em / 9, k: key(i, j - i) }); last = "glue"; } // TeX's space: stretch 1/6 em, shrink 1/9 em
          i = j;
        } else if (str[i] === "­") { items.push({ t: "pen", w: hyphen, p: 50, f: true, soft: true, k: key(i, 1), kind: "shy" }); i++; } // \hyphenpenalty 50
        else {
          let j = i;
          while (j < str.length && !/[ \t\n\r\f­]/.test(str[j])) if (/[-–—]/.test(str[j++])) break;
          box(i, j);
          if (/[-–—]/.test(str[j - 1]) && j < str.length && !/[ \t\n\r\f]/.test(str[j])) items.push({ t: "pen", w: 0, p: 50, f: true, k: key(j, 0), kind: str[j - 1] === "-" ? "hy" : "dash" }); // \exhyphenpenalty 50
          i = j;
        }
      }
    };
    const visit = (node: Node) => {
      for (const c of node.childNodes) {
        if (c.nodeType === 3) text(c as Text);
        else if (c.nodeType === 1) {
          const e = c as HTMLElement;
          if (e.tagName === "BR") bad = true;
          else if (e.tagName === "WBR") { if (e.dataset.n) items.push({ t: "pen", w: 0, p: 700, f: false, k: [e.dataset.n, -1, 0], kind: "wbr" }); } // url.sty breaks at \UrlBreakPenalty (\binoppenalty)
          else if (e.dataset.w !== undefined && !e.childNodes.length) items.push({ t: "mark", w: 0, m: e.dataset.w });
          else if (getComputedStyle(e).display === "none") continue;
          else if (e.matches(".katex, img, svg, math") || pseudo(e)) { items.push({ t: "box", w: widthOf(e) }); last = "box"; }
          else visit(e);
        }
      }
    };
    const pieces = [...document.querySelectorAll<HTMLElement>(`.pagedjs_page [data-n="${n}"]`)];
    const host = li ?? el, inner = host.getBoundingClientRect().left + parseFloat(ps.paddingLeft) + parseFloat(ps.textIndent);
    if (li) items.push({ t: "box", w: el.getClientRects()[0].left - inner }), last = "box"; // the label
    pieces.forEach(visit);
    if (bad || items.length < (li ? 2 : 1)) continue;
    const width = host.clientWidth - parseFloat(ps.paddingLeft) - parseFloat(ps.paddingRight);
    out.push({ n, first: width - parseFloat(ps.textIndent), width, items, dups, own: off });
  }
  return out;
};
