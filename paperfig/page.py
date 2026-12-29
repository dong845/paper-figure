"""The delivered figure on a page like the paper's: `figure.tex` compiled at the venue's text and column widths beside body
text, so the type size, the caption and the LaTeX itself are seen before the author pastes them."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

_MATH = {"×": r"\times", "−": "-", "·": r"\cdot", "≤": r"\leq", "≥": r"\geq", "≈": r"\approx", "≠": r"\neq", "±": r"\pm",
         "∈": r"\in", "∉": r"\notin", "∼": r"\sim", "∝": r"\propto", "∞": r"\infty", "∂": r"\partial", "∇": r"\nabla",
         "⊙": r"\odot", "⊕": r"\oplus", "⊗": r"\otimes", "⊖": r"\ominus", "∘": r"\circ", "∥": r"\|", "→": r"\rightarrow",
         "←": r"\leftarrow", "↔": r"\leftrightarrow", "↑": r"\uparrow", "↓": r"\downarrow", "⇒": r"\Rightarrow", "∑": r"\sum",
         "∏": r"\prod", "√": r"\surd", "ℓ": r"\ell", "ϵ": r"\epsilon", "ε": r"\varepsilon", "φ": r"\varphi", "ϕ": r"\phi",
         "ℝ": r"\mathbb{R}", "ℂ": r"\mathbb{C}", "ℤ": r"\mathbb{Z}", "ℕ": r"\mathbb{N}", "𝔼": r"\mathbb{E}", "ℒ": r"\mathcal{L}",
         "†": r"\dagger", "⊤": r"\top", "∩": r"\cap", "∪": r"\cup", "⟨": r"\langle", "⟩": r"\rangle", "′": "'"}
for _n, _c in zip("alpha beta gamma delta zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau chi psi omega Gamma "
                  "Delta Theta Lambda Xi Pi Sigma Phi Psi Omega".split(), "αβγδζηθικλμνξπρστχψωΓΔΘΛΞΠΣΦΨΩ"):
    _MATH[_c] = "\\" + _n
_ACCENT = {"\u0302": "hat", "\u0303": "tilde", "\u0304": "bar", "\u0305": "bar", "\u0307": "dot"}


def _symbol(t: str) -> str:
    """One symbol, with its accent, as TeX math."""
    base, marks = t[0], [m for m in t[1:] if m in _ACCENT]
    out = _MATH.get(base, base)
    for m in marks:
        out = f"\\{_ACCENT[m]}{{{out}}}"
    return out


def _script(t: str) -> str:
    t = unicodedata.normalize("NFD", re.sub(r"[*]", "", t))
    t = re.sub(r"[A-Za-z]{2,}", lambda m: f"\\mathrm{{{m.group(0)}}}", t)
    return re.sub("[" + "".join(map(re.escape, _MATH)) + "]", lambda m: _MATH[m.group(0)] + " ", t).strip()


def latex(text: str) -> str:
    """A caption written in Markdown (*x*<sub>t</sub>, δ, $…$) as LaTeX text."""
    held: list = []

    def hold(tex: str) -> str:
        held.append(tex)
        return f"\x00{len(held) - 1}\x00"
    t = re.sub(r"\$(?=\S)([^$]+?)(?<=\S)\$(?!\d)", lambda m: hold(m.group(0)), text.strip())
    t = unicodedata.normalize("NFD", t)
    acc = "[" + "".join(_ACCENT) + "]*"
    small = lambda tag: (lambda m: f"<{tag}>{unicodedata.normalize('NFKC', m.group(0))}</{tag}>")  # noqa: E731
    t = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿⁱᵀᵗ]+", small("sup"), t)
    t = re.sub("[₀₁₂₃₄₅₆₇₈₉₊₋ₐₑᵢⱼₖₗₘₙₒₚᵣₛₜₓ]+", small("sub"), t)
    # plain-text notation: D_a, π_s, v_eff
    t = re.sub(rf"(?<![A-Za-z0-9_])([^\W\d_]{acc})_([A-Za-z0-9]{{1,5}})(?![A-Za-z0-9_])", r"\1<sub>\2</sub>", t)
    sym = "[" + "".join(map(re.escape, _MATH)) + "]" + acc
    scripts = r"((?:<su[bp]>.*?</su[bp]>)*)"

    def math(base: str, tail: str) -> str:
        for kind, body in re.findall(r"<su([bp])>(.*?)</su[bp]>", tail):
            base += ("_" if kind == "b" else "^") + "{" + _script(body) + "}"
        return hold(f"${base}$")
    t = re.sub(rf"\*\*([A-Za-z]{acc}|{sym})\*\*{scripts}",
               lambda m: math(("\\mathbf{%s}" if m.group(1)[0].isascii() else "\\boldsymbol{%s}") % _symbol(m.group(1)), m.group(2)), t)
    t = re.sub(rf"(?<!\*)\*([A-Za-z]{acc}|{sym})\*(?!\*){scripts}", lambda m: math(_symbol(m.group(1)), m.group(2)), t)
    t = re.sub(rf"({sym}){scripts}", lambda m: math(_symbol(m.group(1)), m.group(2)), t)
    t = re.sub(rf"(?<![^\W\d_])([A-Za-z]{acc})((?:<su[bp]>.*?</su[bp]>)+)", lambda m: math(_symbol(m.group(1)), m.group(2)), t)
    t = re.sub(rf"(?<![^\W\d_])([A-Za-z][{''.join(_ACCENT)}]+)(?![^\W\d_]){scripts}", lambda m: math(_symbol(m.group(1)), m.group(2)), t)
    t = unicodedata.normalize("NFC", t)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"), ("$", r"\$")):
        t = t.replace(a, b)
    t = re.sub(r"<sub>(.*?)</sub>", r"\\textsubscript{\1}", t)
    t = re.sub(r"<sup>(.*?)</sup>", r"\\textsuperscript{\1}", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", t)
    t = re.sub(r"\*(.+?)\*", r"\\textit{\1}", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r'"([^"]*)"', r"``\1''", t)  # LaTeX sets a straight quote as a closing one
    return re.sub("\x00(\\d+)\x00", lambda m: held[int(m.group(1))], t)


def engine() -> str | None:
    return next((t for t in ("tectonic", "pdflatex") if shutil.which(t)), None)


_BODY = ("Body text at the size of the paper, so that the figure's labels can be compared with it. A reader sees the "
         "figure in this column, next to these lines, at this distance. ")


_TERMES = ("\\usepackage{fontspec}\n\\setmainfont{texgyretermes}[Extension=.otf,UprightFont=*-regular,BoldFont=*-bold,"
           "ItalicFont=*-italic,BoldItalicFont=*-bolditalic]\n")


def compile_page(out, rec) -> tuple[Path | None, list[str]]:
    """`OUT/page.png`, the page that carries the figure, and what is wrong on it."""
    from .pipeline import load_formats
    out = Path(out)
    tool = engine()
    if tool is None:
        return None, ["the page was not compiled: no LaTeX here (tectonic or pdflatex)"]
    known = load_formats()
    v = known.get((rec.get("figure") or {}).get("venue") or "cvpr") or known["cvpr"]
    pt = {9: 9, 11: 11}.get(v.get("body_pt"), 10)
    two = v.get("columns") == 2
    sep = v.get("columnsep_in") or max(0.0, v["textwidth_in"] - 2 * v["columnwidth_in"])
    doc = (f"\\documentclass[{pt}pt{',twocolumn' if two else ''}]{{{'extarticle' if pt == 9 else 'article'}}}\n"
           f"\\usepackage[letterpaper,textwidth={v['textwidth_in']}in,textheight=9in{f',columnsep={sep}in' if two else ''}]{{geometry}}\n"
           + (_TERMES if tool == "tectonic" else "\\usepackage{times}\n")
           + "\\usepackage{graphicx,amsmath,amssymb}\n\\providecommand{\\Description}[1]{}\n\\begin{document}\n"
           + _BODY * 4 + "\n\\input{figure.tex}\n" + (_BODY * 12 + "\n\n") * 8 + "\\end{document}\n")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for n in ("fig.pdf", "figure.tex"):
            shutil.copyfile(out / n, tmp / n)
        (tmp / "page.tex").write_text(doc, encoding="utf-8")
        cmd = ["tectonic", "--keep-logs", "page.tex"] if tool == "tectonic" else \
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "page.tex"]
        try:
            r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, errors="replace", timeout=240)
        except subprocess.TimeoutExpired:
            return None, [f"the page was not compiled: {tool} took over 4 minutes (its first run has to download packages)"]
        log = (tmp / "page.log").read_text(encoding="utf-8", errors="replace") if (tmp / "page.log").is_file() else r.stdout
        if r.returncode or not (tmp / "page.pdf").is_file():
            said = [ln for ln in (r.stderr + "\n" + log).splitlines() if ln.startswith(("!", "error"))][:3]
            why = "could not download its packages" if re.search(r"failed to (fetch|download|connect)|network|resolve host", r.stderr, re.I) \
                else "figure.tex does not compile"
            return None, [f"the page was not compiled — {why}: " + " ".join(said)[:300]]
        return _read_page(tmp, out, log)


def _read_page(tmp: Path, out: Path, log: str) -> tuple[Path | None, list[str]]:
    from pypdf import PdfReader

    from . import refs
    pages = [p.extract_text() or "" for p in PdfReader(str(tmp / "page.pdf")).pages]
    n = next((i for i, t in enumerate(pages, 1) if re.search(r"Figure\s*1\s*:", t)), 1)
    r = subprocess.run([refs._tool("pdftoppm"), "-f", str(n), "-l", str(n), "-r", "150", "-png", "-singlefile",
                        str(tmp / "page.pdf"), str(out / "page")], capture_output=True, timeout=120)
    if r.returncode:
        return None, ["the page compiled but could not be rendered: " + r.stderr.decode(errors="replace")[:200]]
    notes = []
    for c in dict.fromkeys(re.findall(r"Missing character: There is no (\S+)", log)):
        notes.append(f"the font has no '{c}' — write it as LaTeX math in the caption draft")
    wide = [float(x) for x in re.findall(r"Overfull \\hbox \(([\d.]+)pt too wide\)", log)]
    if wide and max(wide) > 2:
        notes.append(f"a line runs {max(wide):.0f} pt past the column (a long formula in the caption?)")
    layout = refs._layout(tmp / "page.pdf").pages[n - 1]
    lines = [ln for b in layout.blocks for ln in b.lines]
    start = next((i for i, ln in enumerate(lines) if re.match(r"\s*Figure\s*1\s*:", ln.text)), None)
    if start is not None:
        k = 1
        for a, b in zip(lines[start:], lines[start + 1:]):
            if b.text.strip().startswith("Body text") or not 0 <= b.y0 - a.y0 < 20:
                break
            k += 1
        if k > 8:
            notes.append(f"the caption is {k} lines long: a reader of the figure needs what it shows and its codes; move "
                         "the rest to the text")
    return out / "page.png", notes
