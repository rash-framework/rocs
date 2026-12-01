import { test } from "node:test";
import assert from "node:assert/strict";
import { hyphenPoints, knuthPlass, planBreaks, softHyphens, type Item } from "./linebreak.ts";

const hy = (w: string) => { let s = "", f = 0; for (const i of hyphenPoints(w)) { s += w.slice(f, i) + "-"; f = i; } return s + w.slice(f); };
test("TeX's English hyphenation", () => {
  assert.equal(hy("hyphenation"), "hy-phen-ation");
  assert.equal(hy("typesetting"), "type-set-ting");
  assert.equal(hy("project"), "project"); // an exception
  assert.equal(hy("Table"), "Ta-ble");
  assert.equal(hy("cat"), "cat");
});
test("soft hyphens only in prose", () => {
  assert.equal(softHyphens("<p>a hyphenation</p><code>hyphenation</code>"), "<p>a hy­phen­ation</p><code>hyphenation</code>");
});
// words of width 10, spaces 2 (stretch 1), lines of 32: three words fit a line (34 > 32? no: 10+2+10+2+10 = 34) so two per line
const words = (n: number): Item[] => Array.from({ length: n }, (_, i) => [{ t: "box", w: 10 } as Item, { t: "glue", w: 2, y: 1, k: ["1", i, 1] } as Item]).flat().slice(0, -1);
test("Knuth–Plass", () => {
  const all: Item[] = [...words(4), { t: "glue", w: 0, y: 1e6 }, { t: "pen", w: 0, p: -10000, f: false }];
  assert.deepEqual(knuthPlass(all, 32, 32, 10000, true), [3]); // 2 + 2 words, broken at the second space
  assert.equal(knuthPlass([{ t: "box", w: 40 }, ...all.slice(-2)], 32, 32, 10000, true), null); // overfull
  const [b] = planBreaks([{ n: "1", first: 32, width: 32, items: words(4), dups: [["1", 9, 1]], lens: { "1": 9 } }]);
  assert.deepEqual(b.edits, [["1", 9, 1, ""], ["1", 0, 1, " "], ["1", 2, 1, " "]]);
  assert.deepEqual(b.last, ["1", 1]); // the last line's span starts at the chosen space
});

test("pdfLaTeX's english patterns (hyphen.tex), not ushyphmax: aca-demic only", () => {
  assert.deepEqual(hyphenPoints("academic"), [3]); // \showhyphens{academic} in pdfLaTeX
});
