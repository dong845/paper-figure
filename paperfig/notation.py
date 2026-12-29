"""The styles a paper sets its letters in: calligraphic L, bold x, blackboard R. Plain text loses them, so labels came out
as italics whatever the paper used. A PDF still names each run's font, and LaTeX source its command."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

STYLES = ("calligraphic", "fraktur", "blackboard", "bold italic", "bold", "italic")
_FONTS = (  # first match wins; TeX's math fonts and their Times/Libertine counterparts
    ("fraktur", r"EUFM|EUFB|FRAKTUR"), ("blackboard", r"MSBM|BBM|DSROM|BBOLD"), ("bold italic", r"CMMIB|TXBMI|TXBMIA|BMATHIT"),
    ("calligraphic", r"CMSY|CMBSY|EUSM|EUSB|RSFS|TXSY|PZCMI|MATHSCR"), ("italic", r"CMMI|TXMI|LIBERTINUSMATH.*ITALIC"),
    ("bold", r"CMBX|CMB1|(TERMES|TIMES|STIX|XITS|LIBERTIN)\w*-?\w*BOLD(?!.*ITALIC)|NIMBUSROMNO9L-MEDI$|LINLIBERTINET?B$"))
_TEX = {"mathcal": "calligraphic", "mathscr": "calligraphic", "mathfrak": "fraktur", "mathbb": "blackboard",
        "bm": "bold italic", "boldsymbol": "bold italic", "mathbf": "bold"}
_GREEK = {n: c for n, c in zip("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau phi "
                               "chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega".split(),
                               "αβγδεζηθικλμνξπρστφχψωΓΔΘΛΞΠΣΦΨΩ")} | {"varepsilon": "ε", "varphi": "φ", "epsilon": "ϵ"}


def _unicode_style(c: str):
    """A mathematical alphanumeric character (𝐱, ℒ, ℝ) -> (letter, style)."""
    name = unicodedata.name(c, "") if c != "ℓ" else ""  # ℓ is written as itself
    for style, words in (("bold italic", "BOLD ITALIC"), ("calligraphic", "SCRIPT"), ("fraktur", "FRAKTUR"),
                         ("fraktur", "BLACK-LETTER"), ("blackboard", "DOUBLE-STRUCK"), ("bold", "BOLD"), ("italic", "ITALIC")):
        if words in name and (name.startswith("MATHEMATICAL") or 0x2100 <= ord(c) <= 0x214F):
            plain = unicodedata.normalize("NFKC", c)
            return (plain, style) if len(plain) == 1 and plain.isalpha() else None
    return None


def _add(got: dict, letter: str, style: str) -> None:
    got.setdefault(letter, {})
    got[letter][style] = got[letter].get(style, 0) + 1


def from_chars(chars: list) -> dict:
    """[(character, font name)] in reading order -> {letter: {style: count}}."""
    got: dict = {}
    seen = [(c, f) for c, f in chars if not c.isspace()]
    for i, (c, font) in enumerate(seen):
        uni = _unicode_style(c)
        if uni:
            _add(got, *uni)
            continue
        if not c.isalpha():
            continue
        style = next((s for s, pat in _FONTS if re.search(pat, font.upper())), None)
        if style in ("calligraphic", "blackboard") and not ("A" <= c <= "Z"):
            continue  # the symbol fonts' other places are operators
        if style == "bold" and any(0 <= j < len(seen) and seen[j][1] == font for j in (i - 1, i + 1)):
            continue  # a word: the font sets headings as well as bold symbols
        if style:
            _add(got, c, style)
    return got


def from_tex(src: str) -> dict:
    got: dict = {}
    cmd = r"\\(" + "|".join(_TEX) + r")\s*(?:\{\s*(\\?[A-Za-z]+)\s*\}|(\\[A-Za-z]+|[A-Za-z]))"
    for m in re.finditer(cmd, src):
        t = m.group(2) or m.group(3)
        for c in [_GREEK.get(t[1:], "")] if t.startswith("\\") else t if len(t) <= 3 else "":
            if c:
                _add(got, c, _TEX[m.group(1)])
    math = re.findall(r"\$\$?(.+?)\$|\\\((.+?)\\\)|\\\[(.+?)\\\]|\\begin\{(?:equation|align|gather)\*?\}(.+?)\\end\{", src, re.S)
    for part in ("".join(g) for g in math):
        part = re.sub(cmd, " ", part)
        part = re.sub(r"\\(?:mathrm|text\w*|operatorname|label|ref|begin|end|mathsf|mathtt)\s*\{[^{}]*\}", " ", part)
        for t in re.findall(r"\\([A-Za-z]+)", part):
            if t in _GREEK:
                _add(got, _GREEK[t], "italic")
        for c in re.findall(r"[A-Za-z]", re.sub(r"\\[A-Za-z]+", " ", part)):
            _add(got, c, "italic")
    return got


def read(path) -> dict:
    """{letter: {style: count}} of a draft; empty for a format that keeps no styles."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        chars: list = []
        def visit(text, _cm, _tm, font, _size):
            name = str((font or {}).get("/BaseFont", "")).split("+")[-1]
            chars.extend((c, name) for c in text)
        for page in PdfReader(str(path)).pages:
            page.extract_text(visitor_text=visit)
            chars.append(("\n", ""))
        return from_chars(chars)
    if path.is_dir() or path.suffix.lower() in (".tex", ".zip"):
        from .tex import source
        return from_tex(source(path))  # \\bx and \\R written out: an author's shorthand hides the letter's style
    if path.suffix.lower() in (".md", ".markdown", ".txt"):
        return from_tex(path.read_text(encoding="utf-8", errors="replace"))
    return {}


