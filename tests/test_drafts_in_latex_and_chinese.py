"""What twelve recent arXiv sources and a Chinese draft lost on the way to the analysis agents (2026-12-29)."""
import zipfile

import pytest

from paperfig import notation, tex, words
from paperfig.artifacts import normalise, quote_fault, quote_in
from paperfig.extract import extract_draft, for_agents

BODY = "The encoder reads every token of the input and hands its states to the decoder. " * 30
PAPER = r"""\documentclass{article}
\usepackage{xspace}
\newcommand{\ours}{WideNet\xspace}
\newcommand{\R}{\mathbb{R}}
\newcommand{\bx}{\mathbf{x}}
\newcommand{\pair}[2][q]{\langle #1, #2 \rangle}
\newcommand{\fix}[1]{{\color{black} #1}}
\renewcommand{\paragraph}[1]{\textbf{#1}}
\DeclareMathOperator{\softmax}{softmax}
\def\eps{\epsilon}
\begin{document}
\begin{abstract}
We propose \ours, which reads wide.
\end{abstract}
\section{Introduction}
Old models are narrow.

\iffalse
\ours uses nine decoders.
\fi
\section{Related Work}
Others.
\section{\texorpdfstring{{\bf \ours}}{\ours}: the {wide} model}\label{sec:m}
\ours maps $\bx \in \R^d$ to \pair{k} and \pair[a]{b} with \softmax. \fix{The gate is \textbf{learned}.} \paragraph{Noise} is $\eps\alpha$.
""" + BODY + r"""
\section{Experiments}
Numbers.
\end{document}
"""


@pytest.fixture
def method(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "main.tex").write_text(PAPER)
    d = extract_draft(tmp_path / "p")
    return for_agents(d), d


def test_the_authors_commands_are_written_out(method):
    (text, _, _), d = method
    assert text.lstrip().startswith("WideNet: the wide model")
    assert "WideNet maps $\\mathbf{x} \\in \\mathbb{R}^d$ to \\langle q, k \\rangle and \\langle a, b \\rangle with \\operatorname{softmax}. The gate is learned." in text
    assert "$\\epsilon\\alpha$" in text and "\\paragraph{Noise}" in text  # a style's own definition of a LaTeX command is layout
    assert d.taken == ["WideNet: the wide model"]


def test_the_abstract_goes_with_the_method_and_dead_text_does_not(method):
    (_, more, whole), d = method
    assert "Abstract" in d.also and "We propose WideNet, which reads wide." in more
    assert "nine decoders" not in whole


def test_a_command_that_calls_itself_or_lacks_an_argument_is_left_alone():
    assert tex.written_out(r"\newcommand{\a}{x\a}\a y") == r"\a y"
    assert tex.written_out(r"\newcommand{\b}[1]{<#1>}\b") == r"\b"
    assert tex.written_out(r"\newcommand{\b}[1]{<#1>}\b z") == "<z>"


def test_letter_styles_are_read_through_the_shorthand_and_from_a_zip(tmp_path):
    z = tmp_path / "p.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("main.tex", PAPER)
    got = notation.read(z)
    assert got["x"].get("bold") and got["R"].get("blackboard")


ZH = """# 基于频域引导的快速重建

## 摘要
本文提出频域引导网络。

## 1 引言
扫描时间长。

## 2 相关工作
稀疏先验。

## 3 本文方法
### 3.1 频域引导模块
""" + "以编码器特征作为查询，以频域特征作为键和值，计算注意力权重。" * 40 + """

## 4 实验
### 4.1 实现细节
学习率为一乘十的负四次方。

## 5 结论
有效。
"""


@pytest.mark.parametrize("name, body", [("d.md", ZH), ("d.txt", ZH.replace("#", "").replace("\n ", "\n"))])
def test_a_chinese_draft_has_a_method_chapter(tmp_path, name, body):
    (tmp_path / name).write_text(body, encoding="utf-8")
    d = extract_draft(tmp_path / name)
    text, more, _ = for_agents(d)
    assert "3 本文方法" in d.taken[0] and "以编码器特征作为查询" in text and "稀疏先验" not in text and "学习率" in text
    assert "本文提出频域引导网络" in more and not d.warnings


def test_a_method_text_that_starts_at_its_chapter_keeps_it(tmp_path):
    (tmp_path / "m.txt").write_text("3 Method\n\n" + BODY + "\n\n3.1 Encoder\n\n" + BODY + "\n\n3.2 Decoder\n\n" + BODY)
    assert for_agents(extract_draft(tmp_path / "m.txt"))[0].startswith("3 Method")


def test_a_chinese_character_says_as_much_as_two_letters():
    paper = normalise(ZH)
    assert quote_in("以编码器特征作为查询", paper) and not quote_in("注意力权重", paper) and "6 Chinese characters" in quote_fault("权重", paper)
    assert not quote_in("the encoder", normalise("the encoder reads"))  # ten letters
    assert words.count("编码器提取特征 with 3 levels") == 4 + 3 and words.cut("a b  c d", 3) == "a b  c"
