# rocs as a service (engine/server.ts): RASH -> LaTeX and PDF over HTTP on ROCS_PORT (8545). Writ's compose builds it from this repo's git URL.
# Not the evaluation toolchain (that is Containerfile, with TeX, Python and Java): Node and Chromium only.
FROM docker.io/library/node:24-alpine
RUN corepack enable && corepack prepare pnpm@12.23.0 --activate
# PDF: headless Chromium (at /usr/bin/chromium, the default rocs looks for); Liberation stands in for Times, Arial and Courier.
RUN apk add --no-cache chromium font-liberation
WORKDIR /rocs
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
# shortcut: dev dependencies included, since the PDF route needs the optional peers (puppeteer-core, pagedjs, katex) that only devDependencies install.
RUN pnpm install --frozen-lockfile
COPY engine engine
ENV NODE_ENV=production ROCS_PORT=8545
USER node
EXPOSE 8545
CMD ["node", "engine/server.ts"]
