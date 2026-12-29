"""Draft text extraction for the analysis agents and the critic (spec §3, §4 ①).

`blind=True` removes figures and their captions so a benchmark run never sees the original figure's
description (phase-1 blind protocol)."""
from __future__ import annotations

import bisect
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

from . import tex
from .errors import PaperFigError
from .words import CJK, count, cut

METHOD_HEADINGS = re.compile(r"^\s*(\d+(\.\d+)*\.?\s*)?(the\s+)?(method|methods|methodology|approach|our approach|proposed method|model|framework|architecture)\b", re.I)
# the same chapters in a Chinese draft: no spaces, so no word boundaries to look for
ZH = {"intro": "引言|绪论|前言|概述", "skip": "引言|绪论|前言|概述|相关工作|相关研究|研究现状|国内外|文献综述|背景|预备知识|基础知识|问题描述|问题定义|符号|动机",
      "method": "方法|模型|框架|算法|网络结构|网络设计|系统设计|架构", "eval": "实验|结果|评估|评价|仿真|消融",
      "end": "讨论|结论|总结|结语|展望|致谢|参考文献|附录|补充材料|数据可用性|作者贡献", "impl": "实现细节|实施细节|实验细节|训练细节|超参数|参数设置"}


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
    taken: list[str] = field(default_factory=list)  # the chapters method_section took, and those it left
    left: list[str] = field(default_factory=list)
    also: list[str] = field(default_factory=list)  # what beyond_method took from other chapters


# ------------------------------------------------------------------ tex
HEADING = re.compile(r"\\(section|subsection)\*?\s*(?:\[[^\]]*\]\s*)?(?=\{)")  # \section[short]{Title} too


def _headings(body: str) -> list[tuple]:
    """(start, end, command, title, label) of each heading; a title may hold braces of its own."""
    out = []
    for m in HEADING.finditer(body):
        end = tex.group(body, m.end())
        if end > 0:
            label = re.match(r"\s*\\label\{([^}]*)\}", body[end:])
            title = re.sub(r"\\label\{[^}]*\}", "", body[m.end() + 1:end - 1])
            while m2 := re.search(r"\\texorpdfstring\s*(?=\{)", title):  # {as set}{as plain text}: the plain one
                a = tex.group(title, m2.end())
                b = tex.group(title, a) if a > 0 and title[a:a + 1] == "{" else -1
                title = title[:m2.start()] + (title[a + 1:b - 1] + title[b:] if b > 0 else title[m2.end():])
            out.append((m.start(), end, m[1], " ".join(re.sub(r"[{}]", "", _detex(title)).split()), label and label[1]))
    return out


def _tex(path: Path, blind: bool) -> Draft:
    missing: list = []
    src = tex.source(path, missing)
    if blind:
        src = re.sub(r"\\begin\{(figure\*?|wrapfigure|subfigure)\}.*?\\end\{\1\}", "", src, flags=re.S)
        src = re.sub(r"\\caption(of)?\{(?:[^{}]|\{[^{}]*\})*\}", "", src)
    head, _, body = src.partition("\\begin{document}")
    body = (body or head).split("\\end{document}", 1)[0]
    # the abstract stands under its name, as in the PDF; some classes take it before the document starts
    said = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", src, re.S)
    if not said and (m := re.search(r"\\abstract\s*(?=\{)", src)) and (end := tex.group(src, m.end())) > 0:
        said = re.compile(re.escape(src[m.start():end])).search(src)
        text = src[m.end() + 1:end - 1]
    elif said:
        text = said[1]
    if said:
        body = f"\nAbstract\n{text.strip()}\n" + body.replace(said[0], "", 1)
    titled = {label: title for _, _, _, title, label in _headings(body) if label}
    body = re.sub(r"\\(?:auto|name|[cC])?ref\{([^}]*)\}", lambda m: f"“{titled[m[1]]}”" if m[1] in titled else m[0], body)
    out, sections = [], []
    pos = 0
    for start, end, cmd, title, _ in _headings(body):
        out.append(_detex(body[pos:start]))
        sections.append(Section(title, sum(len(x) for x in out) + 1, 1 if cmd == "section" else 2))
        out.append("\n" + title + "\n")
        pos = end
    out.append(_detex(body[pos:]))
    d = Draft("".join(out), sections, "tex")
    if missing:
        d.warnings.append(f"\\input/\\include not found, their text is missing: {', '.join(missing)}")
    return d


