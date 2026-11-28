// The browser rendering as a command: what a style looks like on screen, printed to PDF by Paged.js. Not a compiler: it emulates the venue with CSS, as Writ does.
//   node renderer/cli.ts pdf --style <id> --out <dir> --name <name> [--base <dir>] [file.html]    writes <out>/<name>.pdf (+ .print.html, .view.html)
//   node renderer/cli.ts markup --style <id> [file.html]                                         the style's markup of the paper (what its CSS expects), on stdout
// The paper comes from the file, or stdin. --base is where its relative image paths resolve (default: the file's folder).
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { parseArgs } from "node:util";
import { MARKUP, STYLES } from "@writeditor/styles";
import { markup, exportPdf, type PdfStyle } from "./index.ts";

const root = new URL("../", import.meta.url).pathname;
const { values, positionals } = parseArgs({ options: { style: { type: "string" }, out: { type: "string" }, name: { type: "string" }, base: { type: "string" } }, allowPositionals: true });
const [command, file] = positionals;
if (!values.style || !["pdf", "markup"].includes(command)) throw new Error("usage: renderer/cli.ts pdf|markup --style <id> [--out <dir> --name <name> --base <dir>] [file.html]");
if (!(values.style in STYLES)) throw new Error(`${values.style} is not registered in styles/src/index.ts`);

const style: PdfStyle = { cssFile: resolve(root, "node_modules/@writeditor/styles/dist", `${values.style}.css`), markup: MARKUP[values.style as keyof typeof MARKUP] };
const rash = readFileSync(file ?? 0, "utf8");

if (command === "markup") process.stdout.write(markup(rash, style));
else {
  if (!values.out || !values.name) throw new Error("pdf needs --out and --name");
  await exportPdf(rash, style, resolve(values.out) + "/", values.name, resolve(values.base ?? (file ? dirname(resolve(file)) : ".")));
}
