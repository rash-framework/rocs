import { test } from "node:test";
import assert from "node:assert/strict";
import { planFromMarks } from "./pdf.ts";

test("LaTeX's marks give page starts, top, bottom and float-page floats", () => {
  const w = (k: string, p: number, y: number) => ({ f: false, k, p, y }), f = (k: string, p: number, y: number) => ({ f: true, k, p, y });
  const ops = planFromMarks([w("0", 1, 700), f("0", 1, 50), w("1", 1, 100), f("1", 2, 900), f("2", 3, 500), w("2", 4, 700), w("3", 4, 600)]);
  assert.deepEqual(ops.map(({ w, figs, brk, text }) => ({ w, figs, brk, text })), [
    { w: "2", figs: [["0", "bottom"], ["1", "page"], ["2", "page"]], brk: ["1", "2"], text: true }, // page 2: no words, a float page; so is page 3
  ]);
});
