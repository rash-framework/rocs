import { test } from "node:test";
import assert from "node:assert/strict";
import { mailLines, toLaTeX } from "./latex.ts";

test("a RASH formula box is display maths, not a figure", () => {
  const tex = toLaTeX(`<html><body><section><h1>S</h1><p>Let</p><figure id="eq1"><p><span role="math">a^{2}+b^{2}</span></p></figure><p>where​it holds.</p></section></body></html>`);
  assert.match(tex, /\\\[\na\^\{2\}\+b\^\{2\}\n\\\]/);
  assert.doesNotMatch(tex, /begin\{figure\}|caption/);
  assert.match(tex, /where\\hspace\{0pt\}it/); // a zero-width space: a break point
});

test("writeImages: an inline PNG becomes a file next to the LaTeX, named by its content", async () => {
  const { writeImages } = await import("./latex.ts");
  const { mkdtempSync, readFileSync } = await import("node:fs"), { tmpdir } = await import("node:os"), { join } = await import("node:path");
  const dir = mkdtempSync(join(tmpdir(), "wi-")), png = "iVBORw0KGgo=";
  const out = writeImages(`<img alt="" src="data:image/png;base64,${png}"><img src="data:image/svg+xml;base64,PHN2Zy8+">`, dir);
  const name = /src="(img-[0-9a-f]{12}\.png)"/.exec(out)![1];
  assert.deepEqual(readFileSync(join(dir, name)), Buffer.from(png, "base64"));
  assert.match(out, /src="data:image\/svg\+xml/); // SVG: pdfTeX cannot include it, left as it was
});

test("mailLines packs e-mails into lines of at most 80 characters", () => {
  const ms = ["xuanyou@u.northwestern.edu", "ziyang.guo@northwestern.edu", "hartline@northwestern.edu", "jhullman@northwestern.edu"];
  assert.deepEqual(mailLines(ms), [ms.slice(0, 2), ms.slice(2)]);
  assert.deepEqual(mailLines(["a@x.org", "b@x.org"]), [["a@x.org", "b@x.org"]]);
});

test("a Paged.js layout in the marks: forced line and page breaks, a float moved to the word it went by", () => {
  const tex = toLaTeX(`<html><body><section><h1>S</h1><p><span data-w="0"></span>One <span data-w="1" data-brk="line"></span>two <span data-w="2" data-brk="pageline"></span>three</p><figure id="f" data-f="0" data-at="2" data-place="t!"><img src="a.png"><figcaption>Cap</figcaption></figure><figure data-f="1" data-at="0" data-place="}"><img src="b.png"></figure></section></body></html>`);
  assert.match(tex, /One \\linebreak \\rocsw\{1\}two \\pagebreak\\linebreak \\enlargethispage\{10\\baselineskip\}\\begin\{figure\}\[t!\][\s\S]*?\\end\{figure\}%\n\\rocsw\{2\}three/);
  assert.equal(tex.match(/\\begin\{figure\}/g)!.length, 2); // moved, not copied
  assert.match(tex, /\\begin\{figure\}\[tbp\]/); // an unknown placement is not written into the LaTeX
  const head = toLaTeX(`<html><body><section><h1>S</h1><p><span data-w="0" data-brk="page"></span>One</p></section></body></html>`);
  assert.match(head, /\\pagebreak \\enlargethispage\{10\\baselineskip\}\n\\section\{S\}\n\n\\rocsw\{0\}One/); // a page that starts with a heading breaks before it
  const start = toLaTeX(`<html><body><section><h1>S</h1><p><span data-w="0" data-brk="pageline"></span>One <span data-w="1" data-brk="line"></span>two</p><p><span data-w="2" data-brk="line"></span>Three</p></section></body></html>`);
  assert.match(start, /\\pagebreak \\enlargethispage\{10\\baselineskip\}\n\\section\{S\}\n\n\\rocsw\{0\}One \\linebreak \\rocsw\{1\}two\n\n\\rocsw\{2\}Three/); // no \\linebreak at a paragraph's start: LaTeX has no line to end there
  const hy = toLaTeX(`<html><body><section><h1>S</h1><p><span data-w="0"></span>Conf<span data-h="pageline"></span>erence <a href="https://x.org"><span data-w="1"></span>Know<span data-h="line"></span>ledge</a></p></section></body></html>`);
  assert.match(hy, /Conf-\\pagebreak\\linebreak \\enlargethispage\{10\\baselineskip\}erence \\href\{https:\/\/x\.org\}\{\\rocsw\{1\}Know-\\linebreak ledge\}/); // the break inside a word the browser hyphenated, also in a link
});

test("layoutTeX's kerns: before a paragraph, a list, an item and a heading (the outer one when two open together), never inside an item's paragraph", () => {
  const tex = toLaTeX(`<html><body><section><h1>A</h1><section><h1>B</h1><p><span data-w="0" data-v-h="3.5" data-v-p="1.25"></span>One</p><ul><li><p><span data-w="1" data-v-b="-0.75" data-v-p="9"></span>Two</p></li><li><p><span data-w="2" data-v-li="2"></span>Three</p></li></ul><p><span data-w="3" data-v-p="x}"></span>Four</p></section></section></body></html>`);
  assert.match(tex, /\\kern3.5pt\\relax\n\\section\{A\}\n\n\\subsection\{B\}\n\n\\kern1.25pt\\relax\n\\rocsw\{0\}One/);
  assert.match(tex, /\\kern-0.75pt\\relax\n\\begin\{itemize\}\n  \\item \\rocsw\{1\}Two\n  \\par\\kern2pt\\relax\n\\item \\rocsw\{2\}Three/);
  assert.doesNotMatch(tex, /kern9|kernNaN|x\}pt/); // not inside an item; a value that is not a number is dropped
});
