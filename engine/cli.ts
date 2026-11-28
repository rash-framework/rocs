// The compiler's node entry point: RASH in, LaTeX out. Called by the Python front (python3 -m compiler, engine ts); Writ imports src/index.ts directly.
//   node compiler/cli.ts [--template <name>] [file.html]    LaTeX on stdout (stdin when no file; template default: the paper's writ:style, else rash)
//   node compiler/cli.ts --list                             the template names, as a JSON array
// Exit 2 on an unknown template, with "UnknownTemplateError: <message>" on stderr, so callers can tell a bad name from a crash.
import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { exportLaTeX, TEMPLATES, UnknownTemplateError, VENUES } from "./src/index.ts";

const { values, positionals } = parseArgs({ options: { template: { type: "string" }, list: { type: "boolean" } }, allowPositionals: true });

if (values.list) {
  console.log(JSON.stringify([...Object.keys(TEMPLATES), ...Object.keys(VENUES)]));
} else {
  try {
    process.stdout.write(await exportLaTeX(readFileSync(positionals[0] ?? 0, "utf8"), values.template));
  } catch (e) {
    if (!(e instanceof UnknownTemplateError)) throw e;
    console.error(`UnknownTemplateError: ${e.message}`);
    process.exitCode = 2;
  }
}
