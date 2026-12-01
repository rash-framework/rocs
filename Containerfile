# Pinned toolchain for the evaluation. shortcut: tag not digest, pin by digest before the release tag.
FROM docker.io/library/node:24-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends latexmk texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended texlive-science texlive-fonts-extra texlive-publishers texlive-xetex texlive-luatex poppler-utils default-jre-headless chromium fonts-urw-base35 fonts-liberation2 cm-super && rm -rf /var/lib/apt/lists/*
# The TeX tree's OpenType fonts that a venue's class sets (CEUR's ceurart uses Libertinus and FontAwesome icons), for Chromium to print the paged PDF in the same face.
RUN printf '<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig><dir>/usr/share/texlive/texmf-dist/fonts/opentype/public/libertinus-fonts</dir><dir>/usr/share/texlive/texmf-dist/fonts/opentype/public/fontawesome5</dir></fontconfig>' > /etc/fonts/conf.d/60-libertinus.conf && fc-cache -f
# The evaluation is Python; its metrics use numpy (a layer of its own, so the TeX layers above stay cached).
RUN apt-get update && apt-get install -y --no-install-recommends python3-numpy && rm -rf /var/lib/apt/lists/*
# ROCS itself: the CLI (python3 -m rocs) and its web service. lxml validates RASH, web.py serves the page; the Saxon jar is bundled in libraries/.
RUN apt-get update && apt-get install -y --no-install-recommends python3-lxml python3-pip && pip install --break-system-packages lxml==5.3.0 web.py==0.62 && rm -rf /var/lib/apt/lists/*
WORKDIR /rocs
ENTRYPOINT ["python3", "-m", "rocs"]