def _detex(s: str) -> str:
    s = re.sub(r"\\(label|ref|cite[tp]?|eqref|includegraphics)(\[[^\]]*\])?\{[^}]*\}", "", s)
    for _ in range(3):  # bold in italics in a colour: the words stay
        s = re.sub(r"\\textcolor(?:\[[^\]]*\])?\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", s)
        s = re.sub(r"\{\s*\\color\s*(?:\[[^\]]*\])?\{[^{}]*\}((?:[^{}]|\{[^{}]*\})*)\}", r"\1", s)
        s = re.sub(r"\\(textbf|textit|textsc|texttt|textsf|textrm|emph|underline|mathrm|text)\{([^{}]*)\}", r"\2", s)
    s = re.sub(r"\\(?:bfseries|mdseries|itshape|upshape|sffamily|ttfamily|rmfamily|normalfont|selectfont|small|footnotesize|scriptsize|centering|noindent|maketitle)(?![A-Za-z])", "", s)
    return re.sub(r"[ \t]+", " ", re.sub(r"(?<=[A-Za-z])\{\}", "", s))


# ------------------------------------------------------------------ pdf
CAPTION_START = re.compile(r"^\s*(Figure|Fig\.)\s*\d+\s*[.:|∣│❘]", re.I)


def _reading(blocks: list) -> list:
    """Top to bottom; a bold heading that opens a paragraph is a block of its own, often a hair lower than the
    paragraph's first line, and goes before it (the text named each mechanism after describing it, 2026-12-25)."""
    out = sorted(blocks, key=lambda b: (b.y0, b.x0))
    for b in [b for b in out if len(b.lines) == 1]:
        i = out.index(b)
        k = next((j for j in range(i) if out[j].lines[0].x0 >= b.x1 - 1 and out[j].lines[0].y1 - b.y0 > 0.6 * b.lines[0].h), None)
        if k is not None:
            out.insert(k, out.pop(i))
    return out


