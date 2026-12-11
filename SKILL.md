---
name: paper-figure
description: Draws publication-quality method figures for AI research papers — overview/architecture diagrams, teasers (conceptual comparison) and module-detail diagrams — as editable draw.io plus PNG and PDF, from a paper draft and/or its code. Subagents analyse the draft and the code, a scout finds similar top-venue figures, the image model drafts three concept renders for the user to pick, and the chosen render is rebuilt as an editable figure whose every label and line is checked against the paper, then reviewed by an independent critic. Use whenever someone wants a method figure, architecture/framework/pipeline/model diagram, teaser figure or module figure for a paper — e.g. "draw the method figure for my paper", "make an architecture diagram from this repo", "visualise our model for the CVPR submission", "帮我画论文的方法图", "画模型结构图/框架图", "把这个模块画成细节图". Not for plots or charts of results.
---

# paper-figure

Turns what a paper and its code actually say into a camera-ready method figure. **What the figure is for, above
every rule below: it looks good, it makes the method easy to understand, and it shows the contribution.** The
conventions, lints and references are tools for that — not a template to fill. Choose the form per paper (an
illustration on the data itself, a pipeline, a before/after comparison, or a mix) by which one explains this method
best, and leave out what does not help the reader. Three promises hold on every run: **faithful** (every box and
arrow traces to the text or the code, and a facts gate checks the figure against the paper), **named** (the
authors' new modules carry their exact names), **honest** (no generated images posing as results or data; anything
unresolved is reported, never called "passed").

## How it works, and why
An image model draws a figure the way published figures look — composition, hierarchy, palette, data pictures —
in minutes: one Codex render of I-FP-INR from a faithful description looked better than a seven-build engine figure.
It also misspells, invents parts and miswires mechanisms (the same render wired the paper's key exchange module
straight instead of crossed; image-first tools ship invented bar charts and legends). So the **render is the
design, never the deliverable**: the user picks one of three renders, you check it against the paper, and
`paperfig rebuild` turns it into an editable draw.io figure whose every label comes from the paper and whose lines
pass the facts gate. The layout engine of earlier versions remains as a fallback (§ The engine path).

## Cost (keep it proportionate)
Tokens go to subagents: the two analysts, one scout (which also writes the reference cards, reusing existing ones)
and one independent figure review. Renders run on the Codex subscription, never on a paid API. Everything else is
deterministic tooling. Do not add agents, review rounds, renders or searches beyond what a step asks; let the user
review instead of looping.

## Tools and setup
- The tool is a command prefix: `PYTHONPATH=<this skill's directory> python3 -m paperfig`, written `$PAPERFIG` below.
  **Type it out in full in every command** (do not store it in a shell variable — zsh and bash will not run it).
  Exit codes: 0 ok · 1 checks failed (lint errors, invalid artifact) · 2 bad input · 3 internal error.
