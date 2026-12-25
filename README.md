<p align="center"><img src="docs/readme/banner.png" alt="Your method section in, a camera-ready figure out: a robot world-model figure drawn by paper-figure" width="100%"></p>

<p align="center"><b>English</b> · <a href="README.zh-CN.md">中文</a></p>

<p align="center">
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-2f55b0"></a>
  <img alt="Claude Code skill" src="https://img.shields.io/badge/Claude_Code-skill-5b5bd6">
  <img alt="Output: native draw.io, PDF, PNG" src="https://img.shields.io/badge/output-draw.io_·_PDF_·_PNG-1d7a4f">
</p>

**paper-figure draws the method figure for your paper.** Give it the method section, and the code if you have it. It shows
you three designs, redraws the one you pick as native, editable draw.io shapes, and checks what the figure says against
your paper.

```bash
npx skills add dong845/paper-figure
```

Then ask Claude Code, the way you would ask a co-author:

> *Draw the method figure for my paper. The draft is `paper/`, we're submitting to CVPR.*

It first asks for the venue, figures you would like it to follow, and real images to show.

## Every part stays editable

<p align="center"><img src="docs/readme/editable.gif" alt="Editing a figure in draw.io: a part is moved and its lines follow, single cells are recoloured, a panel gets a new palette, two labels are retyped" width="100%"></p>

You can't fix a label inside a PNG. Here every cell, label, operator and line is a real draw.io shape, and the lines are
attached to their boxes. Only data pictures, such as your input images, stay pictures.

## It says what your paper says

<p align="center"><img src="docs/readme/checked.png" alt="An image model's draft beside the delivered figure: three wrong connections in the draft and the same places corrected" width="100%"></p>

An image model draws beautiful figures of methods it does not understand. So before you get yours, a separate agent that
has read only your paper judges every statement the figure makes: each arrow, operator and count, and each sentence of the
caption. A statement your paper contradicts blocks delivery.

<sub>From the run on TRACE (<a href="https://arxiv.org/abs/2612.39051">arXiv 2612.39051</a>), shown in full below.</sub>

## Examples

paper-figure's drawings of recent arXiv papers, not the authors' own figures. Click one to see it at full size.

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/readme/gallery-swiftwam.png"><img src="docs/readme/gallery-swiftwam.png" alt="SwiftWAM figure" width="100%"></a><br>
      <b>Robotics</b> · SwiftWAM, a rolling world model for manipulation (<a href="https://arxiv.org/abs/2612.29342">2612.29342</a>)</td>
    <td width="50%" valign="top"><a href="docs/readme/gallery-skillweave.png"><img src="docs/readme/gallery-skillweave.png" alt="SkillWeave figure" width="100%"></a><br>
      <b>LLM agents</b> · SkillWeave, skills learnt from chat feedback (<a href="https://arxiv.org/abs/2612.41207">2612.41207</a>)</td>
  </tr>
  <tr>
    <td valign="top"><a href="docs/readme/gallery-trace-eeg.png"><img src="docs/readme/gallery-trace-eeg.png" alt="TRACE figure" width="100%"></a><br>
      <b>Brain decoding</b> · TRACE, from EEG to the image a person saw (<a href="https://arxiv.org/abs/2612.39051">2612.39051</a>)</td>
    <td valign="top"><a href="docs/readme/gallery-eado.png"><img src="docs/readme/gallery-eado.png" alt="EADO figure" width="100%"></a><br>
      <b>Medical imaging</b> · EADO, MRI reconstruction (<a href="https://arxiv.org/abs/2611.35147">2611.35147</a>)</td>
  </tr>
  <tr>
    <td valign="top"><a href="docs/readme/gallery-instantprotect.png"><img src="docs/readme/gallery-instantprotect.png" alt="InstantProtect figure" width="100%"></a><br>
      <b>Diffusion</b> · InstantProtect, facial privacy (<a href="https://arxiv.org/abs/2612.27171">2612.27171</a>)</td>
    <td valign="top"><a href="docs/readme/gallery-focusme.png"><img src="docs/readme/gallery-focusme.png" alt="FocusMe figure" width="100%"></a><br>
      <b>Speech</b> · FocusMe, enhancement guided by bone conduction (<a href="https://arxiv.org/abs/2612.34137">2612.34137</a>)</td>
  </tr>
