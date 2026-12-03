// LaTeX for a venue whose class needs its own front matter, done with an XSLT stylesheet over the paper's RASH head.
// Node only: the stylesheet is read from disk. The input must be well-formed XML, which RASH is.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { parseHTML } from "linkedom";
import { Xslt, XmlParser } from "xslt-processor";
import { toLaTeX, tex as escapeTex, TEMPLATES, bodyPackages } from "./latex.ts";

/** The installed @rash-framework/styles package. */
export const styles = dirname(fileURLToPath(import.meta.resolve("@rash-framework/styles/package.json")));
/** Style libraries, folders laid out like the styles repo: ROCS_STYLES (":"-separated, a mounted checkout with the third-party classes), then the package. First wins. */
export const libraries = () => [...(process.env.ROCS_STYLES?.split(":").filter(Boolean) ?? []), styles];
/** A style that exports through XSLT carries its own stylesheet: <library>/venues/<id>/latex/export.xsl. No registry here. */
export const VENUES: Record<string, string> = Object.fromEntries(libraries().reverse().flatMap((l) => existsSync(`${l}/venues`) ? readdirSync(`${l}/venues`).map((id) => [id, `${l}/venues/${id}/latex/export.xsl`]) : []).filter(([, f]) => existsSync(f)));
export type Venue = string;

/** An unknown template name; callers map it to a bad request. */
export class UnknownTemplateError extends Error {}

export async function toLaTeXVenue(html: string, venue: Venue): Promise<string> {
  // amsart already puts the abstract before \maketitle, which gives clean cut points; the stylesheet re-places both.
  const doc = parseHTML(html).document;
  const pages = Math.floor(Number(doc.querySelector(`meta[property="writ:${venue}.firstPageSections"]`)?.getAttribute("content")));
  const tex = toLaTeX(html, "amsart", venue === "cambridge" ? { natbib: true, cup: true, copbreak: pages > 0 ? pages : 3 } : { natbib: true });
  const abstract = tex.match(/\\begin\{abstract\}\n([\s\S]*?)\\end\{abstract\}/)?.[1].trim() ?? "";
  const body = tex.slice(tex.indexOf("\\maketitle\n") + "\\maketitle\n".length, tex.lastIndexOf("\\end{document}"));
  const p = new XmlParser();
  // The stylesheet copies head values as they are: escaping per character in XSLT is too slow for a long string, so it is done here.
  const text = (v: string) => escapeTex(parseHTML(`<p>${v}</p>`).document.querySelector("p")!.textContent ?? "").replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  const xml = html.replace(/ xmlns="[^"]*"/, "") // plain XPath names: no XHTML namespace to bind
    .replace(/(<meta\b[^>]*?\scontent=")([^"]*)"/g, (_, a, v) => `${a}${text(v)}"`).replace(/(<title\b[^>]*>)([^<]*)/, (_, a, v) => a + text(v));
  const out = await new Xslt({ escape: false, parameters: [{ name: "abstract", value: abstract }, { name: "body", value: body.replace(/^\n+/, "") }] })
    .xsltProcess(p.xmlParse(xml), p.xmlParse(readFileSync(VENUES[venue], "utf8")));
  return out.replace(/^(\\documentclass.*)$/m, (l) => l + bodyPackages(body)); // the venue's preamble replaces amsart's, so the body's own packages go after its class
}

/** The template a paper exports with: the one asked for, else its own `writ:style`, else rash. */
export const templateOf = (html: string, template?: string) => template || parseHTML(html).document.querySelector('meta[property="writ:style"]')?.getAttribute("content") || "rash";

/** LaTeX for any template by name (default: the paper's own `writ:style`): the built-in preambles, or an XSLT venue. */
export async function exportLaTeX(html: string, template?: string): Promise<string> {
  template = templateOf(html, template);
  if (template in VENUES) return toLaTeXVenue(html, template);
  if (!(template in TEMPLATES)) throw new UnknownTemplateError(`Unknown template "${template}"; use ${[...Object.keys(TEMPLATES), ...Object.keys(VENUES)].join(", ")}`);
  return toLaTeX(html, template as keyof typeof TEMPLATES);
}