- Start every run with `$PAPERFIG doctor` (Python packages, poppler, draw.io desktop). If anything is missing, stop
  and tell the user what to install (draw.io: https://www.drawio.com); in auto mode, stop and report the run as void.
- Renders: the `codex` CLI, logged in with a ChatGPT plan that includes image generation (`codex login status`).
  When the first render comes back without an image, the script says why; tell the user and take the engine path.
- Subagent prompts live in `agents/`. Dispatch each with the Agent tool: *"Read `<skill dir>/agents/<name>.md` and
  follow it exactly"* plus its inputs, always including `PAPERFIG` written out in full. Never paste a prompt from memory.

## Modes
- **interactive** (default): stop at the three confirmation points — `references`, `concept`, `delivery` — with
  AskUserQuestion (selectable options, the recommended one first) and record the answer:
  `$PAPERFIG run decide RUN --point P --decision "…" --by user --why "…"`.
- **auto** (benchmarks, or the user said not to ask): never ask; take the default stated at each point and record it
  with `--by auto`. Inputs come from the task message (a benchmark gives a config: `venue`, `width`, `figure_type`,
  `focus`, `domain`, `blind`). Every choice below marked **auto:** is the default.

## Start
1. Inputs. Interactive: one AskUserQuestion round, before any work — what is settled here is not redone later.
   Ask only what you cannot infer, except the venue, which is always confirmed:
   - **target conference or journal, and single or double column** — it sets the print width, the font floor and
     the venue's figure rules (the one the template names, e.g. `\usepackage{cvpr}`, is the first option);
   - figure type (and the module, for module-detail); draft and code locations;
   - **figures to follow**: papers whose figure this one should look or be drawn like (arXiv id, title, link or a
     screenshot), or "none — recommend some" → the scout's `TARGETS` (②);
   - **real images**: sample inputs or results to show (copy them to `RUN/inputs/data/`), or stand-ins for now;
   - **page share**: how much of the page height the figure may take (about 1/4, 1/3, 1/2) → `run init --page-share`
     (it sets the render's aspect);
   - any figure or sketch of the method the authors already have — copy it to `RUN/inputs/user-draft.<ext>` (after
     `run init`); study what it does well and describe its arrangement in one concept's prompt. It is unpublished:
     never card it, never put it in the knowledge base.
   Auto: from the task message.
2. Paper identity: title = the draft's `\title{…}` / first heading; arXiv id only if the user or config gives one, else
   none. `SLUG` = the model's short name (or the title's first words), lower case with hyphens.
   `DOMAIN` = the closest id in `<skill dir>/domains/` (e.g. `image-restoration`, `diffusion`, `vision-language`),
   else a new short slug.
3. `RUN = ~/.cache/paper-figure/runs/<SLUG>-<YYYYMMDD-HHMM>`, then
   ```
   $PAPERFIG run init RUN --mode interactive|auto --type overview|teaser|module-detail --venue VENUE \
       [--draft PATH] [--code REPO] --title "TITLE" [--arxiv ID] [--focus MODULE] [--page-share F] --model <your model id>
   ```
   (`--path render` is the default; `--path engine` starts the fallback.) This creates `inputs/ assets/ refs/
   samples/ build/ critic/` and `run.json`; everything the run produces lives in `RUN`.

## ① Read the materials
1. Draft → `$PAPERFIG extract DRAFT --method-only --out RUN/inputs/method.txt` (.tex file or directory, .pdf, .md, .txt,
   .docx; add `--blind` only when the config says `blind: true`). Under ~300 words usually means the method chapter was
   not found: extract without `--method-only` and cut the method part yourself. Code → `$PAPERFIG codemap REPO --out
   RUN/inputs/code_map.json`.
2. Dispatch **draft-analyst** (`METHOD_TEXT`, `FIGURE_TYPE`, `FOCUS`, `BLIND`, `TAXONOMY=<this skill's directory>/kb/taxonomy.json`, `OUT_DIR=RUN`). When its output validates
   (step 3), dispatch **code-analyst** with `DRAFT_ANALYSIS=RUN/analysis.draft.json` (`REPO`, `CODE_MAP`, `FIGURE_TYPE`,
   `FOCUS`, `OUT=RUN/analysis.code.json`) so both use the same ids. With only one input, dispatch only that analyst
   (code only: add `TAXONOMY=<this skill's directory>/kb/taxonomy.json`).
3. Validate yourself — never trust an artifact you did not check:
   ```
   $PAPERFIG validate draft-analysis RUN/analysis.draft.json --text RUN/inputs/method.txt
   $PAPERFIG validate facts RUN/facts.json --text RUN/inputs/method.txt --analysis RUN/analysis.draft.json [--repo REPO --analysis RUN/analysis.code.json]
   $PAPERFIG validate code-analysis RUN/analysis.code.json --repo REPO
   ```
   With both a draft and code, a fact whose `ref` is `file:line` quotes the code and is checked there (add
   `--repo`); every other fact quotes the method text. When the draft barely describes the architecture (a short or
   table-heavy method text — `extract` warns about tables; under ~300 words is short), add the code's main flows
   as `file:line` facts so the gate checks them (with both analyses, as `run check` does).
   On problems, send them back to the same agent (SendMessage) once; if they persist, fix the file yourself from the
   method text and code — never by loosening a quote.
4. Code only (no draft): write `RUN/facts.json` from the code analysis (`quote` = the code line, `ref` = `file:line`)
   and `$PAPERFIG validate facts RUN/facts.json --repo REPO --analysis RUN/analysis.code.json` (every quote is
   checked at its file:line). Later steps then use `RUN/analysis.code.json` wherever they name
   `analysis.draft.json`, and the reviewer's `METHOD_TEXT` is the code map plus the code analysis — say so in the
   report.

## ② References → **confirmation point `references`**
Two kinds, picked separately. **Content references** (the scout's) are figures of similar methods: how the field
draws this kind of mechanism. **Style references** are the field's best-designed figures, whatever their method:
the look each render takes. Neither supplies the design.
1. As soon as the draft analysis validates (in parallel with the code analyst — the scout needs only the draft
   analysis), dispatch **reference-scout** (`ANALYSIS`, `PAPER` = title + arXiv id or `null`,
   `FIGURE_TYPE`, `DOMAIN`, `VENUE`, `N=6`, `WORK=RUN/refs`, `TARGETS` = the user's figures to follow or `none`).
   It selects the paradigm's source figure (`role: "paradigm"`) and neighbours ranked by method-structure similarity,
   rejects figures that redraw this paper, and writes (or reuses) one card per figure in `RUN/refs/cards/`
   (following `agents/figure-card-writer.md`).
2. Style references: `$PAPERFIG kb style --domain DOMAIN --type FIGURE_TYPE --venue VENUE --exclude-paper "ARXIV_ID
   or TITLE" --out RUN/refs/style` → `style.json` (candidates numbered, each with its measured palette) and
   `sheet.png`. A figure the user named to follow at Start is a style reference too: add it to `candidates` (next
   `n`, `crop`, `palette` = the chromatic hex colours `$PAPERFIG kb measure CROP` reports).
3. `$PAPERFIG validate refs RUN/refs/refs.json`, `$PAPERFIG refs sheet RUN/refs/refs.json --out RUN/refs/sheet.png`,
   give the user both sheets' paths, and ask in one AskUserQuestion round: (a) which content references to follow
   (multiSelect; the three strongest by their sheet numbers, the user's targets first, each with one line on what it
   would give — layout, how data is drawn), or "none fit — search again" (re-dispatch the scout once with the user's
   hint); (b) which **looks** to follow — 1 to 3 numbers from the style sheet (multiSelect; the user's own figures
   first); (c) the message — "the figure makes <the analysis' contributions> stand out and leaves out <…>" — confirm
   or correct. Write the content picks into `refs.json` `picked` (arXiv ids, or titles for papers without one) and the
   style picks (their numbers) into
   `style.json` `picked`, validate again, `run decide --point references`. **auto:** content = the user's targets,
   else the paradigm figure and the scout's best neighbour; style = the user's figures, else the first two
   candidates; the message as analysed.
4. Open the picked crops yourself (`RUN/refs/crops/`, `RUN/refs/style/crops/`): the image tool cannot see files, so
   ④ describes each look in words.
**Offline / nothing found:** write `RUN/refs/refs.json` with `"offline": true`, `selected: []` and a `notes` entry
saying why; the renders then follow the venue's conventions and the analysis alone — say so at the concept point.

## ③ Content spec → `RUN/content.md`
The one description of what the figure must say. The render prompts are written from it, the render is checked
against it, the scene takes its text from it. Fill it from the analyses and facts, not from taste — and from what
published figures know: read `references/design.md` §§ From contribution to composition · Drawing vocabulary · When
the lines are the mechanism · Against the "AI look" now. An image model draws only what its prompt names, so the
design thinking has to be in this file:
- **Takeaway** (the method in one sentence, ~5 s), **contribution** (what is new, the paper's names, what it solves,
  ~30 s), **mechanism** (the part a 2-minute reader needs drawn as its lines, not a box with words).
- **Components**: one line each — analysis id · label exactly as drawn (the paper's name and notation; variables are
  fine, formulas stay out of blocks) · how it is drawn (block, data picture, token row, icon, glyph) · its group.
  Proposed modules carry their exact names. A module that opens in an inset: at most two insets, siblings alike.
- **Representations**: how each key intermediate is drawn *as itself*, not only the operator that makes it — a row
  of coefficients that goes sparse after the threshold, tokens as chips, feature maps as stacked slices, an image as
  a picture, two branches' lines coloured by where they come from. (A blind ISTA-Net run that wrote only the
  operators got blocks with words; the engine's figure of the same paper showed the sparse code and read better.)
- **Mechanism parts**: when the analysis collapses parts the mechanism needs (its depth rule was written for the
  engine's overview), add them to `analysis.draft.json` with their quotes and to `RUN/facts.json`, re-validate both
  (①3), and say so in the report.
- **Flows**: every line, `from → to` with its label; which are training-only, inference-only, skip, loss.
- **Groups**: stages, lanes or panels, in reading order; where inputs enter and outputs leave.
- **Colour semantics**: one meaning per colour (the contribution the most saturated; data neutral; loss red …).
- **Data pictures**: each input, output and key intermediate, and where its real image comes from (⑥).
- **Omitted**: every fact not drawn — id, reason, where the reader finds it (caption, text, other figure). Omit
  details, never the main line or the contribution.

## ④ Concept renders → **confirmation point `concept`**
1. Write `RUN/concepts/manifest.json` — three items, `{"slide": k, "filename": "concept-a.png", "prompt": "…"}` (b, c).
   Each prompt (≤ 6000 characters) carries **the whole content spec in prose** — every label in quotes exactly as
   drawn, every flow, the groups and the colour semantics — plus **one composition**; the three are genuinely
   different arrangements (e.g. A: the first picked reference's arrangement, described in words; B: stages or lanes
   in reading order with the mechanism in an inset; C: built on the data, the input and output as large pictures).
   Close every prompt with **`STYLE:`** — the look of one picked style reference, written while looking at its
   crop: its measured colours as hex (from `style.json`) and what each is used for, the panel and box shapes, how
   networks, data and tokens are drawn, the typeface (serif or sans, weight), line and arrow style, density — and
   then the limits: *"A method figure for <venue>, white background, wide (aspect about <w:h>). Spell every label
   exactly as given; no equations inside blocks; every connector is straight — horizontal and vertical runs with
   right-angle elbows, no diagonal lines, no line crossing a block or a label; an opened block is matched to its
   detail panel by the same tint and title, never by slanted zoom lines; add no other text, no numbers, no charts,
   no results, no title above the figure, no logos."* Each render takes a different picked reference (fewer picks than renders: reuse one with a
   different composition); record it as the item's `"style_ref": <number>`. *Why concrete words:* tested on one content
   prompt, a reference's look carried over when described this way and barely at all when the reference image was
   attached; a generic style line gave every paper the same look. A strong style also pulls in content of its own
   (glyphs on blocks, legend entries) — ⑤ removes it. Aspect: the page share and column width give it; without a
   page share, about 2.4 : 1 for a double-column figure and 1.4 : 1 for a single column.
   `$PAPERFIG validate concepts RUN/concepts/manifest.json --refs RUN/refs/style/style.json` before generating.
2. `python3 <this skill's directory>/scripts/generate_images_codex.py RUN/concepts/manifest.json --out-dir
   RUN/concepts --orientation landscape --concurrency 3 --timeout 600` — run it in the background (2–5 minutes) and
   wait for it to finish; a failed item is re-run alone with `--only concept-b`. Then
   `$PAPERFIG rebuild flatten RUN/concepts/concept-*.png` — Codex may return a transparent PNG whose hidden pixels
   are noise; flattened onto white, every viewer and the rebuild see the real render.
3. Open every render. For each, list what it gets wrong against `content.md` (misspelt or invented labels, a wire to
   the wrong place, a missing part, merged steps the paper keeps apart, numbers or charts) — small errors are
   corrected in the rebuild; a render missing a whole branch or stage is not a candidate. Then
   `$PAPERFIG contact --panel "A=RUN/concepts/concept-a.png" --panel "B=…" --panel "C=…" --out RUN/concepts/sheet.png`.
4. Show the user the sheet, and per render one line on its composition and the errors the rebuild will correct;
   the omitted facts. Options: *A* / *B* / *C* (the one that best serves the takeaway first) / *re-render with a
   note*. A re-render (once) edits that item's prompt and runs it alone (`--only concept-b --overwrite`). Record `run decide --point concept`.
   **auto:** the render that best shows the contribution and mechanism with the fewest structural errors; why = what
   you saw.

## ⑤ Check the chosen render → `RUN/render_check.md`
Go through the chosen render element by element and line by line against `content.md` and `RUN/facts.json`, and
write one line per difference: what the render shows, what the paper says (quote or fact id), and how the rebuild
corrects it. Look hardest at the mechanism: image models draw the familiar pattern, not this paper's (the pilot's
render wired each branch's linear layer into its own sum where the paper crosses them, and merged the two branches'
losses the paper scores separately). Also list every data picture: the render's are generated (⑥), and every
line that is slanted or runs through a block or label — the rebuild draws it straight and around (the user reads
a slanted zoom line across the figure as a defect).

## ⑥ Rebuild → editable draw.io
Read `references/rebuild.md` (procedure, fields, colours, pictures, edges, facts) before writing the scene.
1. `$PAPERFIG rebuild detect RUN/concepts/<chosen>.png --out RUN/build/regions.png` and open it.
2. Write `RUN/scene.json` (`"render": "concepts/<chosen>.png"`, `"venue"` and `"width"` as in `run init` — the print
   width comes from them): the
   render's composition and palette, the text of `content.md`, the corrections of `render_check.md`; element ids =
   analysis ids; `facts.omitted` = the omitted list of `content.md`, `facts.drawn_as` for copies and merges.
3. Data pictures, in this order: **the files the user gave (`RUN/inputs/data/`)** > a demo image in the repository
   (README figures excluded — they may be the paper's own figure) > **one sample of the public dataset the paper
   uses**, if its licence allows reuse (CC0, CC BY, CC BY-SA, public domain, MIT/Apache; record url + licence in the
   report) > **asking the author** (interactive) > the render's picture marked `"illustrative": true` (the caption
   says schematic). A generated picture never poses as data; the build refuses an unmarked one.
4. `$PAPERFIG rebuild build RUN/scene.json --facts RUN/facts.json --text RUN/inputs/method.txt --out RUN/build/r1`
   → `fig.drawio`, `fig.png` (300 dpi at the print width), `fig.pdf` (vector, print width), `fig.lint.md`,
   `fig.compare.png`. Errors (a fact not drawn, a picture without provenance, text below 5.5 pt) block delivery.
5. Open `fig.png` and `fig.compare.png` and look as a designer (`line-slanted` and `line-through` warnings are
   fixed, never kept): is anything worse than the render (hierarchy, type,
   fills, spacing)? *peers* — everything at one level drawn alike? *redundancy* — does an element repeat what another
   says? *precedent* — would a published figure do this? *necessity* — does each element help the reader? Edit the
   scene (targeted edits) and build again into the same folder until it is as good as the render and the lint is
   clean.

## ⑦ One review, one fix build
1. Dispatch **figure-reviewer** (`agents/figure-reviewer.md`) with `PNG=RUN/build/r1/fig.png`,
   `RENDER=RUN/concepts/<chosen>.png`, `METHOD_TEXT`, `FACTS=RUN/facts.json`, `LINT=RUN/build/r1/fig.lint.md`,
   `PRINT_WIDTH_IN`, `OUT=RUN/critic/r1.json`. It works in a fresh context: pass paths, never your reasoning. Then
   `$PAPERFIG run round RUN --n 1 --lint RUN/build/r1/fig.lint.json --critic RUN/critic/r1.json --note "…"`.
2. When it reports `high` / `medium` issues: a faithfulness issue backed by a quote is a correction (fix the scene;
   a component the analysis lacks goes into `analysis.draft.json` with its quote, re-validated). A look issue is
   fixed unless the paper or the user's choice says otherwise. Build `RUN/build/r2`, open it, check each applied
   issue yourself, and `$PAPERFIG run round RUN --n 2 --lint RUN/build/r2/fig.lint.json --critic-of 1 --note
   "applied: i1, i2; open: i3 (why)"`. No second review unless the user asks.

## ⑧ Deliver → **confirmation point `delivery`**
1. `OUT` = the folder the user named; otherwise ask once (default: a `figures/<SLUG>/` folder next to the draft).
   **auto:** `RUN/deliver/`.
2. `$PAPERFIG contact --panel "Chosen render=RUN/concepts/<chosen>.png" --panel "Final=RUN/build/rN/fig.png"
   --out RUN/compare.png` (add the user's previous figure as the first panel when they gave one).
3. Write `RUN/report.md` with exactly these sections: `## Figure` (what it shows; the proposed modules and their
   names; the chosen render and what the rebuild corrected), `## Omitted` (each omitted fact, its reason and where
   the reader finds it), `## References` (title, venue, link, what was taken from each), `## Rounds` (lint counts,
   the review's scores and issues and how each was resolved), `## Open issues`, `## Placeholders` (schematic pictures
   still to replace — what, where — or "none"; dataset samples with url and licence), `## Caption draft` (one
   paragraph the author can adapt: what the figure shows, the codes a reader cannot infer, "schematic" for
   illustrative pictures; only names and numbers the method text states). End with how to edit: open `fig.drawio` in
   draw.io (boxes move with their lines; panels move with their contents).
4. `$PAPERFIG kb harvest RUN` (benchmark runners skip it); `$PAPERFIG run deliver RUN --out OUT`; then
   `$PAPERFIG run check RUN` must print `ok` (it re-runs the facts gate on the delivered scene).
5. Show `compare.png` and the open items. Options: *accept* / *revise*. A revision is one more build, recorded with
   `run round RUN --n N --lint … --by-user --note "<what the user asked>"`, then deliver again. Record the decision,
   then `$PAPERFIG run check RUN --final` must print `ok` before you call the figure done. **auto:** accept and record.

## The engine path
When there is no Codex image generation on this machine, when the user asks for the layout engine, or when a run
started on it is revised (`run.json` without `"path": "render"`), follow `references/engine-path.md` instead of
②–⑧ (`run init … --path engine`; it keeps the blueprint, plan, style samples and their checks).

## Rules that bind every run
- Faithfulness beats looks: nothing is drawn without provenance. A fact is left out only through the omitted list
  (reason + where the reader finds it), shown to the user — never silently to make a layout fit.
- The render is a draft by a model that does not know the method: its look is kept, its content is checked.
- Reader first: the figure delivers the takeaway at a glance; each paper gets its own composition.
- Never generate images that pose as results, samples or plots; schematic pictures stay marked until replaced.
- Reference PDFs and crops stay in `~/.cache/paper-figure/`; never copy them into deliverables or the skill.
- Paid services (paid Monid runs, keyed APIs) need the user's permission first; the Codex subscription and the free
  search and fetch suffice.
- Report what happened: if a check failed or a step was skipped, the report says so.

## Knowledge-base build (maintainers only)
When the user asks to build or extend the shipped knowledge base, read `references/build-kb.md`; its output must
pass `$PAPERFIG kb validate`.
