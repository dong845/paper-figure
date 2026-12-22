"""The figure on its page (2026-12-22): the delivered LaTeX was never compiled, so a caption's Unicode symbols, an
overfull line or type too small beside the body text reached the author."""
import json
import shutil

import pytest
from PIL import Image

from paperfig import page as PG
from paperfig.run import _latex, figure_tex


def test_caption_symbols_become_latex():
    assert _latex("a cut of *x*<sub>t</sub> by δ and ẑ") == r"a cut of $x_{t}$ by $\delta$ and $\hat{z}$"
    assert _latex("loss ℓ<sub>res</sub> over **x** ∈ ℝ") == r"loss $\ell_{\mathrm{res}}$ over $\mathbf{x}$ $\in$ $\mathbb{R}$"
    assert _latex(r"the loss $\mathcal{L}_{app}$ & 50% of it") == r"the loss $\mathcal{L}_{app}$ \& 50\% of it"  # TeX is kept
    assert _latex("*ToyNet* by José, 3 × 3, U<sub>h</sub>") == r"\textit{ToyNet} by José, 3 $\times$ 3, $U_{h}$"
    assert _latex("a decoder D_a gives π_s⁺, v_eff and M̄_k, not cg_dc") == \
        r"a decoder $D_{a}$ gives $\pi_{s}^{+}$, $v_{\mathrm{eff}}$ and $\bar{M}_{k}$, not cg\_dc"
    assert _latex("x² + y₀") == "$x^{2}$ + $y_{0}$"
    assert _latex("costs $5 and $6") == r"costs \$5 and \$6"


def _deliver(tmp_path, venue, caption="Overview of *ToyNet*: δ scales *x*<sub>t</sub>."):
    out = tmp_path / "out"
    out.mkdir()
    Image.new("RGB", (825, 300), "#dbeafe").save(out / "fig.pdf", resolution=120)
    (out / "fig.scene.json").write_text(json.dumps({"width": "double"}))
    (out / "report.md").write_text(f"## Figure\nx\n\n## Caption draft\n{caption}\n")
    rec = {"paper": {"title": "ToyNet"}, "figure": {"type": "overview", "venue": venue}}
    return out, rec, figure_tex(out, rec).read_text()


def test_an_acm_figure_carries_a_description(tmp_path):
    _, _, tex = _deliver(tmp_path, "acm-sigconf")
    assert "\\Description{Overview of ToyNet" in tex and tex.index("\\Description") < tex.index("\\caption")
    (tmp_path / "b").mkdir()
    assert "\\Description" not in _deliver(tmp_path / "b", "cvpr")[2]


def test_without_latex_it_says_so(tmp_path, monkeypatch):
    out, rec, _ = _deliver(tmp_path, "cvpr")
    monkeypatch.setattr(PG, "engine", lambda: None)
    png, notes = PG.compile_page(out, rec)
    assert png is None and "not compiled" in notes[0]


@pytest.mark.skipif(not (shutil.which("tectonic") or shutil.which("pdflatex")), reason="no LaTeX here")
def test_the_figure_is_compiled_at_its_place_in_the_venue_column(tmp_path):
    out, rec, _ = _deliver(tmp_path, "cvpr", caption="Overview. " + "The caption says far too much about it. " * 30)
    png, notes = PG.compile_page(out, rec)
    if png is None and "download" in " ".join(notes):
        pytest.skip("LaTeX packages could not be fetched")
    im = Image.open(png).convert("RGB")
    assert abs(im.width / im.height - 8.5 / 11) < 0.01
    blue = sum(1 for p in im.resize((85, 110)).getdata() if abs(p[0] - 219) < 6 and p[2] > 248)
    assert blue > 85 * 0.7 * 15  # the figure spans the text width at the top of a page
    assert any("caption" in n and "lines" in n for n in notes)
