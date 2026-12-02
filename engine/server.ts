// rocs over HTTP, for Writ and other apps that run it as a service (service.Containerfile):
//   POST /latex[?template=<name>]   RASH in the body -> LaTeX (template default: the paper's writ:style, else rash)
//   POST /latex.zip[?template=<name>] RASH in the body -> zip of main.tex, class files, img/ and main.pdf built by latexmk (header X-Rocs-Pdf: 1 or 0);
//                                    class files come from the style libraries: ROCS_STYLES (a mounted styles checkout), then the styles package
//   POST /pdf[?style=<id>]          RASH in the body -> PDF, printed by Paged.js in headless Chromium (style default: as above)
//   GET  /styles                    JSON [{ id, name, pdf, missing }]: every LaTeX style, and whether TeX finds the files it loads (src/library.ts)
//   GET  /health                    "ok"
// An unknown template or style is a 400 with the message, so callers can tell a bad name from a crash.
// shortcut: no auth and images read like the CLI's (file:// pages in Chromium); keep it on a private network behind the app, never published.
import { createServer } from "node:http";
import { exportLaTeX, UnknownTemplateError } from "./src/index.ts";
import { latexSource } from "./src/source.ts";
import { styleList } from "./src/library.ts";

const PORT = Number(process.env.ROCS_PORT ?? 8545), MAX = 50 * 1024 * 1024; // papers carry their images inline
class TooLarge extends Error {}

const body = async (req: AsyncIterable<Buffer>) => {
  const parts: Buffer[] = []; let n = 0;
  for await (const c of req) { if ((n += c.length) > MAX) throw new TooLarge(); parts.push(c); }
  return Buffer.concat(parts).toString("utf8");
};

createServer(async (req, res) => {
  const url = new URL(req.url ?? "/", "http://rocs");
  const send = (code: number, data: string | Uint8Array, type = "text/plain; charset=utf-8") => { res.writeHead(code, { "Content-Type": type }); res.end(data); };
  try {
    if (req.method === "GET" && url.pathname === "/health") return send(200, "ok");
    if (req.method === "GET" && url.pathname === "/styles") return send(200, JSON.stringify(await styleList()), "application/json");
    if (req.method !== "POST" || !["/latex", "/latex.zip", "/pdf"].includes(url.pathname)) return send(404, "Not found");
    const rash = await body(req);
    if (url.pathname === "/latex") return send(200, await exportLaTeX(rash, url.searchParams.get("template") ?? undefined), "application/x-tex; charset=utf-8");
    if (url.pathname === "/latex.zip") {
      const { zip, pdf } = await latexSource(rash, url.searchParams.get("template") ?? undefined);
      res.setHeader("X-Rocs-Pdf", pdf ? "1" : "0");
      return send(200, zip, "application/zip");
    }
    const { printPdf, pdfStyle } = await import("./src/pdf.ts"); // on demand, as in the CLI: it needs Chromium and the optional peer dependencies
    send(200, await printPdf(rash, pdfStyle(rash, url.searchParams.get("style") ?? undefined)), "application/pdf");
  } catch (e) {
    if (e instanceof TooLarge) return send(413, "Paper too large");
    if (e instanceof UnknownTemplateError) return send(400, e.message);
    console.error(e);
    send(500, "rocs failed; see its log");
  }
}).listen(PORT, () => console.log(`rocs listening on :${PORT}`));
