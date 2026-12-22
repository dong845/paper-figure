<p align="center"><img src="docs/readme/banner.png" alt="paper-figure: your method section in, a camera-ready, fully editable method figure out" width="100%"></p>

<p align="center"><b>Method figures for AI papers that say exactly what your paper says,<br>drawn to published standards and editable down to every cell.</b></p>

<p align="center">A Claude Code skill · <b>English</b> · <a href="README.zh-CN.md">中文</a></p>

---

The method figure is the first thing a reviewer reads and the last thing you have time for. paper-figure draws it
with you. It reads your method section (and your code, if you have it), learns how the field's best figures draw
this kind of method, and has an image model draft **three concept designs for you to choose from**. It then
**rebuilds the one you pick as a native draw.io figure**, checks every label, line and operator against your paper,
and hands you `fig.drawio`, a 300 dpi PNG, a vector PDF and a caption draft.

Ask the way you would ask a co-author:

> *"Draw the method figure for my paper. The draft is `paper/`, we're submitting to CVPR."*
>
> *"帮我画论文的方法图，草稿在 main.tex，代码在 ./model"*

## Examples

Each figure below was drawn from a recent paper's method text. A statement-by-statement check against the papers then
found mistakes in them, which are corrected here (2026-12-22); that check is now part of every full run. The tests
rebuild their [scenes](bench/scenes) with every build check. Every block, label and line is a draw.io shape you can
move, recolour or retype.

<p align="center"><img src="docs/readme/gallery-instantprotect.png" alt="InstantProtect overview drawn by paper-figure" width="100%"></p>
<p align="center"><sub><b>InstantProtect</b>, facial privacy protection with a diffusion model (<a href="https://arxiv.org/abs/2612.27171">arXiv 2612.27171</a>). An overview, then each of the two guidance modules opened step by step in its own panel. The two faces are generated stand-ins, the face mask and attention map are schematic, and the protected face, the method's output, is an icon.</sub></p>

<p align="center"><img src="docs/readme/gallery-udela.png" alt="UDeLA overview drawn by paper-figure" width="100%"></p>
<p align="center"><sub><b>UDeLA</b>, brain MRI registration across appearance changes such as tumours (<a href="https://arxiv.org/abs/2612.24865">arXiv 2612.24865</a>). The uncertainty-guided correspondence steps in order, and the synthesis of training pairs below. The MR slices are generated stand-ins; the probability maps, the exclusion field and the warped slice are computed from them.</sub></p>

<p align="center"><img src="docs/readme/gallery-eado.png" alt="EADO overview drawn by paper-figure" width="100%"></p>
<p align="center"><sub><b>EADO</b>, MRI reconstruction (<a href="https://arxiv.org/abs/2611.35147">arXiv 2611.35147</a>). Every MR picture is computed from one real IXI slice with a simulated mask and coils (x<sup>t</sup> and g<sup>t</sup> are those of the first stage); the edge-target pictures are schematic, and the reconstruction is not shown.</sub></p>

## Every part is editable

<p align="center"><img src="docs/readme/editable.gif" alt="Editing one panel of the InstantProtect figure in draw.io: single cells recoloured, the panel rethemed, two labels retyped" width="100%"></p>

Image models draw beautiful figures, but you cannot edit a PNG. paper-figure keeps the render's composition and
palette and **draws it again natively**:

- feature blocks cell by cell;
- stacks of frames sheet by sheet;
- frozen and tuned parts marked by native icons inside the block;
- every operator, legend entry and line as real draw.io shapes, with lines attached to their boxes.

Only real data stays a picture: your input images, sample outputs, or a clearly marked stand-in. The animation above
is made of real draw.io exports of the InstantProtect figure's panel (b) before and after each edit.

## How it works

<p align="center"><img src="docs/readme/pipeline.png" alt="The pipeline: read, references, level and budget, concepts, check, rebuild, review, deliver" width="100%"></p>
<p align="center"><sub>This diagram was made by paper-figure itself: one concept render, rebuilt as native draw.io.</sub></p>

