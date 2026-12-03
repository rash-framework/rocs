"""The tester's per-style plumbing: venue.json manifests and the new-style scaffold."""
import json, subprocess, sys
from evaluation.paths import ROOT, STYLES  # the styles checkout, not the npm package
SCAFFOLD = ROOT / "evaluation/new_style.py"


def test_every_venue_manifest_names_its_sample():
    manifests = sorted(STYLES.glob("venues/*/latex/venue.json"))
    assert manifests, "no venue.json found: the tester would know no style"
    for m in manifests:
        assert isinstance(json.loads(m.read_text()).get("sample"), str), m


def scaffold(root, *args):
    return subprocess.run([sys.executable, str(SCAFFOLD), *args, "--root", str(root)], capture_output=True, text=True)


def test_new_style_scaffold_creates_and_registers(tmp_path):
    (tmp_path / "core").mkdir()
    (tmp_path / "core/index.ts").write_text('import { rash } from "../venues/rash/index.ts";\nimport { arxiv } from "../venues/arxiv/index.ts";\n\nexport const STYLES = { rash, arxiv } as const;\n')
    (tmp_path / ".gitignore").write_text("node_modules/\n")
    r = scaffold(tmp_path, "sn", "Springer Nature")
    assert r.returncode == 0, r.stderr
    for f in ["style.css", "index.ts", "latex/venue.json", "latex/SOURCE.txt", "latex/export.xsl"]:
        assert (tmp_path / "venues/sn" / f).is_file(), f
    assert not (tmp_path / "venues/sn/editor.css").exists(), "the editor takes the style as it is"
    assert ".paper-pdf" not in (tmp_path / "venues/sn/style.css").read_text().split("*/")[-1], "bare RASH selectors"
    assert 'css: scoped(CSS["sn/style"])' in (tmp_path / "venues/sn/index.ts").read_text()
    index = (tmp_path / "core/index.ts").read_text()
    assert 'import { sn } from "../venues/sn/index.ts";' in index and "STYLES = { rash, arxiv, sn }" in index
    assert (tmp_path / ".gitignore").read_text() == "node_modules/\n", "class/ and sample/ are ignored by the styles' general rules"
    assert 'name: "Springer Nature"' in (tmp_path / "venues/sn/index.ts").read_text()
    assert scaffold(tmp_path, "sn", "again").returncode != 0, "never overwrite an existing style"
    (tmp_path / "venues/xo/latex").mkdir(parents=True)
    (tmp_path / "venues/xo/latex/export.xsl").write_text("<x/>")
    assert scaffold(tmp_path, "xo", "XSLT only").returncode == 0, "a folder that only has export.xsl is filled in"
    assert (tmp_path / "venues/xo/latex/export.xsl").read_text() == "<x/>" and (tmp_path / "venues/xo/style.css").is_file()
    assert scaffold(tmp_path, "Bad-Id", "x").returncode != 0, "ids are lowercase letters and digits"


def test_formulas_counts_math_reaching_each_output(tmp_path):
    from evaluation.runner import formulas
    (tmp_path / "a.tex").write_text("$x$ and \\$5 % $not$\n\\begin{equation}y\\end{equation} \\(z\\) $$w$$ \\begin{align*}a\\end{align*}")
    (tmp_path / "a.print.html").write_text('<span class="katex">x</span><span class="katex-error">y</span>')
    assert formulas("ts", tmp_path / "p.html", tmp_path, "a") == 5
    assert formulas("paged", tmp_path / "p.html", tmp_path, "a") == 1
    assert formulas("ts", tmp_path / "p.html", tmp_path, "missing") is None