</table>

<sub>The robot frames, the EEG and the MR slice are real data; the MR sampling mask and coils are simulated. The faces are
generated and the speech is synthetic, both as stand-ins, and small maps inside the modules are schematic. No method's
output is invented. <a href="#credits">Sources</a>.</sub>

It also draws teasers, single modules, graphical abstracts, and a survey's taxonomy tree or timeline. It does not plot
results.

## How it works

<p align="center"><img src="docs/readme/how.png" alt="Three steps: it reads the method section, you pick one of three drafts, it rebuilds and checks the figure and delivers draw.io, PDF, PNG and a report" width="100%"></p>

1. **It reads** the method section and records every part and connection with a quote from your paper.
2. **You pick** the references it learns from, out of 518 annotated top-venue figures and a live search, and then one of
   three drafts.
3. **It rebuilds** that draft at your venue's print width, with the wording, symbols and numbers of your paper.
4. **It checks** the figure: more than 60 build checks, a statement-by-statement check against the paper, and one
   independent review.

[The full process, and why you can trust the result](docs/how-it-works.md)

## What you get

| File | What it is |
|---|---|
| `fig.drawio` | the editable figure |
| `fig.pdf`, `fig.png` | vector and 300 dpi, at your venue's column or text width |
| `figure.tex` | the LaTeX float with a caption draft |
| `report.md` | what was left out and why, the references used, open questions |

Changed the figure in draw.io? `paperfig recheck` compares your edited file with the paper again.

## Requirements

Every run starts by checking your computer and tells you what is missing.

- **Claude Code**
- **[draw.io desktop](https://www.drawio.com)** for export (on headless Linux, with `xvfb-run`)
- **[poppler](https://poppler.freedesktop.org/)**: `brew install poppler` or `apt install poppler-utils`
- **[Codex CLI](https://github.com/openai/codex)**, logged in with a ChatGPT plan that includes image generation, for the
  three drafts. Without it, a built-in layout engine draws the figure.
- **Python 3.10 or later** with five packages:

```bash
pip install Pillow jsonschema pypdf numpy scipy
```

A full run takes about 45 minutes and roughly a million tokens, plus three images on your ChatGPT plan. It never calls a
paid API. For a routine figure, ask for the fast tier: two drafts and fewer reviewers, with every check on the figure itself.

<details>
<summary>Other ways to install</summary>

As a Claude Code plugin (2.1.275 or later):

```
/plugin install paper-figure --marketplace dong845/paper-figure
```

With git:

```bash
git clone https://github.com/dong845/paper-figure ~/.claude/skills/paper-figure
PYTHONPATH=~/.claude/skills/paper-figure python3 -m paperfig doctor   # checks the requirements
codex login status                                                    # the drafts use your ChatGPT plan
```

</details>

## Credits

- Robot frames: [LIBERO](https://libero-project.github.io), CC BY 4.0, from
  [lerobot/libero_goal_image](https://huggingface.co/datasets/lerobot/libero_goal_image); two of them are cropped.
- EEG: [THINGS-EEG](https://osf.io/anp5v/) (Gifford et al., 2022), CC BY 4.0. Cheetah:
  [HAV0Xunderscore](https://commons.wikimedia.org/wiki/File:Young_Cheetah_at_the_Cincinnati_Zoo.png), CC0.
- MR pictures: computed from one slice of the [IXI dataset](https://brain-development.org/ixi-dataset/), CC BY-SA 3.0.
- Icons: [Lucide](https://lucide.dev), ISC.
- Each example can be rebuilt from its [scene](bench/scenes); the other pictures come from
  [`docs/readme/src/build.py`](docs/readme/src/build.py).

## License

[Apache-2.0](LICENSE). `docs/readme/gallery-eado.png` and `bench/scenes/eado` contain IXI-derived images and are
CC BY-SA 3.0.
