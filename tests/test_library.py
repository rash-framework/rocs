import json, os, subprocess
from conftest import ROOT


def test_styles_list_what_tex_needs_and_libraries_supply(tmp_path):
    """GET /styles: a style's class in a ROCS_STYLES library counts as present; one nowhere is listed as missing."""
    cls = tmp_path / "venues/arxiv/latex/class"
    cls.mkdir(parents=True)
    (cls / "PRIMEarxiv.sty").write_text("")
    r = subprocess.run(["node", "-e", 'import("./engine/src/library.ts").then(async (m) => console.log(JSON.stringify({ req: m.requires("arxiv"), list: await m.styleList() })))'],
                       capture_output=True, text=True, cwd=ROOT, env={**os.environ, "ROCS_STYLES": str(tmp_path)}, check=True)
    out = json.loads(r.stdout)
    assert {"article.cls", "PRIMEarxiv.sty", "natbib.sty"} <= set(out["req"])
    styles = {s["id"]: s for s in out["list"]}
    assert {"rash", "amsart", "arxiv", "ceur"} <= set(styles)
    assert "PRIMEarxiv.sty" not in styles["arxiv"]["missing"]
    assert styles["arxiv"]["name"] == "arXiv preprint"
    for s in styles.values():
        assert s["pdf"] == (not s["missing"])