1. **Read.** A draft analyst reads the method section (LaTeX, PDF, Word, Markdown) and records every component,
    flow and loss with a verified quote. A code analyst joins when the code has to carry the architecture. Where
    the paper and the code disagree (a part only one has, a flow the code takes only under a flag), each difference
    is listed with both sides' evidence and must be settled before drawing; what the paper does not settle, you
    decide. Then a checker who sees only the paper judges this reading statement by statement: each part's inputs and
    operation, each equation, what is trained. Design starts when nothing in it is wrong.

2. **References.** Content references are figures of the most similar methods, found by method rather than topic, from
    a knowledge base of **518 annotated figures from top venues across 24 research areas** plus a live search. Style
    references are the field's best-designed figures, with measured palettes. **You pick both.**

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

- **Your venue's rules on AI images come first.** Before anything is drawn, it quotes what your venue says about
  figures made with an image model, with the page it was read on. Where generated pictures are not allowed, they block
  delivery; where use must be disclosed, the report drafts the disclosure. For a venue whose page nobody has read yet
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

## Quick start

**Requirements**

- Claude Code.
- Python ≥ 3.10 with `Pillow`, `jsonschema`, `pypdf`, `numpy` and `scipy`.
- [poppler](https://poppler.freedesktop.org/) (`brew install poppler` / `apt install poppler-utils`).
- [draw.io desktop](https://www.drawio.com) for export (on headless Linux, `xvfb-run`).
- The [Codex CLI](https://github.com/openai/codex), logged in with a ChatGPT plan that includes image generation, for
  the concept renders. Without it the skill falls back to its built-in layout engine.

```bash
git clone https://github.com/dong845/paper-figure ~/.claude/skills/paper-figure
pip install Pillow jsonschema pypdf numpy scipy
PYTHONPATH=~/.claude/skills/paper-figure python3 -m paperfig doctor   # checks everything above
codex login status                                                    # concept renders use your ChatGPT plan
```

**Or install it as a Claude Code plugin** (Claude Code 2.1.275 or later); the requirements above still apply:

```
/plugin install paper-figure --marketplace dong845/paper-figure
```

Then ask Claude Code for a figure. The skill triggers on requests like *"draw the architecture diagram for this
repo"*, *"make a teaser figure for our NeurIPS submission"* or *"把这个模块画成细节图"*. It asks up front for the venue,
the figure type, figures you'd like it to follow, and any real images to show.

## Scope and limits

- It draws **method figures**: overviews, teasers and module details. It also draws **graphical abstracts**
  to JCB's stated size, type and font rules, and a survey's **taxonomy tree** or **timeline**. Elsevier's journals,
  Cell Press included, forbid general-purpose AI tools for graphical abstracts, so for them it stops unless you have
  the editor's written permission. Survey figures are laid out from a spec whose every name, year and category is checked against
  your draft and .bib, never drawn by an image model. It does not plot results.
- **Cost:** a full run takes about half an hour. It uses a few hundred thousand tokens across its subagents (analyst,
  scout, critic), about 100,000 more for each of the two statement checks (2 to 3 minutes each), and three Codex image
  renders on your ChatGPT plan, never a paid API. For a routine module or architecture figure, the **fast tier** skips
  the scout, the check of the reading, the concept critic and the independent review and makes two renders; every check
  on the figure itself still runs.

- **Pictures:** concept renders contain generated pictures. Data pictures in the final figure come from your files,
  one licensed dataset sample, or a stand-in marked schematic.

- **Export** needs draw.io desktop. The skill is developed on macOS; on Linux, run draw.io under `xvfb-run`.
- **Reference figures** are only studied during a run; they are never shipped or stored in this repository.

## Credits

- Gallery MR images derive from the [IXI dataset](https://brain-development.org/ixi-dataset/) (CC BY-SA 3.0);
  `docs/readme/gallery-eado.png` and the MR pictures in `bench/scenes/eado` are shared under the same licence.

- Icons from [Lucide](https://lucide.dev) (ISC).
- The banner and the animation are made from the UDeLA and InstantProtect scenes above
  ([`docs/readme/src/build.py`](docs/readme/src/build.py)). Every figure on this page was drawn by paper-figure.

## License

[Apache-2.0](LICENSE). `docs/readme/gallery-eado.png` and `bench/scenes/eado` contain IXI-derived images and are CC BY-SA 3.0.
