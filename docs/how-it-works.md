# How paper-figure works

[README](../README.md) · **English** · [中文](how-it-works.zh-CN.md)

## The eight steps

<p align="center"><img src="readme/pipeline.png" alt="The pipeline: read, references, level and budget, concepts, check, rebuild, review, deliver" width="100%"></p>
<p align="center"><sub>This diagram was made by paper-figure itself: one concept render, rebuilt as native draw.io.</sub></p>

1. **Read.** A draft analyst reads the method section (LaTeX, PDF, Word, Markdown) and records every component,
    flow and loss with a verified quote. A code analyst joins when the code has to carry the architecture. Where
    the paper and the code disagree (a part only one has, a flow the code takes only under a flag), each difference
    is listed with both sides' evidence and must be settled before drawing; what the paper does not settle, you
    decide. Then a checker who sees only the paper judges this reading statement by statement: each part's inputs and
    operation, each equation, what is trained. Design starts when nothing in it is wrong.

2. **References.** Content references are figures of the most similar methods, found by method rather than topic, from
    a knowledge base of **518 annotated figures from top venues across 24 research areas** plus a live search. Style
    references are the field's best-designed figures, with measured palettes. **You pick both.** They are only studied
    during the run, never shipped or stored in this repository.

3. **Level & budget.** The skill decides what the figure leaves out before anything is drawn:
    - main line, contribution and detail tiers;
    - a text budget measured on published figures of the same kind.

    A clean overview beats a figure that tries to hold the whole method.

4. **Concepts.** Codex renders three genuinely different compositions, each in the concrete look of one picked style
    reference. A separate critic compares them cold: which one makes the contribution readable fastest, and what
    each would need to change. **You pick one**, and each change for it is applied or declined with a reason.

5. **Check.** The render is a draft by a model that does not know your method. Every label and arrow is traced back
    to the paper. Misspellings, invented parts and miswired mechanisms are listed for the rebuild to correct.

6. **Rebuild.** The chosen render becomes a native draw.io figure at your venue's print width:
    - the render's colours are sampled and the text comes from your paper;
    - every structure is drawn as shapes;
    - a facts gate checks that what is drawn is what the paper says;
    - every operator quotes its equation;
    - an equation-by-equation audit runs before the design pass;
    - more than 60 build checks cover what the paper does not state (a line, a loss without its input), what a reader
      would misread (hand-over tags whose names do not match, codes the legend does not explain, letters in the wrong
      style) and how it prints (lines through text or into a corner, empty panels, near-black fills, text below 7 pt,
      peers at mismatched sizes).

7. **Review.** An independent critic, which never saw the drawing agent's reasoning, reads the figure cold, checks it
    against the paper and scores it. The checker of step 1 judges what every box, tag and operator of the figure
    says, and every sentence of the caption. One fix build follows, and what changed is judged again.

8. **Deliver.** You get the figure and a report: what is drawn, what was left out and why, the references used, and a
    caption draft. The figure is also set on a page at your venue's column width, beside body text, and read there.

In interactive mode it stops three times for your choice: the references, the concept and the delivery. In auto mode
it takes the stated default and records why.

## Why you can trust the figure

- **Every element has provenance.** Components, arrows and losses come with a quote from the method text or a
  `file:line` in the code. It works both ways: what the paper states must be drawn, and every line drawn must be a
  flow the paper states. A fact is left out only with a reason and where the reader finds it, and you see every
  omission.

- **What it says is checked, not only what it connects.** A box that averages where the equation sums, or a tag that
  hands a part a quantity it does not take, has every line in place and is still wrong. Each such statement needs a
  verdict from someone who has read only the paper, with the paper's words; one that is wrong blocks delivery.

- **Operators are drawn from equations, not from the render.** A weighted mix drawn as a plain sum, or a
  stop-gradient drawn as a solid line, is caught. Each operator carries its equation and the audit compares the two.

- **Codes mean one thing.** The legend explains every operator symbol, line style and state mark. Frozen,
  partly tuned and parameter-free parts are told apart; unmarked means trained.

- **Honest pictures.** It never invents a result, a sample or a number. A generated picture is always marked
  schematic, and the caption says so. MR pictures (k-space, sampling masks, aliased images, point-spread functions,
  error maps, coil images) are computed from a real image with `paperfig mri`, and the caption names what is
  simulated.
  Where a method takes photographs or video and you have none to give, it looks on Wikimedia Commons, or through Openverse, for a real
  one of the same kind that may be printed freely, and puts its credit in the caption draft. Only the search words are sent.
- **Your venue's rules on AI images come first.** Before anything is drawn, it quotes what your venue says about
  figures made with an image model, with the page it was read on. Where generated pictures are not allowed, they block
  delivery; where use must be disclosed, the report drafts the disclosure. Elsevier's journals, Cell Press included,
  forbid general-purpose AI tools for graphical abstracts: there it stops unless you have the editor's written permission. For a venue whose page nobody has read yet
  (ICCV and IJCAI, for example), it says so instead of guessing: check that page yourself.

## What you get

| File | What it is |
|---|---|
| `fig.drawio` | the editable figure: native shapes, containers that move with their contents, attached arrows |
| `fig.png` | 300 dpi at your venue's column or text width |
| `fig.pdf` | vector, one page, sized to the column, no Type 3 fonts, for `\includegraphics` |
| `report.md` | what the figure shows, omissions with reasons, references, review rounds, open issues, a caption draft |
| `compare.png` | the chosen concept render beside the final figure |
| `figure.tex`, `page.png` | the LaTeX float at your venue's column width with its caption, and that page compiled (needs LaTeX) |
| `source/` | the scene, its pictures and the facts, from which the same figure can be built again |

Edited the figure in draw.io? `paperfig recheck fig.drawio --run RUN` lists what changed and checks the edited
file against the paper again.

## What stays editable

paper-figure keeps the chosen draft's composition and palette and draws it again natively:

- feature blocks cell by cell;
- stacks of frames sheet by sheet;
- frozen and tuned parts marked by native icons inside the block;
- every operator, legend entry and line as real draw.io shapes, with lines attached to their boxes.

Only real data stays a picture: your input images, sample outputs, or a clearly marked stand-in.

## What it draws

Overviews, teasers and module details; graphical abstracts to JCB's stated size, type and font rules; and a survey's
taxonomy tree or timeline, laid out from a spec whose every name, year and category is checked against your draft and
.bib, never drawn by an image model. It does not plot results.

For a routine module or architecture figure, ask for the **fast tier**: it skips the reference scout, the check of the
reading, the concept critic and the independent review, and makes two renders. Every check on the figure itself still runs.
