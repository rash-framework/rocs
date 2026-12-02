# rocs as a service (engine/server.ts): RASH -> LaTeX and PDF over HTTP on ROCS_PORT (8545). Writ's compose builds it from this repo's git URL.
# Not the evaluation toolchain (that is Containerfile, with Python and Java): Node, Chromium and TeX Live.
FROM docker.io/library/node:24-alpine
RUN corepack enable && corepack prepare pnpm@12.23.0 --activate
# PDF: headless Chromium (at /usr/bin/chromium, the default rocs looks for); Liberation stands in for Times, Arial and Courier.
# LaTeX source with its PDF (/latex.zip): TeX Live with latexmk and the publishers' classes it has (oup-authoring-template), and zip; other classes come from a mounted styles checkout (ROCS_STYLES, engine/src/library.ts).
RUN apk add --no-cache chromium font-liberation font-urw-base35 zip texlive texlive-xetex texlive-luatex texlive-latexextra texlive-mathscience texlive-binextra texmf-dist-publishers texmf-dist-fontsrecommended texmf-dist-fontsextra
WORKDIR /rocs
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
# shortcut: dev dependencies included, since the PDF route needs the optional peers (puppeteer-core, pagedjs, katex) that only devDependencies install.
RUN pnpm install --frozen-lockfile
COPY engine engine
ENV NODE_ENV=production ROCS_PORT=8545
USER node
EXPOSE 8545
CMD ["node", "engine/server.ts"]
