"""Where the method chapter is. 2026-12-25: a blind run's method text was the affiliation, the abstract and the
introduction (the chapter carried the method's own name, "3 FocusMe"), with no warning; on 105 cached papers about one in
eight extractions took the wrong chapter. The PDF's outline, then the headings' size, now say where chapters start."""
import re
from pathlib import Path

import pytest

from paperfig import extract as X
from paperfig.refs import Block, Line


def secs(*titles):
    return [X.Section(t, i * 100, 1) for i, t in enumerate(titles)]


def pick(*titles):
    text = "".join(f"{t}\n".ljust(100, "x") for t in titles)
    d = X.Draft(text, secs(*titles), "pdf")
    m = X.method_section(d)
    return [t for t in titles if f"{t}\n" in m]


@pytest.mark.parametrize("titles, want", [
    # the chapter named after the method
    (("1 Introduction", "2 Related Work", "3 FocusMe", "4 Experimental Setup", "5 Results", "6 Conclusion"), ["3 FocusMe"]),
    # a later chapter with "model" in its title does not outrank the method before the experiments
    (("1 Introduction", "2 Switch Transformer", "3 Scaling Properties", "4 Downstream Results",
      "5 Designing Models with Data, Model, and Expert-Parallelism", "6 Related Work", "9 Conclusion"),
     ["2 Switch Transformer", "3 Scaling Properties"]),
    (("1 Introduction", "2 Related Work", "3 A Large-Scale Noisy Image-Text Dataset", "4 Pre-training", "5 Experiments and Results",
      "6 Ablation Study", "8 Multilingual ALIGN Model", "9 Conclusion"), ["3 A Large-Scale Noisy Image-Text Dataset", "4 Pre-training"]),
    # a method chapter that also names the experiments
    (("1 Introduction", "2 Related work", "3 Methods and experimental details", "4 Results", "5 Discussion"),
     ["3 Methods and experimental details"]),
    # an empirical study that motivates the method comes first
    (("1 Introduction", "2 An Empirical Study of Drift", "3 Method", "4 Experiments", "5 Conclusion", "A Method Details",
      "B Additional Results"), ["3 Method"]),
    # journals put the methods last
    (("Introduction", "Results", "Discussion", "Methods", "Data availability", "References"), ["Methods"]),
    (("I Introduction", "II Problem Formulation", "III Method", "IV Experimental Setup", "V Results"),
     ["II Problem Formulation", "III Method"]),
    # the appendix does not outrank a method named after itself
    (("1 Introduction", "2 Background", "3 FlashAttention-3: Algorithm", "4 Empirical Validation", "5 Conclusion",
      "A Method Details", "B Additional Experiments"), ["3 FlashAttention-3: Algorithm"]),
])
def test_the_method_chapter_is_chosen_from_the_structure(titles, want):
    assert pick(*titles) == want


def _lines(rows, page=1):
    """[(text, height)] → the (offset, page, Line) list `_pdf` builds, and its text (one block per row)."""
    out, at = [], 0
    for i, (t, h) in enumerate(rows):
        out.append((at, page, Line(72, 100 + 20 * i, 72 + 5 * len(t), 100 + 20 * i + h, t)))
        at += len(t) + 2
    return out, "\n\n".join(t for t, _ in rows)


PAPER = [("1 Timekettle AI Lab, Shenzhen, China", 10), ("2 Institute for AI, Tsinghua University", 10), ("ABSTRACT", 12),
         ("Recovering speech needs a cue.", 10), ("1", 12), ("I NTRODUCTION", 12), ("Our contributions are three.", 10),
         ("1. We propose a causal framework for enhancement", 10), ("2. We construct the first real-world set", 10),
         ("2", 12), ("R ELATED W ORK", 12), ("Others did this.", 10), ("3", 12), ("F OCUS M E -V2 (F OCUS )", 12), ("Ours.", 10),
         ("4", 12), ("E XPERIMENTAL S ETUP", 12), ("8 Avg LLM Score", 10), ("5", 12), ("R ESULTS", 12), ("Better.", 10),
         ("6", 12), ("C ONCLUSION", 12), ("Done.", 10)]


def test_headings_are_told_from_affiliations_and_lists_by_their_size():
    lines, text = _lines(PAPER)
    got = X._sized_sections(text, lines, body_h=10)
    assert [re.sub(r"\s+", " ", s.title) for s in got] == ["1 I NTRODUCTION", "2 R ELATED W ORK", "3 F OCUS M E -V2 (F OCUS )",
                                                          "4 E XPERIMENTAL S ETUP", "5 R ESULTS", "6 C ONCLUSION"]
    m = X.method_section(X.Draft(text, got, "pdf"))
    assert "Ours." in m and "Others" not in m and "contributions" not in m


