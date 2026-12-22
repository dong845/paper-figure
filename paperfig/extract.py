"""Draft text extraction for the analysis agents and the critic (spec §3, §4 ①).

`blind=True` removes figures and their captions so a benchmark run never sees the original figure's
description (phase-1 blind protocol)."""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

from .errors import PaperFigError

METHOD_HEADINGS = re.compile(r"^\s*(\d+(\.\d+)*\.?\s*)?(the\s+)?(method|methods|methodology|approach|our approach|proposed method|model|framework|architecture)\b", re.I)
SECTION_RE = re.compile(r"\\(section|subsection)\*?(?:\[[^\]]*\])?\{([^}]*)\}")  # \section[short]{Title} too


@dataclass
class Section:
    title: str
    start: int
    level: int = 1


@dataclass
class Draft:
    text: str
    sections: list[Section] = field(default_factory=list)
    source_kind: str = ""
    warnings: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ tex
def _strip_comments(s: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", s)


def _resolve_inputs(path: Path, seen=None, root: Path | None = None, missing: list | None = None) -> str:
    """Inline \\input / \\include. LaTeX resolves them against the main file's folder (where it runs), not the
    including file's; the including file's folder is the fallback. An input that cannot be found is reported
    in `missing` — its text would silently be absent from the method text."""
    seen = seen if seen is not None else set()
    root = root or path.parent
    if path in seen:
        return ""
    seen.add(path)
    src = _strip_comments(path.read_text(encoding="utf-8", errors="replace"))

    def repl(m):
        name = m.group(2).strip()
        for base in dict.fromkeys((root, path.parent)):
            cand = base / name
            if not cand.is_file() and cand.suffix != ".tex":
                cand = cand.with_name(cand.name + ".tex")
            if cand.is_file():
                return _resolve_inputs(cand, seen, root, missing)
        if missing is not None:
            missing.append(name)
        return ""

    return re.sub(r"\\(input|include)\{([^}]*)\}", repl, src)


def _tex_main(path: Path) -> Path:
    if path.is_file():
        return path
    cands = [p for p in path.glob("*.tex") if "\\documentclass" in p.read_text(encoding="utf-8", errors="replace")]
    if not cands:
        raise PaperFigError(f"no .tex file with \\documentclass in {path}")
    return sorted(cands, key=lambda p: -p.stat().st_size)[0]


def _tex(path: Path, blind: bool) -> Draft:
    missing: list = []
    src = _resolve_inputs(_tex_main(path), missing=missing)
    if blind:
        src = re.sub(r"\\begin\{(figure\*?|wrapfigure|subfigure)\}.*?\\end\{\1\}", "", src, flags=re.S)
        src = re.sub(r"\\caption(of)?\{(?:[^{}]|\{[^{}]*\})*\}", "", src)
    body = src.split("\\begin{document}", 1)[-1].split("\\end{document}", 1)[0]
    out, sections = [], []
    pos = 0
    for m in SECTION_RE.finditer(body):
        out.append(_detex(body[pos:m.start()]))
        sections.append(Section(m.group(2).strip(), sum(len(x) for x in out) + 1, 1 if m.group(1) == "section" else 2))
        out.append("\n" + m.group(2).strip() + "\n")
        pos = m.end()
    out.append(_detex(body[pos:]))
    d = Draft("".join(out), sections, "tex")
    if missing:
        d.warnings.append(f"\\input/\\include not found, their text is missing: {', '.join(missing)}")
    return d


def _zip_project(path: Path, blind: bool) -> Draft:
    """An Overleaf / arXiv source archive: unpacked into a temporary folder (members that would land outside it are
    refused), then read as a LaTeX project — at its root, or inside its one top-level folder."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp).resolve()
        try:
            with zipfile.ZipFile(path) as z:
                for m in z.infolist():
                    target = (dest / m.filename).resolve()
                    if target != dest and dest not in target.parents:
                        raise PaperFigError(f"archive member {m.filename!r} would land outside the extraction folder")
                z.extractall(dest)
        except zipfile.BadZipFile as e:
            raise PaperFigError(f"cannot read .zip {path}: {e}")
        top = [p for p in dest.iterdir() if not p.name.startswith(("__MACOSX", "."))]
        proj = top[0] if len(top) == 1 and top[0].is_dir() else dest
        return _tex(proj, blind)


def _detex(s: str) -> str:
    s = re.sub(r"\\(label|ref|cite[tp]?|eqref|includegraphics)(\[[^\]]*\])?\{[^}]*\}", "", s)
    s = re.sub(r"\\(textbf|textit|emph|mathrm|text)\{([^}]*)\}", r"\2", s)
    return re.sub(r"[ \t]+", " ", s)


# ------------------------------------------------------------------ pdf
CAPTION_START = re.compile(r"^\s*(Figure|Fig\.)\s*\d+[.:]", re.I)


def _pdf_blocks(path: Path, blind: bool) -> list[str]:
    """Text blocks in reading order, rebuilt from the PDF's own layout: within each band between full-width
    blocks, the left column top to bottom, then the right column (pdftotext's default order can put a
    column's continuation before the heading above it). Text drawn inside figures, margin stamps, running
    heads and page numbers are dropped; figure captions too when ``blind``."""
    from . import refs

    doc = refs._layout(path)
    caps = refs._captions(doc)
    cap_ids = {i for c in caps for i in c.blocks}
    fig_caps = [c for c in caps if c.kind == "figure"]
    inside = set()  # ids of text blocks drawn inside a figure
    renders = refs._Renders(doc, 72)
    try:
        for c in fig_caps:
            side, ra, rb, _, _, _, barriers = refs._decide(doc, c, caps, renders, cap_ids)
            region = ra if side in ("above", "left", "right") else rb if side == "below" else None
            if region is None:
                continue
            for b in doc.pages[c.page - 1].blocks:
                if id(b) in barriers or id(b) in cap_ids:
                    continue
                if b.x0 >= region[0] - 1 and b.x1 <= region[2] + 1 and b.y0 >= region[1] - 1 and b.y1 <= region[3] + 1:
                    inside.add(id(b))
    finally:
        renders.close()
    drop_caps = {i for c in fig_caps for i in c.blocks} if blind else set()
    ty0, ty1 = doc.text_y or (0.0, 1e9)
    out = []
    for pg in doc.pages:
        tx0, tx1 = pg.text_x or (0.0, pg.w)
        keep = [b for b in pg.blocks if id(b) not in inside and id(b) not in drop_caps
                and b.x1 > tx0 - 4 and b.x0 < tx1 + 4 and b.x0 > tx0 - 12  # margin stamps / line numbers
                and b.y1 > ty0 - 8 and b.y0 < ty1 + 8]  # running heads, page numbers
        if len(pg.cols) >= 2:
            gaps = list(zip(pg.cols, pg.cols[1:]))
            spans = sorted((b for b in keep if any(b.x0 < a[1] - 5 and b.x1 > n[0] + 5 for a, n in gaps)), key=lambda b: b.y0)
            span_ids = {id(b) for b in spans}
            cols = [[] for _ in pg.cols]
            for b in keep:
                if id(b) in span_ids:
                    continue
                cx = (b.x0 + b.x1) / 2
                k = min(range(len(pg.cols)), key=lambda i: 0 if pg.cols[i][0] - 6 <= cx <= pg.cols[i][1] + 6
                        else min(abs(cx - pg.cols[i][0]), abs(cx - pg.cols[i][1])))
                cols[k].append(b)
            top = -1e9
            for edge in spans + [None]:
                bottom = edge.y0 if edge is not None else 1e9
                for col in cols:
                    out += [b for b in sorted(col, key=lambda b: (b.y0, b.x0)) if top <= (b.y0 + b.y1) / 2 < bottom]
                if edge is not None:
                    out.append(edge)
                    top = edge.y1
        else:
            out += sorted(keep, key=lambda b: (b.y0, b.x0))
    return ["\n".join(ln.text for ln in b.lines) for b in out]


def _pdf(path: Path, blind: bool) -> Draft:
    paras = _pdf_blocks(path, blind)
    if blind:
        paras = [p for p in paras if not CAPTION_START.match(p)]
    text = "\n\n".join(paras)
    return Draft(text, sections_for(text), "pdf")


def method_pages(path: Path, text: str, out_dir: Path, dpi: int = 130) -> list[Path]:
    """The PDF pages ``text`` comes from, as images: an equation the text layer damages is read from its page."""
    import subprocess

    from . import refs
    flat = lambda t: re.sub(r"[^a-z0-9]+", "", t.lower())  # noqa: E731
    body, out = flat(text), []
    for i, page in enumerate(refs._layout(path).pages, 1):
        lines = [flat(ln.text) for b in page.blocks for ln in b.lines]
        lines = [t for t in lines if len(t) >= 25]
        if not lines or sum(t in body for t in lines) < 0.25 * len(lines):
            continue
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        r = subprocess.run([refs._tool("pdftoppm"), "-f", str(i), "-l", str(i), "-r", str(dpi), "-png", "-singlefile",
                            str(path), str(Path(out_dir) / f"p{i}")], capture_output=True, timeout=120)
        if r.returncode:
            raise PaperFigError(f"pdftoppm failed on page {i}: {r.stderr.decode(errors='replace').strip()[:300]}")
        out.append(Path(out_dir) / f"p{i}.png")
    return out


def _numbered_sections(text: str) -> list[Section]:
    sections = []
    # the number and the title may be on separate lines (common in PDF layouts); the title may be upper case
    for m in re.finditer(r"(?m)^[ \t]*(\d+(?:\.\d+)*)\.?(?:[ \t]+|[ \t]*(?:\n[ \t]*){1,2})([A-Z][A-Za-z\-,: ]{2,70})$", text):
        parts = m.group(1).split(".")
        if int(parts[0]) > 12 or int(parts[0]) == 0 or any(len(p) > 2 for p in parts) or any(int(p) > 20 for p in parts[1:]):
            continue  # table values such as "65.2 OK-VQA", "0.78 Bandit" or "4.61 PGD" are not headings
        if len(m.group(2).split()) > 8:
            continue  # a sentence after a footnote number ("2 While there are efficient methods to …"), not a title
        sections.append(Section(f"{m.group(1)} {m.group(2).strip()}", m.start(), len(parts)))
    sections = _in_order(sections)
    # IEEE style: Roman top-level numbers, the title in small caps that the PDF splits ("III. M ETHOD",
    # "II. P ROBLEM F ORMULATION"); without this the method of every IEEE paper fell back to unnumbered names and
    # could start at a results-table column called "Methods" (I-FP-INR run, 2026-11-28)
    for m in re.finditer(r"(?m)^[ \t]*(X{0,1}(?:IX|IV|V?I{1,3}|V|X))\.[ \t]+([A-Z][A-Za-z\-,: ]{2,70})$", text):
        title = re.sub(r"\b([A-Z]) (?=[A-Z]{2,}\b)", r"\1", m.group(2).strip())
        if title.upper() != title or len(title.split()) > 8:
            continue  # small-caps headings print in capitals; a line like "I. Smith" is a reference, not a section
        sections.append(Section(f"{m.group(1)} {title.title()}", m.start(), 1))
    return sorted(sections, key=lambda x: x.start)


def _in_order(sections: list[Section]) -> list[Section]:
    """Real headings number upwards through the text (3, 3.1, 3.2, 4, …). Keep the longest chain that does: a
    superscript that extracts on a line of its own ("4" of E⁴, before "The hypernetwork …") read as a second
    section 4 between 3.2 and 3.3, and ended the method there (a blind run, 2026-12-17)."""
    key = [tuple(int(x) for x in s.title.split()[0].split(".")) for s in sections]
    best = [1] * len(key)
    prev = [-1] * len(key)
    for i in range(len(key)):
        for j in range(i):
            if key[j] < key[i] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    i = max(range(len(key)), key=best.__getitem__, default=-1)
    keep = []
    while i >= 0:
        keep.append(i)
        i = prev[i]
    return [sections[k] for k in sorted(keep)]


NAMED_HEADING = re.compile(r"^(introduction|background|related\s+work|preliminaries|results|experiments|discussion|"
                           r"conclusions?|methods?|methodology|approach|limitations|references|bibliography|"
                           r"(the\s+|our\s+)?(learning\s+)?algorithm|(our\s+|the\s+)?(model|framework|architecture)|"
                           r"(proposed|our)\s+(method|approach)|"
                           r"acknowledge?ments?|appendix|supplementary(\s+(material|information))?|"
                           r"data\s+availability|code\s+availability|online\s+methods)\.?$", re.I)


def _named_sections(text: str) -> list[Section]:
    """Unnumbered headings (Nature-style papers): a paragraph that is only a standard section name."""
    out, pos = [], 0
    for para in re.split(r"(\n\s*\n)", text):
        if NAMED_HEADING.match(para.strip()):
            out.append(Section(para.strip(), pos + (len(para) - len(para.lstrip())), 1))
        pos += len(para)
    return out


def sections_for(text: str) -> list[Section]:
    """The draft's structure: its numbered headings (unnumbered names are method_section's fallback)."""
    return _numbered_sections(text)


TABLE_DIGITS = 0.18  # share of digits above which a "method" text reads as tables (hyper-parameters, scores)


def check_method_text(d: Draft, text: str) -> None:
    """Warn loudly when the method text looks like tables or an appendix rather than prose."""
    chars = [c for c in text if not c.isspace()]
    digits = sum(c.isdigit() for c in chars) / max(1, len(chars))
    tables = len(re.findall(r"(?m)^\s*table\s+\d+", text, re.I))
    if digits > TABLE_DIGITS or (tables >= 3 and digits > TABLE_DIGITS / 2):
        d.warnings.append(f"the method text looks like tables ({digits:.0%} digits, {tables} table headings) — the "
                          "method section was probably not found; check the headings, or give the section by hand")


def _txt(path: Path, blind: bool) -> Draft:
    """Plain text with numbered headings (e.g. a prepared benchmark method text)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if blind:
        text = "\n\n".join(p for p in re.split(r"\n\s*\n", text) if not CAPTION_START.match(p))
    return Draft(text, sections_for(text), "txt")


# ------------------------------------------------------------------ md / docx
def _md(path: Path, blind: bool) -> Draft:
    src = path.read_text(encoding="utf-8", errors="replace")
    if blind:
        src = re.sub(r"!\[[^\]]*\]\([^)]*\)\s*(\n\s*\n)?(\s*(Figure|Fig\.)\s*\d+[.:][^\n]*(\n(?!\s*\n)[^\n]*)*)?", "", src)
        src = "\n\n".join(p for p in re.split(r"\n\s*\n", src) if not CAPTION_START.match(p))
    sections = [Section(m.group(2).strip(), m.start(), len(m.group(1))) for m in re.finditer(r"(?m)^(#{1,3})\s+(.+)$", src)]
    return Draft(src, sections, "md")


def _docx(path: Path, blind: bool) -> Draft:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise PaperFigError(f"cannot read .docx {path}: {e}")
    mns = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    paras, heads, omml = [], [], 0
    for p in root.iter(f"{ns}p"):
        # body text and equation text (OMML m:t: an equation was dropped whole before), in document order
        runs = [t.text or "" for t in p.iter() if t.tag in (f"{ns}t", f"{mns}t")]
        omml += sum(1 for _ in p.iter(f"{mns}oMath"))
        st = p.find(f"{ns}pPr/{ns}pStyle")
        style = (st.get(f"{ns}val") or "") if st is not None else ""
        paras.append("".join(runs))
        heads.append(bool(re.match(r"(?i)heading\s*\d|title", style)))
    if blind:
        keep = [not CAPTION_START.match(p) for p in paras]
        paras, heads = [p for p, k in zip(paras, keep) if k], [h for h, k in zip(heads, keep) if k]
    text = "\n\n".join(p for p in paras if p.strip())
    # every heading is a section (heading style, or a short numbered line), so --method-only stops at the next
    # chapter; only method-named paragraphs were sections before and the method ran to the end of the document
    sections, pos = [], 0
    for p, h in zip(paras, heads):
        if not p.strip():
            continue
        at = text.find(p, pos)
        pos = max(pos, at)
        short = len(p.strip()) < 80
        if short and (h or METHOD_HEADINGS.match(p) or re.match(r"^\s*\d+(\.\d+)*\.?\s+[A-Z]", p)):
            num = re.match(r"^\s*(\d+(?:\.\d+)*)", p)
            sections.append(Section(p.strip(), at, num.group(1).count(".") + 1 if num else 1))
    d = Draft(text, sections, "docx")
    if omml:
        d.warnings.append(f"{omml} Word equation(s) read as linear text (subscripts and fractions flattened)")
    return d


def extract_draft(path, blind: bool = False) -> Draft:
    path = Path(path).expanduser()
    if not path.exists():
        raise PaperFigError(f"draft not found: {path}")
    if path.is_dir() or path.suffix == ".tex":
        return _tex(path, blind)
    kind = path.suffix.lower()
    if kind == ".pdf":
        return _pdf(path, blind)
    if kind in (".md", ".markdown"):
        return _md(path, blind)
    if kind == ".txt":
        return _txt(path, blind)
    if kind == ".docx":
        return _docx(path, blind)
    if kind == ".zip":
        return _zip_project(path, blind)
    raise PaperFigError(f"unsupported draft format '{kind[1:] or path.name}' (use a .tex dir/file or LaTeX .zip, "
                        ".pdf, .md, .txt or .docx)")


START_SKIP = re.compile(r"^\s*(abstract|introduction|related\s+work|background|preliminar|problem\s+(statement|formulation|setting|definition)|notation|motivation)", re.I)
END_RE = re.compile(r"(experiment|evaluation|results|empirical|discussion|conclusion|limitation|related\s+work|acknowledg|references|appendix|broader\s+impact|ablation)", re.I)
IMPL_RE = re.compile(r"(implementation\s+details?|training\s+details?|hyper-?\s*parameters)", re.I)
METHOD_WORDS = re.compile(r"\b(method|methods|methodology|approach|model|models|framework|architecture|proposed|formulation|algorithm)\b", re.I)


def _heading_title(t: str) -> str:
    t = re.sub(r"^\s*\d+(\.\d+)*\.?\s*", "", t)
    return re.sub(r"\b([A-Z]) (?=[A-Z]{2,}\b)", r"\1", t)  # small caps extract as "E VALUATION"


def method_section(d: Draft) -> str:
    """The method chapter from the numbered headings; when those give no usable method (fewer than three section
    numbers — a Nature-style paper whose only numbered lines are table rows —, no method heading, or tables), the
    unnumbered standard headings are tried instead."""
    probe = Draft(d.text, list(d.sections), d.source_kind)
    out = _method_from(probe)
    tops = {s.title.split()[0].split(".")[0] for s in d.sections}
    weak = len(tops) < 3 or any("no method heading" in w or "no section headings" in w for w in probe.warnings)
    check_method_text(probe, out)
    weak = weak or any("looks like tables" in w for w in probe.warnings)
    if weak:
        named = _named_sections(d.text)
        if len(named) >= 3:  # a structure, not one table header that reads "Model" (a blind run took 215 words of it)
            alt_d = Draft(d.text, named, d.source_kind)
            alt = _method_from(alt_d)
            check_method_text(alt_d, alt)
            if not any("looks like tables" in w or "no method heading" in w for w in alt_d.warnings):
                d.warnings.append("no numbered method section; used the unnumbered heading structure")
                return alt
    d.warnings.extend(w for w in probe.warnings if w not in d.warnings)
    return out


def _method_from(d: Draft) -> str:
    """The method chapter: from the first top-level section that names the method (else the first after
    introduction / related work / background) up to the first later top-level section that is experiments,
    results, discussion or conclusion. A method often spans sections (Model + Training)."""
    secs = sorted(d.sections, key=lambda s: s.start)
    if not secs:
        d.warnings.append("no section headings found; using the whole draft")
        return d.text
    intro = next((s for s in secs if re.search(r"\bintroduction\b", _heading_title(s.title), re.I)), None)
    if intro is not None:  # numbered lines before the introduction are affiliations or title-page noise
        secs = [s for s in secs if s.start >= intro.start]
    top = min(s.level for s in secs)
    lvl1 = [s for s in secs if s.level == top]
    num = lambda s: int(re.match(r"\s*(\d+)", s.title).group(1)) if re.match(r"\s*(\d+)", s.title) else None  # noqa: E731
    start = next((s for s in lvl1 if METHOD_WORDS.search(_heading_title(s.title)) and not END_RE.search(_heading_title(s.title))), None)
    if start is None:
        start = next((s for s in lvl1 if not START_SKIP.match(_heading_title(s.title))
                      and not END_RE.search(_heading_title(s.title))), None)
    if start is None:
        d.warnings.append("no method heading found; using the whole draft")
        return d.text
    n0 = num(start)
    end = None
    for s in lvl1:
        if s.start <= start.start:
            continue
        if n0 is not None and num(s) is not None and num(s) <= n0:
            continue  # out-of-order or restarted numbering (two-column interleaving, appendix): not a successor
        if END_RE.search(_heading_title(s.title)):
            end = s
            break
    out = d.text[start.start:(end.start if end else len(d.text))]
    if end is not None:  # implementation details live under Experiments but describe the method (tools, sizes, rounds)
        for i, s in enumerate(secs):
            if s.start < end.start or s.level <= top or not IMPL_RE.search(_heading_title(s.title)):  # a subsection
                continue
            nxt = next((t for t in secs[i + 1:] if t.level <= s.level), None)
            out += "\n\n" + d.text[s.start:(nxt.start if nxt else len(d.text))]
            break
    return out
