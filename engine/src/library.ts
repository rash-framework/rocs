// The styles rocs can export to, and which of them it can compile to a PDF, from its style libraries (venue.ts: ROCS_STYLES, then the
// styles package). Which styles a person may use (a community install's set, an account's subscriptions) is the caller's business:
// rocs only says what it has. Node only.
import { execFile } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { promisify } from "node:util";
import { STYLES } from "@rash-framework/styles";
import { TEMPLATES } from "./latex.ts";
import { libraries, VENUES } from "./venue.ts";

const run = promisify(execFile);

/** Every folder a style's LaTeX side is in, most specific first (a style can be missing from some). */
export const latexDirs = (id: string) => libraries().map((l) => join(l, "venues", id, "latex")).filter(existsSync);

/** The files a style's LaTeX loads by name: its class and packages, from the preamble (built-in) or the stylesheet (XSLT venue). */
export function requires(id: string): string[] {
  const src = id in VENUES ? readFileSync(VENUES[id], "utf8") : TEMPLATES[id as keyof typeof TEMPLATES]?.preamble ?? "";
  const names = (cmd: string, ext: string) => [...src.matchAll(new RegExp(`\\\\${cmd}(?:\\[[^\\]]*\\])?\\{([^}]+)\\}`, "g"))].flatMap((m) => m[1].split(",").map((n) => n.trim() + ext));
  return [...new Set([...names("documentclass", ".cls"), ...names("usepackage", ".sty")])];
}

export type StyleInfo = { id: string; name: string; pdf: boolean; missing: string[] };

/** Each style rocs exports LaTeX for, and whether TeX finds every file it loads (in a library's class/ folder or in TeX Live). */
export async function styleList(): Promise<StyleInfo[]> {
  const ids = [...new Set([...Object.keys(TEMPLATES), ...Object.keys(VENUES)])];
  const need = new Map(ids.map((id) => [id, requires(id)]));
  const all = [...new Set([...need.values()].flat())];
  // One kpsewhich for every name: it prints the path of each file TeX Live has. No TeX at all: nothing compiles.
  const tex = await run("kpsewhich", all).then((r) => r.stdout, (e) => e.code === "ENOENT" ? null : e.stdout ?? "");
  const found = new Set((tex ?? "").split("\n").map((p) => p.split("/").pop()));
  return ids.map((id) => {
    const own = new Set(latexDirs(id).flatMap((d) => existsSync(join(d, "class")) ? readdirSync(join(d, "class")) : []));
    const missing = tex === null ? ["TeX Live"] : need.get(id)!.filter((f) => !own.has(f) && !found.has(f));
    return { id, name: (STYLES as Record<string, { name: string }>)[id]?.name ?? TEMPLATES[id as keyof typeof TEMPLATES]?.name ?? id, pdf: !missing.length, missing };
  });
}