def test_the_outline_names_the_chapters_even_when_the_text_damages_them():
    lines, text = _lines(PAPER)
    outline = [(1, "Introduction", 1), (1, "Related Work", 1), (1, "FocusMe-v2 (Focus)", 1), (1, "Experimental Setup", 1),
               (1, "Results", 1), (1, "Conclusion", 1)]
    got = X._outline_sections(outline, lines)
    assert [s.title for s in got] == ["1 Introduction", "2 Related Work", "3 FocusMe-v2 (Focus)", "4 Experimental Setup",
                                      "5 Results", "6 Conclusion"]
    assert text[got[2].start:].startswith("3\n\nF OCUS M E")
    assert X._outline_sections([(1, "Slide 1", 1), (1, "Slide 2", 1), (1, "Slide 3", 1)], lines) == []  # not this text's


def test_a_wrapped_heading_and_an_outline_with_a_root_are_found():
    lines, _ = _lines([("1 Introduction", 12), ("Text.", 10), ("2 Self-RAG: Learning to Retrieve, Generate", 12),
                       ("and Critique", 12), ("Ours.", 10), ("3 Experiments", 12), ("Numbers.", 10), ("4 Conclusion", 12)])
    outline = [(1, "The paper's title", 1), (2, "Introduction", 1), (2, "Self-RAG: Learning to Retrieve, Generate and Critique", 1),
               (3, "A subsection the text lost", 1), (2, "Experiments", 1), (2, "Conclusion", 1)]
    got = X._outline_sections(outline, lines)
    assert [(s.title, s.level) for s in got][:2] == [("1 Introduction", 1),
                                                     ("2 Self-RAG: Learning to Retrieve, Generate and Critique", 1)]


def test_a_table_column_named_like_a_chapter_is_not_the_chapter():
    lines, _ = _lines([("1 Introduction", 12), ("Model", 9), ("Multi-Doc Retriever", 9), ("Text.", 10), ("2", 12), ("Model", 12),
                       ("Ours.", 10), ("3 Experiments", 12), ("Numbers.", 10), ("4 Conclusion", 12)])
    got = X._outline_sections([(1, "1 Introduction", 1), (1, "2 Model", 1), (1, "3 Experiments", 1), (1, "4 Conclusion", 1)], lines)
    assert got[1].title == "2 Model" and got[1].start == lines[4][0]


def test_what_was_taken_is_said_and_a_wrong_text_warns():
    titles = ("1 Introduction", "2 Related Work", "3 FocusMe", "4 Experiments", "5 Conclusion")
    d = X.Draft("".join(f"{t}\n".ljust(100, "x") for t in titles), secs(*titles), "pdf")
    X.method_section(d)
    assert d.taken == ["3 FocusMe"] and "2 Related Work" in d.left
    d = X.Draft("1 Introduction\n\nWe study things.\n\nAnd more things.", [], "pdf")
    X.method_section(d)
    assert any("introduction" in w for w in d.warnings) and any("300 words" in w for w in d.warnings)


def test_a_run_in_heading_stays_before_its_paragraph():
    """A bold heading that opens a paragraph is a block of its own, a hair lower than the paragraph's first line."""
    head = Block(72, 200.4, 150, 210, [Line(72, 200.4, 150, 210, "Rolling Inference.")])
    para = Block(72, 200, 540, 236, [Line(155, 200, 540, 210, "At test time the model keeps"), Line(72, 212, 540, 222, "a cache of estimates.")])
    before = Block(72, 160, 540, 190, [Line(72, 160, 540, 170, "An earlier paragraph.")])
    assert X._reading([para, head, before]) == [before, head, para]


def test_a_heading_that_opens_a_page_and_a_first_page_with_a_narrow_abstract_are_kept(tmp_path, monkeypatch):
    """Text above the first body line was taken for a running head, and a first page's text for its margin when the
    abstract is set narrower: chapter 2 of one paper and page 1 of three were gone from the text (2026-12-25)."""
    from paperfig import refs

    def body(x0, x1, y, n):
        ls = [Line(x0, y + 12 * i, x1, y + 9 + 12 * i, "the quick brown fox jumps over the lazy dog again") for i in range(n)]
        return Block(x0, y, x1, ls[-1].y1, ls)

    def one(x, y, h, t):
        return Block(x, y, x + 6 * len(t), y + h, [Line(x, y, x + 6 * len(t), y + h, t)])
    p1 = refs.Page(1, 612, 792, [body(144, 468, 200, 14), one(108, 420, 11, "1"), one(126, 420, 11, "Introduction"), body(108, 504, 440, 6)])
    p2 = refs.Page(2, 612, 792, [one(250, 40, 8, "Published at a conference"), one(108, 74, 11, "2"), one(126, 74, 11, "Our Networks"),
                                 body(108, 504, 97, 40)])
    p3 = refs.Page(3, 612, 792, [body(108, 504, 97, 40)])
    doc = refs.Doc(Path("x.pdf"), [p1, p2, p3])
    refs._body_stats(doc)
    monkeypatch.setattr(refs, "_layout", lambda p: doc)
    text = [b.text for _, b in X._pdf_blocks(Path("x.pdf"), True)[0]]
    assert "Our Networks" in text and "2" in text and "Introduction" in text and "Published at a conference" not in text
    assert sum(t.startswith("the quick") for t in text) == 4