def summary(letters: dict) -> str:
    """The letters the paper sets in something other than italics, by style."""
    by = {s: sorted((-n[s], c) for c, n in letters.items() if n.get(s, 0) >= 2) for s in STYLES if s != "italic"}
    return "; ".join(f"{s} {' '.join(c for _, c in v)}" for s, v in by.items() if v)


def _italics(text: str) -> set[str]:
    """Letters a label sets in plain italics: <i>L</i> outside <b>, or a bare letter in $…$."""
    out: set = set()
    plain = re.sub(r"<b>.*?</b>", " ", text, flags=re.S)
    for m in re.finditer(r"<i>(.*?)</i>", plain, flags=re.S):
        t = re.sub(r"<[^>]+>|[\u0300-\u036f\s]", "", unicodedata.normalize("NFD", m.group(1)))
        if 1 <= len(t) <= 2:  # a symbol or a product of two; a longer run is a word
            out.update(c for c in t if c.isalpha())
    for m in re.finditer(r"(?<!\\)\$(.+?)(?<!\\)\$", plain, flags=re.S):
        t = re.sub(r"\\(?:" + "|".join(_TEX) + r"|mathrm|text\w*|operatorname)\s*(?:\{[^{}]*\}|\S)", " ", m.group(1))
        out.update(re.findall(r"(?<![A-Za-z\\])[A-Za-z](?![A-Za-z])", re.sub(r"\\[A-Za-z]+", " ", t)))
    return out


HOW = {"calligraphic": "$\\mathcal{%s}$", "fraktur": "$\\mathfrak{%s}$", "blackboard": "$\\mathbb{%s}$",
       "bold": "<b>%s</b>", "bold italic": "<b><i>%s</i></b>"}


def problems(scene: dict, letters: dict) -> list[tuple[str, str, str]]:
    """Labels that set a letter in plain italics where the paper (almost) never does. A letter the paper uses both ways
    names two things: only a reader can tell which one the label means (an info line)."""
    where: dict = {}
    for e in list(scene.get("elements", [])) + list(scene.get("edges", [])):
        for c in _italics(str(e.get("text") or e.get("label") or "")):
            where.setdefault(c, []).append(str(e.get("id") or f"{e.get('from')}→{e.get('to')}"))
    out = []
    for c, ids in sorted(where.items()):
        n = letters.get(c) or {}
        styled = {s: k for s, k in n.items() if s != "italic"}
        if not styled or sum(styled.values()) < 2:
            continue
        s = max(styled, key=styled.get)
        if n.get("italic", 0) > 0.1 * sum(styled.values()):
            out.append(("info", "notation-two", f"the paper uses {c} both {s} ({styled[s]}×) and italic "
                        f"({n['italic']}×): check which one {', '.join(ids[:6])} means — {HOW[s] % c} or <i>{c}</i>"))
            continue
        out.append(("warn", "notation", f"the paper sets {c} {s} ({styled[s]}×, italic {n.get('italic', 0)}×); "
                    f"{', '.join(ids[:6])} set it in plain italics — write {HOW[s] % c}"))
    return out
