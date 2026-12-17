"""Blind DreamerV3 run: a Nature-style paper (unnumbered Introduction / Results / Methods) gave the appendix tables
as the 'method' text — table rows such as '1 Actor Critic' and '0.78 Bandit' were read as numbered headings."""
from pathlib import Path

import pytest

from paperfig.extract import Draft, _numbered_sections, method_section, sections_for

TEXT = "\n\n".join([
    "Mastering Diverse Domains through World Models",
    "Introduction",
    "Reinforcement learning has enabled computers to solve tasks through interaction.",
    "Results",
    "We evaluate the agent across many domains and report its scores in detail here.",
    "Methods",
    "World model learning. The world model learns compact representations of sensory inputs through autoencoding "
    "and enables planning by predicting future representations and rewards for potential actions.",
    "Critic learning. The critic predicts the distribution of returns under the current actor behaviour.",
    "References",
    "1. Sutton, R. Reinforcement learning.",
    "Table 4: Hyperparameters",
    "1 Actor Critic\n\n0 Gamer\n\n2 SimPLe\n\n0.78 Bandit",
])


def test_table_rows_are_not_headings():
    titles = [s.title for s in _numbered_sections(TEXT)]
    assert not any(t.startswith(("0 ", "0.")) for t in titles), titles


def test_unnumbered_section_names_are_found_and_methods_is_the_method():
    d = Draft(TEXT, sections_for(TEXT), "pdf")
    m = method_section(d)
    assert m.lstrip().startswith("Methods") and "World model learning" in m and "Critic learning" in m
    assert "Hyperparameters" not in m and "Sutton" not in m


def test_table_like_method_text_warns():
    d = Draft("Table 5\n\n" + "\n\n".join(f"{i} Task {i}  {i * 3.1:.1f}  {i * 2.7:.1f}  {i * 1.9:.1f}" for i in range(1, 40)),
              [], "pdf")
    from paperfig.extract import check_method_text
    check_method_text(d, d.text)
    assert any("table" in w.lower() for w in d.warnings)


DREAMER = Path.home() / ".cache/paper-figure/bench/dreamerv3/paper.pdf"


@pytest.mark.skipif(not DREAMER.is_file(), reason="needs the cached DreamerV3 PDF")
def test_dreamerv3_method_text_is_the_methods_section():
    from paperfig.extract import extract_draft
    m = method_section(extract_draft(DREAMER, blind=True))
    assert "world model learning" in m.lower() and "critic learning" in m.lower() and m.lower().count("table") < 5


CACHE = Path.home() / ".cache/paper-figure/bench"
EXPECT = {"reflexion": "Reflexion: reinforcement via verbal reflection", "swin": "Method", "gat": "GAT ARCHITECTURE",
          "rag": "Methods", "dreamerv3": "Learning algorithm"}


@pytest.mark.parametrize("paper", sorted(EXPECT))
def test_method_section_starts_at_the_real_heading(paper):
    pdf = CACHE / paper / "paper.pdf"
    if not pdf.is_file():
        pytest.skip("needs the cached PDF")
    from paperfig.extract import extract_draft
    d = extract_draft(pdf, blind=True)
    m = method_section(d)
    import re
    head = " ".join(m.split()[:12])
    assert re.match(r"^(\d+(\.\d+)*\.?\s+)?" + re.escape(EXPECT[paper]), head, re.I), head
    assert not any("looks like tables" in w for w in d.warnings), d.warnings


def test_sentences_are_not_headings():
    t = "1 Introduction\n\nText.\n\n2 While there are efficient methods to implement a sliding-window\n\n3 Method\n\nOurs."
    assert [s.title for s in _numbered_sections(t)] == ["1 Introduction", "3 Method"]


# Two blind runs, 2026-12-17: a superscript "4" extracted on its own line read as a second section 4 inside the
# method; table values ("4.61 PGD") and an affiliation ("2 Computer Vision Group") outvoted the unnumbered
# Methodology / Experiments headings; and a lone table header "Model" became a 215-word "method".
NUMBERED = "\n\n".join([
    "3. Methodology",
    "The network estimates the degradation residual rather than the full image distribution, stage by stage.",
    "3.1. Edge-Conditioned Scan",
    "The scan resets its hidden state at object boundaries so features do not smear across them.",
    "4\nE LP",
    "4\nThe hypernetwork spatially collapses E LP",
    "3.2. Feature Modulation",
    "A scene vector gives a channel-wise scale and shift for every stage of the encoder.",
    "3.3. Residual Estimation",
    "The skip connections estimate the physical degradation residual at every scale of the network.",
    "Model\n\nPSNR SSIM\n\n21.3 0.88",
])


def test_headings_number_upwards_and_a_lone_table_header_is_no_structure():
    titles = [s.title for s in _numbered_sections(NUMBERED)]
    assert not any(t.startswith("4") for t in titles), titles
    m = method_section(Draft(NUMBERED, sections_for(NUMBERED), "txt"))
    assert m.lstrip().startswith("3. Methodology") and "scene vector" in m and "every scale" in m


UNNUMBERED = "\n\n".join([
    "2\nComputer Vision Group, Some University",
    "Introduction",
    "Face recognition systems retrieve personal content from a single photo, which raises privacy concerns.",
    "Methodology",
    "The method starts reverse diffusion from a partially noised latent and guides it with two terms.",
    "Experiments",
    "4.61\nPGD",
    "3.25\nMethod",
    "Conclusion",
    "We presented a training-free protection method.",
])


def test_table_values_do_not_outvote_the_named_headings():
    m = method_section(Draft(UNNUMBERED, sections_for(UNNUMBERED), "pdf"))
    assert m.lstrip().startswith("Methodology") and "two terms" in m and "PGD" not in m
