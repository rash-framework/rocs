import { test } from "node:test";
import assert from "node:assert/strict";
import { texOnly, type Item } from "./linebreak.ts";

test("texOnly: LaTeX's breaks, before a word that starts its line or inside the words before one that does not", () => {
  const box: Item = { t: "box", w: 10 }, glue: Item = { t: "glue", w: 3, y: 1, z: 1 }, mark = (m: string): Item => ({ t: "mark", w: 0, m });
  const items: Item[] = [mark("0"), box, glue, mark("1"), box, glue, mark("2"), box, { t: "pen", w: 3, p: 50, f: true }, box, glue, mark("3"), box];
  const tex = new Map([["0", { line: "1 700", x: 0 }], ["1", { line: "1 700", x: 50 }], ["2", { line: "1 690", x: 0 }], ["3", { line: "1 680", x: 400000 }]]);
  assert.deepEqual([...texOnly(items, tex)!], [5, 8]); // the space before "2"; the hyphen in the word before "3", not the space
  assert.equal(texOnly([box, glue, box], tex), undefined);
  // a line that opens with a protruded quote does not move the left edge off the other lines
  tex.set("3", { line: "1 680", x: -87000 });
  assert.deepEqual([...texOnly(items, tex)!], [5, 10]);
});

test("align: the measured text's offsets in a source with more whitespace", async () => {
  const { align } = await import("./pdf.ts");
  assert.deepEqual(align("a  b", "a b"), [0, 1, 3, 4]); // the space Paged.js lost beside an inline element
  assert.deepEqual(align("ab", "ab"), [0, 1, 2]);
  assert.equal(align("a b", "ab c"), null);
  assert.equal(align("abc", "ab"), null);
});
