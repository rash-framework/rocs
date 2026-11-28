**Citation:** Di Iorio, A., Gonzalez-Beltran, A., Osborne, F., Peroni, S., Poggi, F., Vitali, F. (2016). It ROCS! The RASH Online Conversion Service. To appear in the Companion Volume of the Proceedings of the [25th International World Wide Web Conference (WWW 2016)](http://www2016.ca/). Available in [RASH](https://rawgit.com/essepuntato/rash/master/papers/rash-poster-www2016.html) and [PDF](https://rawgit.com/essepuntato/rash/master/papers/rash-poster-www2016.pdf).

# ROCS: the RASH conversion toolkit

RASH in; LaTeX, PDF, validation out; ODT and DOCX in. One command, run locally or in the container.

```sh
make setup                                                       # once: .venv (lxml, web.py) and node_modules; then use bin/rocs instead of python3 -m rocs
python3 -m rocs convert paper.html [--style arxiv] [-o out/]     # LaTeX (engine ts, default), or --engine rocs --style lncs|icps|acm-j-l|peerj (the XSLT)
python3 -m rocs pdf paper.html --style rash -o out/              # the style's CSS, Paged.js, Chromium (CHROMIUM=/path to it)
python3 -m rocs check paper.html                                 # validate against the RASH grammar
python3 -m rocs import paper.docx -o rash/                       # ODT/DOCX -> RASH
python3 -m rocs styles --json                                    # what each engine knows
python3 -m rocs serve 9000                                       # the original web page at http://localhost:9000/rocs
```

In the container (LaTeX, Chromium, Java, Saxon included): `make eval-build`, then `podman run --rm -v .:/rocs:Z rocs convert paper.html`.

| Folder | What |
|---|---|
| `rocs/` | the CLI and the engines (`engines.py`), the web service (`web.py`) |
| `engine/` | TypeScript: the LaTeX body walker and the XSLT venues (`../styles`) |
| `renderer/` | TypeScript: the browser PDF |
| `libraries/` | the XSLT stylesheets, their LaTeX classes, Saxon, the RASH grammar, the ODT/DOCX converters |
| `evaluation/`, `data/`, `tests/` | the tester and its numbers; see `docs/compiler.md` and `docs/PLAN.md` |

Needs the sibling `../styles` repo (venues) and `git submodule update --init` for the tester.

## The original service

# The RASH Online Conversion Service (ROCS)

The *RASH Online Conversion Service*, or *ROCS*, is a Python web application based on [web.py](http://webpy.org) that allows one to convert an ODT document written according to the [simple  guidelines](https://rawgit.com/essepuntato/rash/master/documentation/rash-in-odt.odt) into RASH, and from RASH into LaTeX compliant with the [Springer LNCS LaTeX class](https://www.springer.com/computer/lncs?SGWID=0-164-6-793341-0) and [ACM ICPS class](https://www.acm.org/publications/proceedings-template).

For running the service, one has to call the script ``start.sh`` followed by the port where to made available the service, e.g.:

<pre><code>./start.sh 9000</code></pre>

For using the service, open a browser and access to the URL ``http://localhost:[port]/rocs``. If you call the service as suggested above on the port 9000, the URL to access with the browser will be ``http://localhost:9000/rocs``.

Please run the script ``stop.sh`` to stop the service.

## Online version

An online version of *ROCS* is available at http://dasplab.cs.unibo.it/rocs.


## Requirements

* [web.py](http://webpy.org/)
* [lxml](http://lxml.de/)

### Installation steps on Max OS X

1. pip install web.py
1. brew install libxml2
1. xcode-select --install
1. pip install lxml