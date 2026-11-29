// The compiler's node entry point. Called by the Python front (python3 -m rocs); Writ imports src/index.ts directly.
//   node engine/cli.ts [--template <name>] [file.html]                                          LaTeX on stdout (template default: the paper's writ:style, else rash)
//   node engine/cli.ts --list                                                                   the template names, as a JSON array
//   node engine/cli.ts pdf --style <id> --out <dir> --name <name> [--base <dir>] [file.html]     the browser route: <out>/<name>.pdf (+ .print.html, .view.html) by Paged.js
//   node engine/cli.ts markup --style <id> [file.html]                                          the style's markup of the paper (what its CSS expects), on stdout
// The paper comes from the file, or stdin. --base is where its relative image paths resolve (default: the file's folder).
// Exit 2 on an unknown template, with "UnknownTemplateError: <message>" on stderr, so callers can tell a bad name from a crash.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { parseArgs } from "node:util";
import { exportLaTeX, TEMPLATES, UnknownTemplateError, VENUES } from "./src/index.ts";

const { values, positionals } = parseArgs({
  options: { template: { type: "string" }, list: { type: "boolean" }, style: { type: "string" }, out: { type: "string" }, name: { type: "string" }, base: { type: "string" } },
  allowPositionals: true,
});
const command = ["pdf", "markup"].includes(positionals[0]) ? positionals.shift() : "latex";
const file = positionals[0];

if (values.list) {
  console.log(JSON.stringify([...Object.keys(TEMPLATES), ...Object.keys(VENUES)]));
} else if (command === "latex") {
  try {
    process.stdout.write(await exportLaTeX(readFileSync(file ?? 0, "utf8"), values.template));
  } catch (e) {
    if (!(e instanceof UnknownTemplateError)) throw e;
    console.error(`UnknownTemplateError: ${e.message}`);
    process.exitCode = 2;
  }
} else {
  // loaded here: the PDF route needs the optional peer dependencies (puppeteer-core, pagedjs, katex) and the styles package
  const [{ MARKUP, STYLES }, { markup, exportPdf }] = await Promise.all([import("@writeditor/styles"), import("./src/pdf.ts")]);
  if (!values.style || !(values.style in STYLES)) throw new Error(`usage: engine/cli.ts pdf|markup --style <id> (one of styles/core/index.ts) [--out <dir> --name <name> --base <dir>] [file.html]`);
  const root = new URL("../", import.meta.url).pathname;
  const style = { cssFile: resolve(root, "node_modules/@writeditor/styles/dist", `${values.style}.css`), markup: MARKUP[values.style as keyof typeof MARKUP] };
  const rash = readFileSync(file ?? 0, "utf8");
  if (command === "markup") process.stdout.write(markup(rash, style));
  else {
    if (!values.out || !values.name) throw new Error("pdf needs --out and --name");
    await exportPdf(rash, style, resolve(values.out) + "/", values.name, resolve(values.base ?? (file ? dirname(resolve(file)) : ".")));
  }
}
