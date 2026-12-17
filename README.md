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

## Blind-tested against the authors' own figures

Each figure was drawn from the paper's **method text only**, on papers that appeared after Claude's training data.
The authors' figure was not opened while drawing, and the image prompts never named the paper. Then a researcher
compared it with the authors' figure at print size (150 dpi), without knowing which was which.

| Paper | Preferred | What decided it |
|---|---|---|
| [UDeLA](https://arxiv.org/abs/2612.24865), MRI registration · *unseen* | **paper-figure**, clearly | |
| [MASTR](https://arxiv.org/abs/2612.24963), 3D pose estimation · *unseen* | authors | ours used dark fills; the authors' detail panel was fuller and their layout more compact |
| [EADO](https://arxiv.org/abs/2611.35147), MRI reconstruction | **paper-figure** | |
| [CT-Navigator](https://arxiv.org/abs/2611.29305), agentic CT reading | tie | ours had better detail; the authors' worked examples were good |
| [GroupMedSAM](https://arxiv.org/abs/2612.14050), medical segmentation | authors | ours left an empty area and used black fills; the authors' was easier to read module by module |
| [InstantProtect](https://arxiv.org/abs/2612.27171), face privacy · *unseen* | **paper-figure** | |
| [AquaMamba](https://arxiv.org/abs/2612.26991), underwater enhancement · *unseen* | **paper-figure** | |

*Unseen* papers were never used to tune the skill. The other three were: an earlier comparison on each fed the
skill's guidance before these figures were drawn. So far that is four wins, one tie and two losses. Each loss became
a general rule (light fills only, steps drawn rather than described, detail panels that open each module's process,
no large empty areas), backed by a build check where a program can decide it. The two papers drawn after those
rules (InstantProtect, AquaMamba) both went to paper-figure.

The two figures that won, as delivered (every block, label and line is an editable draw.io shape):

<p align="center"><img src="docs/readme/gallery-udela.png" alt="UDeLA overview drawn by paper-figure" width="100%"></p>
<p align="center"><sub><b>UDeLA</b>, registration of brain MRI across appearance changes such as tumours, from its method text only. The uncertainty-guided correspondence steps are drawn in order, with the exclusion field they share. The MR slices are schematic pictures. This figure was drawn before the light-fills rule; its dark title band would now be flagged.</sub></p>

<p align="center"><img src="docs/readme/gallery-eado.png" alt="EADO overview drawn by paper-figure" width="100%"></p>
<p align="center"><sub><b>EADO</b>, MRI reconstruction, from its method text only. Every MR picture that can be computed comes from one real IXI slice (k-space, mask, point-spread function); the offset glyph's edges are computed from the shown mask. The other images are schematic.</sub></p>

## Every part is editable

<p align="center"><img src="docs/readme/editable.gif" alt="Editing the MARS figure in draw.io: one cell recoloured, a whole path rethemed, a module renamed" width="100%"></p>

Image models draw beautiful figures, but you cannot edit a PNG. paper-figure keeps the render's composition and
palette and **draws it again natively**:

- feature blocks cell by cell;
- stacks of frames sheet by sheet;
- frozen and tuned parts marked by native icons inside the block;
- every operator, legend entry and line as real draw.io shapes, with lines attached to their boxes.

Only real data stays a picture: your input images, sample outputs, or a clearly marked stand-in. The animation above
shows real draw.io exports of edited copies of the MARS figure.

## How it works

<p align="center"><img src="docs/readme/pipeline.png" alt="The pipeline: read, references, level and budget, concepts, check, rebuild, review, deliver" width="100%"></p>
<p align="center"><sub>This diagram was made by paper-figure itself: one concept render, rebuilt as native draw.io.</sub></p>

1. **Read.** A draft analyst reads the method section (LaTeX, PDF, Word, Markdown) and records every component,
    flow and loss with a verified quote. A code analyst joins when the code has to carry the architecture. Where
    the paper and the code disagree (a part only one has, a flow the code takes only under a flag), each difference
    is listed with both sides' evidence and must be settled before drawing; what the paper does not settle, you
    decide.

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
    - 49 build checks cover lines the paper does not state, lines touching borders, parts touching a panel they are not in, hand-over tags whose names do not match, forks with no stem, arrows into a corner, slanted lines, lines through text, empty panels, empty areas larger than on 90 % of published figures, near-black fills, loops around the figure, legend gaps,
     text below 7 pt, peers at mismatched sizes and more.

7. **Review.** An independent critic, which never saw the drawing agent's reasoning, reads the figure cold, checks it
    against the paper and scores it. One fix build follows.

8. **Deliver.** You get the figure and a report: what is drawn, what was left out and why, the references used, and a
    caption draft.

In interactive mode it stops three times for your choice: the references, the concept and the delivery. In auto mode
it takes the stated default and records why.

## Why you can trust the figure

- **Every element has provenance.** Components, arrows and losses come with a quote from the method text or a
  `file:line` in the code. It works both ways: what the paper states must be drawn, and every line drawn must be a
  flow the paper states. A fact is left out only with a reason and where the reader finds it, and you see every
  omission.

- **Operators are drawn from equations, not from the render.** A weighted mix drawn as a plain sum, or a
  stop-gradient drawn as a solid line, is caught. Each operator carries its equation and the audit compares the two.

- **Codes mean one thing.** The legend explains every operator symbol, line style and state mark. Frozen,
  partly tuned and parameter-free parts are told apart; unmarked means trained.

- **Honest pictures.** It never invents a result, a sample or a number. A generated picture is always marked
  schematic, and the caption says so. MR pictures (k-space, sampling masks, aliased images, point-spread functions,
  error maps, coil images) are computed from a real image with `paperfig mri`, and the caption names what is
  simulated.

## What you get

| File | What it is |
|---|---|
| `fig.drawio` | the editable figure: native shapes, containers that move with their contents, attached arrows |
| `fig.png` | 300 dpi at your venue's column or text width |
| `fig.pdf` | vector, one page, sized to the column, no Type 3 fonts, for `\includegraphics` |
| `report.md` | what the figure shows, omissions with reasons, references, review rounds, open issues, a caption draft |
| `compare.png` | the chosen concept render beside the final figure |

Edited the figure in draw.io? `paperfig recheck fig.drawio --run RUN` lists what changed and checks the edited
file against the paper again.

## Quick start

**Requirements**

- Claude Code.
- Python ≥ 3.10 with `Pillow`, `jsonschema` and `pypdf`.
- [poppler](https://poppler.freedesktop.org/) (`brew install poppler` / `apt install poppler-utils`).
- [draw.io desktop](https://www.drawio.com) for export (on headless Linux, `xvfb-run`).
- The [Codex CLI](https://github.com/openai/codex), logged in with a ChatGPT plan that includes image generation, for
  the concept renders. Without it the skill falls back to its built-in layout engine.

```bash
git clone https://github.com/dong845/paper-figure ~/.claude/skills/paper-figure
pip install Pillow jsonschema pypdf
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

- It draws **method figures**: overviews, teasers and module details. It also draws **graphical abstracts** to
  Elsevier's, Cell Press's or JCB's stated size, type and font rules, and a survey's **taxonomy tree** or
  **timeline**. Survey figures are laid out from a spec whose every name, year and category is checked against
  your draft and .bib, never drawn by an image model. It does not plot results.
- **Cost:** a full run takes about half an hour. It uses a few hundred thousand tokens across its subagents (analyst,
  scout, critic) and three Codex image renders on your ChatGPT plan, never a paid API. For a routine module or
  architecture figure, the **fast tier** skips the scout, the concept critic and the independent review and makes
  two renders; every check on the figure itself still runs.

- **Pictures:** concept renders contain generated pictures. Data pictures in the final figure come from your files,
  one licensed dataset sample, or a stand-in marked schematic.

- **Export** needs draw.io desktop. The skill is developed on macOS; on Linux, run draw.io under `xvfb-run`.
- **Reference figures** are only studied during a run; they are never shipped or stored in this repository.

## Credits

- Gallery MR images derive from the [IXI dataset](https://brain-development.org/ixi-dataset/) (CC BY-SA 3.0);
  `docs/readme/gallery-eado.png` is shared under the same licence.

- Icons from [Lucide](https://lucide.dev) (ISC).
- The banner is composed from this skill's own outputs. Every figure on this page was drawn by paper-figure.

## License

[Apache-2.0](LICENSE). `docs/readme/gallery-eado.png` contains IXI-derived images and is CC BY-SA 3.0.