def _pdf_blocks(path: Path, blind: bool, headings=frozenset()) -> tuple:
    """(page, block) pairs in reading order and the body line height; `headings`: the outline's (page, flat title), never
    taken for text inside the figure above them. Reading order is rebuilt from the PDF's own layout: within each band between full-width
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
            side, ra, rb, ga, gb, _, barriers = refs._decide(doc, c, caps, renders, cap_ids)
            if side is None:
                continue
            free = [b for b in doc.pages[c.page - 1].blocks if id(b) not in barriers and id(b) not in cap_ids
                    and not {(c.page, _flat(b.text)), (c.page, _flat(SEC_NUM.sub("", b.text)))} & headings]
            inside |= _figure_text(free, *((rb, gb) if side == "below" else (ra, ga)), side, doc.body_h or 9.0)
    finally:
        renders.close()
    drop_caps = {i for c in fig_caps for i in c.blocks} if blind else set()
    ty0, ty1 = doc.text_y or (0.0, 1e9)
    out = []
    for pg in doc.pages:
        spans_x = [x for x in (pg.text_x, doc.text_x) if x]  # a first page's narrow abstract is not the page's text area
        tx0, tx1 = (min(x[0] for x in spans_x), max(x[1] for x in spans_x)) if spans_x else (0.0, pg.w)
        keep = [b for b in pg.blocks if id(b) not in inside and id(b) not in drop_caps
                and b.x1 > tx0 - 4 and b.x0 < tx1 + 4 and b.x0 > tx0 - 12  # margin stamps / line numbers
                and b.y0 < ty1 + 8  # page numbers
                # running heads; a chapter heading that opens a page stands above the text too, in larger type
                and b.y1 > ty0 - (40 if doc.body_h and b.lines[0].h > 1.08 * doc.body_h else 8)]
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
                    out += [(pg.number, b) for b in _reading(col) if top <= (b.y0 + b.y1) / 2 < bottom]
                if edge is not None:
                    out.append((pg.number, edge))
                    top = edge.y1
        else:
            out += [(pg.number, b) for b in _reading(keep)]
    return out, doc.body_h


def _figure_text(blocks: list, region: tuple, graphics: tuple, side: str, body_h: float) -> set:
    """ids of the blocks in a figure's `region` that belong to the figure. Its labels touch the drawing or each other; an
    equation or a heading at the end away from the caption has more than a line of white before the drawing and stays."""
    left = [b for b in blocks if b.x0 >= region[0] - 1 and b.x1 <= region[2] + 1 and b.y0 >= region[1] - 1 and b.y1 <= region[3] + 1]
    out, y0, y1, gap = set(), graphics[1], graphics[3], 1.3 * body_h
    while near := [b for b in left if b.y1 >= y0 - gap and b.y0 <= y1 + gap]:
        out |= {id(b) for b in near}
        y0, y1 = min([y0] + [b.y0 for b in near]), max([y1] + [b.y1 for b in near])
        left = [b for b in left if id(b) not in out]
    return out | {id(b) for b in left if (b.y1 < y0) == (side == "below")}  # between the drawing and its caption


def _pdf(path: Path, blind: bool) -> Draft:
    outline = _outline(path)
    blocks, body_h = _pdf_blocks(path, blind, {(page, _flat(title)) for _, title, page in outline})
    paras, lines, pos = [], [], 0
    for page, b in blocks:
        para = "\n".join(ln.text for ln in b.lines)
        if blind and CAPTION_START.match(para):
            continue
        for ln in b.lines:
            lines.append((pos, page, ln))
            pos += len(ln.text) + 1
        pos += 1  # the blank line between paragraphs
        paras.append(para)
    text = "\n\n".join(paras)
    lost: list = []
    d = Draft(text, _outline_sections(outline, lines, lost) or _sized_sections(text, lines, body_h), "pdf")
    if lost:
        d.warnings.append("chapter(s) of the PDF's outline not found in its text: " + "; ".join(lost[:4]))
    return d


def _outline(path: Path) -> list[tuple]:
    """The PDF's bookmarks as (level, title, page); [] when it has none. LaTeX with hyperref writes one per heading."""
    import logging

    from pypdf import PdfReader

    out: list = []
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    try:
        r = PdfReader(str(path))

        def walk(items, level):
            for x in items:
                if isinstance(x, list):
                    walk(x, level + 1)
                else:
                    n = r.get_destination_page_number(x)
                    title = re.sub(r"^([\dIVX.]*|[A-Z])\s*\.\s+", "", " ".join(str(x.title or "").split()))  # "1 . Introduction"
                    out.append((level, title, None if n is None else n + 1))
        walk(r.outline, 1)
    except Exception:  # a damaged outline is no outline: the headings are then read from the page
        return []
    return out


SEC_NUM = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2})*|[IVX]+|[A-Z](?:\.\d+)*)[.:]?\s+(?=\S)")


