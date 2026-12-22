"""The paper's letter styles (2026-12-22): text extraction loses them, so a calligraphic loss or a bold vector was
relettered as a plain italic in every README figure. The PDF's fonts and the LaTeX source still know."""
import json

import pytest

from paperfig import notation as N
from paperfig import rebuild as RB


def _chars(*runs):
    return [(c, font) for text, font in runs for c in text]


def test_styles_are_read_from_the_fonts():
    got = N.from_chars(_chars(("L", "CMSY10"), ("rec", "CMMI7"), ("=∥", "CMSY10"), ("x", "CMBX10"), ("−", "CMSY10"), ("y", "CMMI10"),
                              ("∈", "CMSY10"), ("R", "MSBM10"), ("ϵ", "CMMIB10"), ("g", "EUFM10")))
    assert got["L"] == {"calligraphic": 1} and got["x"] == {"bold": 1} and got["y"] == {"italic": 1}
    assert got["R"] == {"blackboard": 1} and got["ϵ"] == {"bold italic": 1} and got["g"] == {"fraktur": 1}


def test_words_in_a_bold_heading_and_unicode_math_letters():
    got = N.from_chars(_chars(("3 A Simple Method", "CMBX12"), ("𝒟", "CambriaMath"), ("𝐱", "CambriaMath"), ("ℒ", "XITSMath")))
    assert "A" not in got and "S" not in got  # a heading is no notation
    assert got["D"] == {"calligraphic": 1} and got["x"] == {"bold": 1} and got["L"] == {"calligraphic": 1}


def test_a_bold_letter_from_the_text_font_is_a_vector():
    """Times papers set \\mathbf in the text font's bold: v beside math is a symbol, a bold word is not."""
    got = N.from_chars(_chars(("where ", "TeXGyreTermesX-Regular"), ("v", "TeXGyreTermesX-Bold"), ("𝑔", "NewTXMI7"),
                              ("Loss term.", "TeXGyreTermesX-Bold"), ("x", "ABCDEF+NimbusRomNo9L-Medi"), ("=", "CMR10")))
    assert got["v"] == {"bold": 1} and got["x"] == {"bold": 1} and "L" not in got and "t" not in got


def test_styles_are_read_from_latex_macros_too():
    got = N.from_tex(r"\newcommand{\vx}{\mathbf{x}} \def\loss{\mathcal L} We set $\loss = \| \bm{\theta} y \|$ in $\mathbb{R}^{N}$.")
    assert got["x"]["bold"] == 1 and got["L"]["calligraphic"] == 1 and got["θ"]["bold italic"] == 1
    assert got["R"]["blackboard"] == 1 and got["y"] == {"italic": 1} and got["N"] == {"italic": 1}


def test_a_real_pdf(tmp_path):
    plt = pytest.importorskip("matplotlib.pyplot")
    with plt.rc_context({"pdf.fonttype": 42, "mathtext.fontset": "cm"}):
        f = plt.figure()
        f.text(0.1, 0.5, r"$\mathcal{L} = f(\mathbf{x}, y)$")
        f.savefig(tmp_path / "p.pdf")
        plt.close(f)
    got = N.read(tmp_path / "p.pdf")
    assert got["L"] == {"calligraphic": 1} and got["y"] == {"italic": 1}


def _scene(tmp_path, text, letters):
    (tmp_path / "method.txt").write_text("text")
    (tmp_path / "notation.json").write_text(json.dumps({"letters": letters}))
    s = {"elements": [{"id": "l_app", "kind": "box", "box": [0, 0, 100, 50], "text": text}], "edges": []}
    return [m for _, c, m in RB.check_scene(s, text_path=tmp_path / "method.txt") if c == "notation"]


def test_a_label_in_the_wrong_style_is_named(tmp_path):
    cal = {"L": {"calligraphic": 12}, "x": {"bold": 30, "italic": 2}, "D": {"calligraphic": 3, "italic": 9}}
    got = _scene(tmp_path, "<i>L</i><sub>app</sub>", cal)
    assert len(got) == 1 and "l_app" in got[0] and "mathcal{L}" in got[0] and "12" in got[0]
    assert _scene(tmp_path, "<b>x</b> in <i>D</i>", cal) == []  # D is both in the paper: the reader decides
    assert "bold" in _scene(tmp_path, "$x_t$", cal)[0]
    assert _scene(tmp_path, r"$\mathcal{L}_{app}(\mathbf{x})$ Loss", cal) == []


def test_extract_keeps_the_styles_and_the_method_pages(tmp_path, capsys):
    """Equations read from damaged text were guessed at; the page itself shows them."""
    from paperfig.__main__ import main
    plt = pytest.importorskip("matplotlib.pyplot")
    from matplotlib.backends.backend_pdf import PdfPages
    words = lambda w, n: "\n".join(" ".join(f"{w}{i}{j}" for j in range(9)) for i in range(n))  # noqa: E731
    with plt.rc_context({"pdf.fonttype": 42, "mathtext.fontset": "cm"}), PdfPages(tmp_path / "p.pdf") as pdf:
        for head, body in (("1 Introduction", words("intro", 30)), ("2 Method", words("step", 30)),
                           ("3 Experiments", words("table", 30)), ("4 Conclusion", words("end", 30))):
            f = plt.figure(figsize=(8.5, 11))
            f.text(0.1, 0.9, head, fontsize=14)
            f.text(0.1, 0.2, body, fontsize=9)
            f.text(0.1, 0.1, r"$\mathcal{L} = \mathcal{L} + y$")
            pdf.savefig(f)
            plt.close(f)
    out = tmp_path / "in" / "method.txt"
    out.parent.mkdir()
    main(["extract", str(tmp_path / "p.pdf"), "--method-only", "--out", str(out)])
    got = json.loads((out.parent / "notation.json").read_text())["letters"]
    assert got["L"]["calligraphic"] == 8
    assert (out.parent / "pages" / "p2.png").is_file()
    from paperfig.extract import method_pages
    assert [p.name for p in method_pages(tmp_path / "p.pdf", words("step", 30), tmp_path / "pg")] == ["p2.png"]
    assert "calligraphic L" in capsys.readouterr().out
    blind = tmp_path / "b" / "method.txt"
    blind.parent.mkdir()
    main(["extract", str(tmp_path / "p.pdf"), "--method-only", "--blind", "--out", str(blind)])
    assert not (blind.parent / "pages").exists()  # a page shows the paper's own figure