def test_an_equation_between_the_text_and_a_figure_is_not_the_figures_text():
    """The first equation of one paper, and the headings above figures of many, stood between the last paragraph and the
    figure and were dropped with the figure's own labels (2026-12-25)."""
    def one(x, y, t, h=9):
        return Block(x, y, x + 5 * len(t), y + h, [Line(x, y, x + 5 * len(t), y + h, t)])
    eq, where = one(272, 160, "x = s + n + i,"), one(108, 178, "where s, n, i denote speech, noise and interference.")
    title, label, below = one(250, 200, "Stage one"), one(200, 250, "conv"), one(250, 341, "(a) training")
    region, graphics = (102, 152, 510, 354), (122, 205, 496, 338)
    blocks = [eq, where, title, label, below]
    assert X._figure_text(blocks, region, graphics, "above", 9.0) == {id(title), id(label), id(below)}
    # a caption above its figure: the text that follows the figure is the paper's
    after = one(108, 372, "The encoder then maps it.")
    assert X._figure_text([label, below, after], (102, 180, 510, 400), graphics, "below", 9.0) == {id(label), id(below)}


CACHE = Path.home() / ".cache/paper-figure/refs"
REAL = {"2310.11511": "3 self-?rag", "2407.08608": "3 flash", "2008.13535": "3 proposed architecture", "2101.03961": "2 switch",
        "2410.10762": r"\d the design details", "2203.02155": "3 methods and", "2106.05346": "2 model", "2306.12059": "3 e ?quiformer", "2205.10803": "3 the graphmae", "2307.08621": r"(2 )?retentive", "2305.06500": "2 vision-language", "2111.09881": "3 method", "2412.13303": "3 architecture", "1808.09781": "iii methodology",
        "2102.05918": "3 a large", "2503.08352": "3 gs point", "2012.09688": "3 transformer for", "2204.01691": "3 saycan"}


@pytest.mark.parametrize("paper", sorted(REAL))
def test_real_papers_start_at_their_method(paper):
    pdf = CACHE / paper / "paper.pdf"
    if not pdf.is_file():
        pytest.skip("needs the cached PDF")
    d = X.extract_draft(pdf, blind=True)
    X.method_section(d)
    assert re.match(REAL[paper], re.sub(r"[.\s]+", " ", (d.taken or ["-"])[0]), re.I), (d.taken, [s.title for s in d.sections if s.level == 1])


# ---- what the method needs and another chapter holds (a blind run read the method chapter only: the depth of its new
# modules stood in an appendix chapter, its measured speed in the experiments, its claim in the abstract; 2026-12-25)
def paper(*parts):
    text, s = "", []
    for title, level, body in parts:
        if title:
            s.append(X.Section(title, len(text), level))
            text += title + "\n"
        text += body + "\n\n"
    return X.Draft(text, s, "pdf")


FULL = [("", 1, "A Title\nAn Author, A University\n\nAbstract\n\nWe roll one plan forward."), ("1 Introduction", 1, "Robots act.\n\n" + "filler " * 400 + "\n\nOur contributions: a rolling plan."),
        ("2 Method", 1, "The plan rolls."), ("3 Experiments", 1, "We test."), ("3.1 Implementation Details", 2, "Batch 8."),
        ("3.2 Main Results", 2, "We win."), ("4 Scaling and Efficiency Studies", 1, "Overview."), ("4.1 Capacity", 2, "Bigger is better."),
        ("4.2 Deployment Efficiency", 2, "One call takes 50 ms."), ("5 Conclusion", 1, "Done."),
        ("A Implementation Details and Protocols", 1, "Width 1280."), ("A.1 Depth", 2, "Twelve layers."), ("B Baseline Implementation Details", 1, "Theirs."),
        ("C Additional Results", 1, "More wins.")]


def test_the_method_text_carries_what_other_chapters_say_about_the_method():
    d = paper(*FULL)
    m = X.method_section(d)
    more = X.beyond_method(d, m)
    for said in ("We roll one plan forward", "Our contributions: a rolling plan", "One call takes 50 ms", "Width 1280", "Twelve layers"):
        assert said in more and said not in m
    for other in ("An Author", "We win", "Bigger is better", "More wins", "Batch 8", "Theirs", "The plan rolls", "Robots act"):
        assert other not in more
    assert "A Implementation Details and Protocols" in more.split("Width 1280")[0]  # each part says where it stands