def _flat(t: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", t).lower() if ch.isalnum())


def _outline_sections(outline: list[tuple], lines: list[tuple], lost: list | None = None) -> list[Section]:
    """The outline's headings, each found on its page: titles as the author wrote them (small caps, digits and formulas
    damage the page's text), and no table row or affiliation among them. [] when they are not this text's headings."""
    levels = [lv for lv, _, _ in outline]
    top = next((lv for lv, t, _ in outline if _flat(SEC_NUM.sub("", t)) == "introduction"),
               next((lv for lv in sorted(set(levels)) if levels.count(lv) >= 3), None))
    if top is None:
        return []
    on_page: dict = {}
    for i, (_, page, _) in enumerate(lines):
        on_page.setdefault(page, []).append(i)

    def find(title: str, pages, after: int):
        """(line, number) of the heading: of the lines that read like the title (a table column may be called "Model"
        too), the one with a section number, then the one in the largest type."""
        want, hits = {_flat(title), _flat(SEC_NUM.sub("", title))}, []
        for i in (i for p in pages for i in on_page.get(p, []) if i > after and _flat(lines[i][2].text)):
            joined = ""
            for k in range(i, min(i + 5, len(lines))):
                joined = f"{joined} {lines[k][2].text}".strip()
                num = SEC_NUM.match(joined)
                numbered = bool(num) and _flat(joined[num.end():]) in want
                if numbered or _flat(joined) in want:
                    hits.append((numbered, lines[k][2].h, -i, num.group(1) if numbered else None))
                    break
                if len(_flat(joined)) > len(_flat(title)) + 8:
                    break
        return (-max(hits)[2], max(hits)[3]) if hits else None

    out, chapters, last = [], 0, -1
    for level, title, page in outline:
        if not top <= level <= top + 2 or page is None or len(_flat(title)) < 3:
            continue
        chapters += level == top
        hit = find(title, (page,), last) or find(title, (page + 1,), last)
        if hit is None:
            if level == top and lost is not None and not any(MAIN_END.search(s.title) for s in out):
                lost.append(title)
            continue
        last = hit[0]
        bare = SEC_NUM.sub("", title) if hit[1] and title.startswith(hit[1]) else title
        out.append(Section(f"{hit[1]} {bare}" if hit[1] else title, lines[last][0], level - top + 1))
    found = sum(s.level == 1 for s in out)
    if found >= 3 and found >= 0.6 * chapters:
        return out
    if lost:
        lost.clear()  # another document's outline: nothing is missing from this text
    return []


STANDARD = re.compile(r"^(introduction|relatedworks?|background|preliminaries|experiments?|experimental(setup|results)|results|"
                      r"evaluation|discussion|conclusions?|references)$")


def _sized_sections(text: str, lines: list[tuple], body_h: float | None) -> list[Section]:
    """The numbered headings, told from affiliations, numbered lists and table rows by their size: that of the paper's
    own "Introduction", "Conclusion", … Where headings are larger than the text, a title may hold anything."""
    std = sorted(ln.h for _, _, ln in lines  # "C ONCLUSION" in small caps has no number C
                 if STANDARD.match(_flat(ln.text)) or STANDARD.match(_flat(SEC_NUM.sub("", ln.text))))
    h0 = std[len(std) // 2] if len(std) >= 2 else 0
    if not body_h or h0 < 1.05 * body_h:  # IEEE sets its headings in the size of the text
        return sections_for(text)
    starts = [at for at, _, _ in lines]

    def is_chapter(at: int) -> bool:
        return abs(lines[bisect.bisect_right(starts, at) - 1][2].h - h0) <= 0.05 * h0
    return _numbered_sections(text, is_chapter)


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


def _numbered_sections(text: str, is_chapter=None) -> list[Section]:
    """`is_chapter(offset)`: whether the title there has the size of a chapter heading (PDF only)."""
    sections = []
    # the number and the title may be on separate lines (common in PDF layouts); the title may be upper case
    for m in re.finditer(r"(?m)^[ \t]*(\d+(?:\.\d+)*)\.?(?:[ \t]+|[ \t]*(?:\n[ \t]*){1,2})([A-Z][A-Za-z\-,: ]{2,70}|[%s][^\n。，；！？]{1,40})$" % CJK, text):
        parts = m.group(1).split(".")
        if int(parts[0]) > 12 or int(parts[0]) == 0 or any(len(p) > 2 for p in parts) or any(int(p) > 20 for p in parts[1:]):
            continue  # table values such as "65.2 OK-VQA", "0.78 Bandit" or "4.61 PGD" are not headings
        if len(m.group(2).split()) > 8:
            continue  # a sentence after a footnote number ("2 While there are efficient methods to …"), not a title
        if is_chapter and len(parts) == 1:
            continue  # read below, by size
        sections.append(Section(f"{m.group(1)} {m.group(2).strip()}", m.start(), len(parts)))
    if is_chapter:
        for m in re.finditer(r"(?m)^[ \t]*(\d{1,2})\.?(?:[ \t]+|[ \t]*(?:\n[ \t]*){1,2})([A-Z][^\n]{1,90})$", text):
            if 0 < int(m.group(1)) <= 20 and is_chapter(m.start(2)):
                sections.append(Section(f"{m.group(1)} {m.group(2).strip()}", m.start(), 1))
        sections.sort(key=lambda x: x.start)
    intro = next((i for i, x in enumerate(sections) if x.level == 1 and _flat(SEC_NUM.sub("", x.title)) == "introduction"), 0)
    sections = _in_order(sections[intro:])  # numbered lines before the introduction are affiliations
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
                           r"data\s+availability|code\s+availability|online\s+methods|摘要|(?:%s)|(?:本文|所提)?(?:%s)(?:设计|介绍|概述)?)\.?$" % ("|".join(ZH[k] for k in ("skip", "eval", "end")), ZH["method"]), re.I)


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


def _check_chapter(d: Draft, text: str) -> None:
    if re.search(r"(?m)^[\s#]*(?:(?:1|I)\.?\s+)?(Introduction|I ?NTRODUCTION|%s)\s*$" % ZH["intro"], text):
        d.warnings.append("the method text includes the introduction — the method chapter was probably not found: check the "
                          "chapters listed, or give the section by hand")
    if count(text) < 300:
        d.warnings.append(f"the method text has {count(text)} words — under 300 words usually means the method chapter "
                          "was not found")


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
        if short and (h or METHOD_HEADINGS.match(p) or re.match(r"^\s*\d+(\.\d+)*\.?\s+[A-Z%s]" % CJK, p)):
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
        return _tex(path, blind)
    raise PaperFigError(f"unsupported draft format '{kind[1:] or path.name}' (use a .tex dir/file or LaTeX .zip, "
                        ".pdf, .md, .txt or .docx)")


START_SKIP = re.compile(r"^\s*(abstract|introduction|related\s+work|background|preliminar|problem\s+(statement|formulation|setting|definition)|notation|motivation|摘要|%s)" % ZH["skip"], re.I)
EVAL_RE = re.compile(r"(experiment|evaluation|results|empirical|ablation|%s)" % ZH["eval"], re.I)
END_RE = re.compile(r"(experiment|evaluation|results|empirical|discussion|conclusion|limitation|related\s+work|acknowledg|references|appendix|"
                    r"supplement|broader\s+impact|ablation|ethics|reproducib|availability|author\s+contributions|%s|%s|相关工作)" % (ZH["eval"], ZH["end"]), re.I)
MAIN_END = re.compile(r"(conclusion|acknowledg|references|appendix|supplement|ethics|reproducib|%s)" % ZH["end"].replace("讨论|", ""), re.I)
IMPL_RE = re.compile(r"(implementation\s+details?|training\s+details?|hyper-?\s*parameters|%s)" % ZH["impl"], re.I)
METHOD_TITLE = re.compile(r"^\s*(the\s+|our\s+)?((proposed|overall|materials\s+and|online)\s+)?(method|methods|methodology|methodologies|approach)\b"
                          r"|\b(proposed|our)\s+(\w+\s+)?(method|approach|framework|model|architecture)\b|\bformulation\b"
                          r"|(?<!实验)(?<!评价)(?:方法|算法)(?!比较|对比)|^\s*(?:本文|所提)?(?:%s)" % ZH["method"], re.I)
INTRO_RE = re.compile(r"\bintroduction\b|^\s*(?:%s)" % ZH["intro"], re.I)


def _heading_title(t: str) -> str:
    t = re.sub(r"^\s*(\d+(\.\d+)*\.?\s*|[IVX]+\.?\s+(?=[A-Z][a-z]))", "", t)
    return re.sub(r"\b([A-Z]) (?=[A-Z]{2,}\b)", r"\1", t)  # small caps extract as "E VALUATION"


def method_section(d: Draft) -> str:
    """The method chapter from the numbered headings; when those give no usable method (fewer than three section
    numbers — a Nature-style paper whose only numbered lines are table rows —, no method heading, or tables), the
    unnumbered standard headings are tried instead."""
    probe = Draft(d.text, list(d.sections), d.source_kind)
    out = _method_from(probe)
    d.taken, d.left = probe.taken, probe.left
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
                d.taken, d.left = alt_d.taken, alt_d.left
                _check_chapter(d, alt)
                return alt
    d.warnings.extend(w for w in probe.warnings if w not in d.warnings)
    _check_chapter(d, out)
    return out


DETAIL_RE = re.compile(IMPL_RE.pattern + r"|\b(network|model)\s+architectures?\b|\barchitectur\w+\s+(details?|config)", re.I)
SPEED_RE = re.compile(r"(efficien|latency|run-?\s*time|inference\s+(speed|time|cost)|real-?time|deployment|computational\s+(cost|complexity))", re.I)


def beyond_method(d: Draft, method: str) -> str:
    """What the method needs and other chapters hold, each part under a line that says where it stands: the abstract
    and the end of the introduction (the claim), the implementation details wherever they are (an appendix chapter as
    well: depths, widths, steps) and the sections on speed (what a real-time method is sold on). A blind run read the
    method chapter alone and could give neither the depth of its new modules nor the measured latency (2026-12-25)."""
    secs = sorted(d.sections, key=lambda s: s.start)
    parts = []
    intro = next((i for i, s in enumerate(secs) if INTRO_RE.search(_heading_title(s.title))), None)
    if intro is not None:
        a = re.search(r"^\W*(?:\d\s+)?(?:A\s?BSTRACT\b|摘\s*要)\W*", d.text[:secs[intro].start], re.I | re.M)
        if a:
            parts.append(("Abstract", cut(d.text[a.end():secs[intro].start], 400)))
        end = secs[intro + 1].start if intro + 1 < len(secs) else len(d.text)
        paras, last = re.split(r"\n\s*\n", d.text[secs[intro].start:end].strip())[1:], []
        while paras and count(" ".join(last + paras[-1:])) <= 350:
            last.insert(0, paras.pop())
        parts.append(("the end of the introduction", "\n\n".join(last)))
    for i, s in enumerate(secs):
        t = _heading_title(s.title)
        nxt = next((x for x in secs[i + 1:] if x.level <= s.level), None)
        leaf = i + 1 == len(secs) or secs[i + 1].level <= s.level
        n = 0 if re.search(r"\bbaselines?\b", t, re.I) else 900 if DETAIL_RE.search(t) else 350 if SPEED_RE.search(t) and leaf else 0
        body = d.text[s.start:nxt.start if nxt else len(d.text)].strip()
        if n and body not in method and not any(body in p for _, p in parts):
            parts.append((s.title.strip(), cut(body, n)))
    out, room = "", 2500
    for where, body in parts:
        body = cut(body, room)
        if body:
            out += f"\n\n[Outside the method chapter — {where}]\n\n{body}"
            room -= count(body)
    d.also = [w for w, b in parts if b]
    return out


ONE = r"(?:[A-Z](?:\.\d+)*|\d+(?:\.\d+)+)"  # A, A.2, 3.1
CITES = re.compile(r"(?:Appendix|Appendices|Appx?\.|Sections?|Sect?s?\.|§+|Supp(?:lementary|\.)?(?:\s+(?:Material|Section))?)[\s~]*(" + ONE + r"\b"
                   r"(?:\s*(?:,|and|&|–|-)\s*(?:Sec\.|Section|Appendix)?\s*" + ONE + r"\b)*)")


def cited(d: Draft, method: str, more: str) -> str:
    """The sections the method chapter cites and the text given to the agents does not hold, with their lines in the whole
    paper (written beside it as paper.txt): how a drawn step is done often stands only there. Listed, not copied: cited
    ablations and proofs are long, and a cut that keeps the first ones lost the one that mattered (2026-12-25)."""
    secs, have = sorted(d.sections, key=lambda s: s.start), " ".join((method + " " + more).split())
    ids = {x for g in CITES.findall(" ".join(method.split())) for x in re.findall(ONE, g)}
    hits = []
    for i, s in enumerate(secs):
        num = re.match(r"\s*" + ONE + r"(?=[.:\s])", s.title)
        if not (num and num[0].strip() in ids or f"“{s.title}”" in method):
            continue
        nxt = next((x for x in secs[i + 1:] if x.level <= s.level), None)
        end = nxt.start if nxt else len(d.text)
        body = d.text[s.start:end].strip()
        if " ".join(body.split()[:40]) not in have:
            hits.append((s, end, body))
    hits = [h for h in hits if not any(o[0].start > h[0].start and o[1] <= h[1] for o in hits)]  # a cited part, not its whole chapter
    line = lambda at: d.text.count("\n", 0, at) + 1  # noqa: E731
    return "" if not hits else ("\n\n[Cited by the method and not given here: read in paper.txt, beside this file, the ones about a part you handle]\n\n"
                                + "\n".join(f"- {s.title.strip()}: lines {line(s.start)}–{line(s.start + len(d.text[s.start:end].rstrip()))}"
                                            for s, end, _ in hits) + "\n")


def for_agents(d: Draft, source=None) -> tuple[str, str, str]:
    """(the method chapter, what goes under it, the whole paper). `source`: the draft's path; a prepared method text (a
    benchmark's) has the paper it was cut from beside it."""
    method = method_section(d)
    more = beyond_method(d, method)
    beside = Path(source).with_name("paper.txt") if source and d.source_kind == "txt" else None
    whole = beside.read_text(encoding="utf-8") if beside and beside.is_file() else d.text
    return method, more + cited(d, method, more), whole


def _start_of(chapters: list[Section]) -> Section | None:
    """The chapter the method starts at. Before the experiments: the one that says "method" (or the formulation it
    rests on), else the first past introduction and background — a method is often titled with its own name, and a
    later chapter that says "model" (a variant, a scaling study) does not outrank it. Then a method chapter after a
    motivating study or, as journals have it, at the end."""
    t = lambda s: _heading_title(s.title)  # noqa: E731
    named = [s for s in chapters if METHOD_TITLE.search(t(s))]
    n = next((i for i, s in enumerate(chapters) if EVAL_RE.search(t(s)) and s not in named), len(chapters))
    main = next((i for i, s in enumerate(chapters) if MAIN_END.search(t(s)) and s not in named), len(chapters))
    before = chapters[:min(n, main)]
    own = [s for s in before if not START_SKIP.match(t(s)) and not END_RE.search(t(s))]
    late = [s for s in chapters[n:main] if s in named and any(EVAL_RE.search(t(x)) for x in chapters[chapters.index(s) + 1:main])]
    rest = [s for s in chapters if not START_SKIP.match(t(s)) and not END_RE.search(t(s))]
    return next(iter([s for s in before if s in named] + late + own + named + rest), None)


def _method_from(d: Draft) -> str:
    """The method chapter: from `_start_of` (the chapter that names the method, else the first after
    introduction / related work / background) up to the first later top-level section that is experiments,
    results, discussion or conclusion. A method often spans sections (Model + Training)."""
    secs = sorted(d.sections, key=lambda s: s.start)
    if not secs:
        d.warnings.append("no section headings found; using the whole draft")
        return d.text
    intro = next((s for s in secs if INTRO_RE.search(_heading_title(s.title))), None)
    if intro is not None:  # numbered lines before the introduction are affiliations or title-page noise
        secs = [s for s in secs if s.start >= intro.start]
    top = min(s.level for s in secs)
    if d.source_kind in ("md", "docx") and len(secs) > 2 and [s.level for s in secs].count(top) == 1 and secs[0].level == top \
            and not SEC_NUM.match(secs[0].title) and not METHOD_TITLE.search(secs[0].title):
        secs = secs[1:]  # the one heading above all others is the paper's title (Markdown, Word), not a chapter
        top = min(s.level for s in secs)
    lvl1 = [s for s in secs if s.level == top]
    num = lambda s: int(re.match(r"\s*(\d+)", s.title).group(1)) if re.match(r"\s*(\d+)", s.title) else None  # noqa: E731
    start = _start_of(lvl1)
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
        if END_RE.search(_heading_title(s.title)) and not METHOD_TITLE.search(_heading_title(s.title)):
            end = s
            break
    out = d.text[start.start:(end.start if end else len(d.text))]
    d.taken = [s.title for s in lvl1 if start.start <= s.start < (end.start if end else len(d.text))]
    d.left = [s.title for s in lvl1 if s.title not in d.taken]
    if end is not None:  # implementation details live under Experiments but describe the method (tools, sizes, rounds)
        for i, s in enumerate(secs):
            if s.start < end.start or s.level <= top or not IMPL_RE.search(_heading_title(s.title)):  # a subsection
                continue
            nxt = next((t for t in secs[i + 1:] if t.level <= s.level), None)
            out += "\n\n" + d.text[s.start:(nxt.start if nxt else len(d.text))]
            d.taken.append(s.title)
            break
    return out
