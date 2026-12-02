// The LaTeX source of a paper as a zip a reader can rebuild: main.tex, the style's class files, the inline figures as files under img/,
// and main.pdf compiled from that main.tex with latexmk (main.log too, to see why when it is missing). Node only: it needs TeX Live.
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { exportLaTeX, templateOf } from "./venue.ts";
import { latexDirs } from "./library.ts";

const run = promisify(execFile);
const EXT: Record<string, string> = { "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp", "image/svg+xml": "svg" };
const ENGINES = ["pdflatex", "xelatex", "lualatex"];

/** Inline (data:) figures written to `dir`/img, the paper given back pointing at those files. */
export function extractImages(html: string, dir: string): string {
  let n = 0;
  return html.replace(/src="data:([^;,"]+)((?:;[^;,"]*)*),([^"]*)"/g, (_, type: string, params: string, body: string) => {
    const name = `img/figure-${++n}.${EXT[type.toLowerCase()] ?? "bin"}`;
    mkdirSync(join(dir, "img"), { recursive: true });
    writeFileSync(join(dir, name), /;base64/i.test(params) ? Buffer.from(body, "base64") : Buffer.from(decodeURIComponent(body)));
    return `src="${name}"`;
  });
}

/** The zip's bytes and whether main.pdf is in it (a class the image lacks or a TeX error leaves only the source and main.log). */
export async function latexSource(html: string, template?: string): Promise<{ zip: Buffer; pdf: boolean }> {
  const dir = mkdtempSync(join(tmpdir(), "rocs-tex-"));
  try {
    const name = templateOf(html, template), tex = await exportLaTeX(extractImages(html, dir), name); // an unknown template throws before any TeX runs
    writeFileSync(join(dir, "main.tex"), tex);
    // The style's class files from every library, the most specific last so it overwrites (library.ts says which are there).
    const dirs = latexDirs(name);
    for (const d of dirs.toReversed()) if (existsSync(join(d, "class"))) cpSync(join(d, "class"), dir, { recursive: true });
    const meta = dirs.map((d) => join(d, "venue.json")).filter(existsSync).map((f) => JSON.parse(readFileSync(f, "utf8")))[0] ?? {};
    const engine = ENGINES.includes(meta.engine) ? meta.engine : "pdflatex";
    // The paper is untrusted: no shell escape, and TeX reads and writes only inside this folder (paranoid open*_any).
    await run("latexmk", [`-${engine === "pdflatex" ? "pdf" : engine}`, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "main.tex"],
      { cwd: dir, timeout: 120_000, env: { ...process.env, openin_any: "p", openout_any: "p" } }).catch(() => {});
    const pdf = existsSync(join(dir, "main.pdf"));
    await run("zip", ["-qr", "out.zip", ".", "-x", "*.aux", "*.fls", "*.fdb_latexmk", "*.out", "*.xdv"], { cwd: dir });
    return { zip: readFileSync(join(dir, "out.zip")), pdf };
  } finally { rmSync(dir, { recursive: true, force: true }); }
}