def test_a_long_appendix_does_not_drown_the_method():
    d = paper(*FULL[:-4], ("A Implementation Details", 1, "deep " * 9000))
    assert len(X.beyond_method(d, X.method_section(d)).split()) < 2600


def test_a_paper_without_such_parts_adds_nothing():
    d = paper(("1 Method", 1, "The plan rolls."), ("2 Results", 1, "We win."), ("3 Conclusion", 1, "Done."))
    assert X.beyond_method(d, X.method_section(d)) == ""


def test_extract_and_the_benchmark_give_the_agents_both(tmp_path, capsys):
    from paperfig.__main__ import main
    f = tmp_path / "p.md"
    f.write_text("\n\n".join(("#" * lv + " " + t.split(" ", 1)[1] + "\n\n" if t else "") + b for t, lv, b in FULL))
    assert main(["extract", str(f), "--method-only", "--out", str(tmp_path / "m.txt")]) == 0
    t = (tmp_path / "m.txt").read_text()
    assert t.index("The plan rolls") < t.index("Twelve layers") and "One call takes 50 ms" in t
    assert "also taken" in capsys.readouterr().out


# ---- the whole paper beside the method text: in 12 of 37 cached papers the method chapter cites sections the agents never
# got, and settings stand in chapters it does not cite (eight pictures were computed at made-up values; 2026-12-25)
CITED = [("1 Introduction", 1, "Robots act."),
         ("2 Method", 1, "Tiles are shuffled (Appendix A.2). Depth is in Sec. 3.1, the loss in Section 2.1; see Appendices B and Z.9."),
         ("2.1 Loss", 2, "Cosine."), ("3 Experiments", 1, "We test."), ("3.1 Implementation Details", 2, "Twelve layers."),
         ("3.2 Setup", 2, "The temperature is 0.07."), ("4 Conclusion", 1, "Done."), ("A More", 1, "Overview."),
         ("A.1 Data", 2, "Two sets."), ("A.2 Augmentation Controls", 2, "A 16 x 16 grid of tiles."), ("B Proofs", 1, "Trivial.")]


def test_the_method_text_says_where_the_sections_it_cites_stand():
    d = paper(*CITED)
    m = X.method_section(d)
    index = X.cited(d, m, X.beyond_method(d, m))
    lines = d.text.splitlines()
    got = {t: (int(a), int(b)) for t, a, b in re.findall(r"^- (.+): lines (\d+)–(\d+)$", index, re.M)}
    assert list(got) == ["A.2 Augmentation Controls", "B Proofs"]  # not 3.1 (given) or 2.1 (the chapter's own); Z.9 is not there
    a, b = got["A.2 Augmentation Controls"]
    assert lines[a - 1] == "A.2 Augmentation Controls" and any("16 x 16" in t for t in lines[a - 1:b]) and "Trivial" not in " ".join(lines[a - 1:b])
    assert X.cited(paper(*FULL), "The plan rolls.", "") == ""


def test_a_tex_reference_to_a_section_keeps_its_name(tmp_path):
    (tmp_path / "m.tex").write_text(r"""\documentclass{article}\begin{document}
\section{Introduction} Hi. \section{Method} Tiles are shuffled (Appendix~\ref{app:aug}), as in \cref{fig:x} and \eqref{eq:1}.
\section{Experiments} E. \section{Conclusion} C. \appendix
\section{Augmentation Controls}
\label{app:aug}
A 16 by 16 grid.
\end{document}""")
    d = X.extract_draft(tmp_path / "m.tex")
    m = X.method_section(d)
    assert "(Appendix~“Augmentation Controls”)" in m
    assert "- Augmentation Controls: lines" in X.cited(d, m, "")


def test_extract_puts_the_whole_paper_beside_the_method(tmp_path, capsys):
    from paperfig.__main__ import main
    f = tmp_path / "p.md"
    f.write_text("\n\n".join("#" * lv + " " + t.split(" ", 1)[0] + " " + t.split(" ", 1)[1] + "\n\n" + b for t, lv, b in CITED))
    run = tmp_path / "run"
    run.mkdir()
    assert main(["extract", str(f), "--method-only", "--out", str(run / "method.txt")]) == 0
    whole, method = (run / "paper.txt").read_text(), (run / "method.txt").read_text()
    assert "temperature is 0.07" in whole and "temperature" not in method and "paper.txt" in method and "A.2 Augmentation Controls: lines" in method
    # a prepared text (a benchmark's) keeps the paper that lies beside it
    again = tmp_path / "again"
    again.mkdir()
    assert main(["extract", str(run / "method.txt"), "--method-only", "--out", str(again / "method.txt")]) == 0
    assert (again / "paper.txt").read_text() == whole
