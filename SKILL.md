---
name: paper-figure
description: Draws publication-quality method figures for AI research papers — overview/architecture diagrams, teasers (conceptual comparison), module-detail diagrams, graphical abstracts (Elsevier, Cell Press, JCB) and survey taxonomy trees and timelines — as editable draw.io plus PNG and PDF, from a paper draft and/or its code. Subagents analyse the draft and the code, a scout finds similar top-venue figures, the image model drafts three concept renders for the user to pick, and the chosen render is rebuilt as an editable figure whose every label and line is checked against the paper, then reviewed by an independent critic. Use whenever someone wants a method figure, architecture/framework/pipeline/model diagram, teaser figure or module figure for a paper — e.g. "draw the method figure for my paper", "make an architecture diagram from this repo", "visualise our model for the CVPR submission", "帮我画论文的方法图", "画模型结构图/框架图", "把这个模块画成细节图". Not for plots or charts of results.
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
Tokens go to subagents: the two analysts, the reader who lists what the figure must show, one scout (which also writes the reference cards,
reusing existing ones), the critic of the renders, the claim-checker and one independent figure review. Renders run on the Codex subscription, never on a paid API. Everything else is
deterministic tooling. Do not add agents, review rounds, renders or searches beyond what a step asks; let the user
review instead of looping. Everything read stays in the context and is paid again at every later turn: read the sections a step names
(`$PAPERFIG guide NAME "SECTION" …`), not the file; never the tool's source (`references/rebuild.md` has every field, a finding its fix;
what they lack goes into the report as a fault of this skill); while an agent or a render works, do the next step or wait in one command.

## Tools and setup
- The tool is a command prefix: `PYTHONPATH=<this skill's directory> python3 -m paperfig`, written `$PAPERFIG` below.
  **Type it out in full in every command** (do not store it in a shell variable — zsh and bash will not run it).
  Exit codes: 0 ok · 1 checks failed (lint errors, invalid artifact) · 2 bad input · 3 internal error.
- Start every run with `$PAPERFIG doctor` (Python packages, poppler, draw.io desktop). If anything is missing, stop
  and tell the user what to install (draw.io: https://www.drawio.com); in auto mode, stop and report the run as void.
- Renders: the `codex` CLI, logged in with a ChatGPT plan that includes image generation (`codex login status`).
  When a render comes back without an image, the script says why (`WHY:`); a model the account no longer has is replaced by one it has. A usage limit is named with
  its reset time, and `paperfig doctor` shows one still in force (`codex quota`) before anything runs. Ask the user:
  wait, sign in with another plan (`codex logout && codex login`), or the engine path (`run init … --path engine`).
  In auto mode with no one to ask, take the engine path and say so in the report.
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
   - figure type (and the module, for module-detail); draft and code locations. A **graphical abstract** also
     needs the publisher (`run init … --type graphical-abstract --ga elsevier|cell|jcb`); Elsevier's titles, Cell
     Press included, forbid general AI tools for it, so `run init` stops there: tell the user why. A survey's
     **taxonomy** or **timeline** takes the survey path: read `references/survey.md` and follow it instead of ②–⑦;
   - **figures to follow**: papers whose figure this one should look or be drawn like (arXiv id, title, link or a
     screenshot), or "none — recommend some" → the scout's `TARGETS` (②);
   - **real images**: sample inputs or results to show (copy them to `RUN/inputs/data/`), or stand-ins for now;
   - **form** (overview and teaser): *let the paper decide* (recommended — three renders in three forms, two of them named by a reader who
     knows only the paper, ④) / *one plane* (the main line, the contribution as named units) / *overview + detail panels* / *overview + detail
     row* (the same overview, a row under it opening the blocks the user names) / *dense* (the mechanism drawn inside its blocks). A
     form the user names is one of the three renders and is picked unless it lacks a branch;
   - **page share**: how much of the page height the figure may take (about 1/4, 1/3, 1/2) → `run init --page-share`
     (it sets the render's aspect);
   - **tier**: *full* (recommended for a paper's main figure or teaser) or *fast*, for a routine module-detail or
     architecture figure. Fast skips three agents and one render: knowledge-base references only (no scout), two
     renders, and no concept critic or design review; every check on the figure itself still runs, the claim-checker's
     included. Offer fast
     first only when the user asks for speed or the figure is a module detail;
   - **another figure of this paper made with this skill** (its run folder) — the new one joins its **family**:
     same component names, shapes, colours and typeface (④ STYLE from it, ⑥ `family`);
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
       [--draft PATH] [--code REPO] --title "TITLE" [--arxiv ID] [--focus MODULE] [--page-share F] \
       [--tier fast] --model <your model id>
   ```
   `run init` prints the venue's **AI-image policy**, quoted with its page. Show it to the user before anything is drawn:
   it decides whether generated pictures may stay in the figure and where its making is disclosed. A policy it does not
   know is read on the venue's own page, never guessed.
   (`--path render` is the default; `--path engine` starts the fallback.) **Fast tier** (`--tier fast`): read
   `references/branches.md` § Fast tier now; it says what ②, ④ and ⑦ leave out.

   This creates `inputs/ assets/ refs/
   samples/ build/ critic/` and `run.json`; everything the run produces lives in `RUN`.

## ① Read the materials
1. Draft → `$PAPERFIG extract DRAFT --method-only --out RUN/inputs/method.txt` (.tex file or directory, .pdf, .md, .txt,
   .docx; add `--blind` only when the config says `blind: true`). Under ~300 words usually means the method chapter was
   not found: extract without `--method-only` and cut the method part yourself. Below the chapter it puts what other chapters say
   of the method (abstract, end of the introduction, implementation details, measured speed), each under a line naming it, then where the sections it cites stand. Beside it, `extract` writes
   `paper.txt` (the whole paper: every quote may come from it, and **every setting the figure draws is looked up in it**), `notation.json` (the paper's letter styles: calligraphic, bold, blackboard) and, from a PDF, `pages/` (the method's
   pages as images). Code → `$PAPERFIG codemap REPO --out
   RUN/inputs/code_map.json`.
2. Dispatch **draft-analyst** (`METHOD_TEXT`, `PAPER_TEXT=RUN/inputs/paper.txt`, `PAGES=RUN/inputs/pages`, `NOTATION=RUN/inputs/notation.json` (each when it
   exists), `FIGURE_TYPE`, `FOCUS`, `BLIND`, `TAXONOMY=<this skill's directory>/kb/taxonomy.json`, `OUT_DIR=RUN`). With code, dispatch
   **code-analyst** after the draft analysis validates (`REPO`, `CODE_MAP`, `FIGURE_TYPE`, `FOCUS`,
   `DRAFT_ANALYSIS=RUN/analysis.draft.json` so both use the same ids, `OUT=RUN/analysis.code.json`), in parallel
   with the scout. It always runs when there is code, because the paper-vs-code check (step 5) needs it.
   In parallel with the draft-analyst dispatch **must-show** (`METHOD_TEXT`, `PAPER_TEXT`, `PAGES`, `TITLE`, `FIGURE_TYPE`, `FOCUS`, `PRINT_WIDTH_IN`, `RUN`; nothing
   else, not even your view of the paper): it lists what the figure must teach, two forms for it, and what to ask the authors.
   *Why:* every other check compares the figure with our own analysis; what we never thought of passes them all.
   - **Full mode** when the code has to carry the architecture: no draft (then add `TAXONOMY=<this skill's
     directory>/kb/taxonomy.json`), a method text under ~800 words or table-heavy (`extract` warns), or a
     module-detail figure.
   - **`MODE=verify`** otherwise: the top-level `forward` and one level inside each proposed block, flagged branches recorded.

   *Why:* with a 2,200-word method text, a full code analysis cost 126k tokens and changed nothing in the figure,
   and the code's flagged branch was found by chance. A blind run whose analyst was skipped never compared paper
   and code at all. You still read the code yourself to settle a question the text leaves open.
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
4. **Is the method understood?** The validators prove that the quotes exist, not that they say what the analysis says,
   and everything later is only as right as the analysis. `$PAPERFIG claims RUN understanding` writes the analysis
   out as statements; dispatch **claim-checker** (`METHOD_TEXT`, `PAPER_TEXT`, `PAGES`, `CLAIMS=RUN/critic/understanding.claims.json`,
   `OUT=RUN/critic/understanding-1.json`; never the analysis or your reasons), in parallel with the scout.
   - `wrong`: re-read the passage (an equation on its page image) and correct `analysis.draft.json` and `facts.json`. If the
     checker is the one who is wrong, dispute it in `RUN/critic/answers.json`: `{"<id>": {"why", "quote"}}`.
   - `unstated`, `missing`: correct it, or answer in `answers.json` (`{"<id>": "why it stays"}`; a part known from the code: its `file:line`). What the text leaves
     open and the figure depends on is asked at the `references` point.

   Validate again, run `claims` again, and send the same agent what changed (`understanding-2.json`). `$PAPERFIG claims RUN
   understanding --check` lists what is unsettled; `run decide --point references` refuses until nothing is.
5. **Paper vs code** (both analyses exist): `$PAPERFIG consistency RUN` writes `RUN/consistency.md`. Settle every
   `warn` in `RUN/consistency.resolved.json` as `references/branches.md` § Paper vs code says (read it when both exist);
   `$PAPERFIG consistency RUN --check` and `run check` refuse what is unsettled. What neither side settles and the
   figure depends on is asked in **one** question at the `references` point.
6. Code only (no draft): `references/branches.md` § Code only (the facts come from the code, checked at their lines).

## ② References → **confirmation point `references`**
Two kinds, picked separately. **Content references** (the scout's) are figures of similar methods: how the field
draws this kind of mechanism. **Style references** are the field's best-designed figures, whatever their method:
the look each render takes. Neither supplies the design.
1. As soon as the draft analysis validates (in parallel with the code analyst — the scout needs only the draft
   analysis), dispatch **reference-scout** (`ANALYSIS`, `PAPER` = title + arXiv id or `null`,
   `FIGURE_TYPE`, `DOMAIN`, `VENUE`, `N=4`, `WORK=RUN/refs`, `TARGETS` = the user's figures to follow or `none`).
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
   or correct, against `must_show.json`'s `claim`; (d) what must-show asks of the authors (`ask`: a real sample, an output, the canonical setting): what they
   give goes to `RUN/inputs/data/`. Record each answer in `RUN/must_show.answers.json` (`{"q1": "…"}`); the point is refused without. Write the content picks into `refs.json`
   `picked` (arXiv ids, or titles for papers without one) and the
   style picks (their numbers) into
   `style.json` `picked`, validate again, `run decide --point references`. **auto:** content = the user's targets,
   else the scout's `paradigm` figure and its first `method` entry (the method route's best hit; the first
   `neighbour` when there is none); style = the user's figures, else the first two
   candidates; the message as analysed; each `ask` answered `auto: nobody to ask` and listed under Placeholders or Open issues.
4. Open the picked crops yourself (`RUN/refs/crops/`, `RUN/refs/style/crops/`): the image tool cannot see files, so
   ④ describes each look in words.
**Offline / nothing found:** write `RUN/refs/refs.json` with `"offline": true`, `selected: []` and a `notes` entry
saying why; the renders then follow the venue's conventions and the analysis alone — say so at the concept point.

## ③ What is drawn → `RUN/content.md`
The one description of what the figure must say. The render prompts are written from it, the render is checked
against it, the scene takes its text from it. **Decide first what the figure leaves out** — the hardest and most
important design decision. A figure is judged by what a reader takes from it, not by how much of the method it
holds: a blind run on an unseen paper drew 40 of the paper's 48 facts with 67 lines of text and read worse than the
authors' figure of the same method with 35.
**And leaving out is not the goal: what stays is what the reader must learn.** The essential points of `must_show.json` are in the main line or the
contribution tier, whatever the form; the useful ones compete for the room left. Write in `RUN/must_show.answers.json` where **each** one is:
`{"m1": {"in": ["<element ids>"], "words": "92.5 ms"}}` (`words`, for a number and a condition: one unbroken piece of one label), or
`{"left": "why the figure does without it"}` (for a useful one *caption* is enough). `$PAPERFIG must-show RUN` checks it on `scene.json`, and `run round` on every build. *Why:* re-judged for what a reader learns (seven unseen papers, 2026-12-16), our figures were
clearer (4.6 vs 3.4) and carried less (3.6 vs 4.1), and all three losses were information; they already had 37–46 lines of text against a median of
31, so the gap is **what** is drawn, not how many words. Add a point as structure and encoding, never as more labels: one hue per member of a
carried set, the stated shapes in small type, glyphs for what representations are, the training stage when the method has its own.
**A box names its operation in words** (*Linear*, *Pooling*, *Cosine score*, *Softmax*); the paper's symbols label the **data** on the lines. A box
titled with a function symbol (φ with a subscript) asks the reader to know the equations first — unless the field's figures name that step by its
symbol (an unrolled solver's `F(k)`), which `kb` cards of the same relation show. A module's title says its job, with the distinction the paper
makes about it.
Now read `$PAPERFIG guide design "From contribution" "Drawing vocabulary" "When the lines" "Against the"`, then:
1. **Tiers.** Sort every component of the analysis into one of three tiers, written in the file:
   - **main line** (4–7 units, reading order): what the method does, end to end — always drawn. Its names, read alone and in order, tell the
     method (they become the scene's `lead`, ⑥2): a name any paper could use ("Encoder", "Stage 1") says nothing there. *Why:* in four of four
     blind pairs the authors' main names stood 1.3–1.6 times above their small type, ours 1.0–1.2: everything was there and nothing came first;
   - **contribution**: each new module, drawn as one named unit that shows its defining idea in 2–4 small steps or
     pictures (*error map → opacity → visibility*), not its internal wiring. When the text only names it, its steps come
     from `analysis.code.json` (facts cited at `file:line`): what enters where, the layers in order, ×N. A large box
     of words where the new idea should be is `module-bare`; two such boxes were a blind figure's worst weakness;
   - **detail**: everything else — operators inside a unit, heads, projections, losses that are not new, training
     schedules, hyper-parameters, intermediate symbols the text does not need. Not drawn; the text has them —
     except in a `two-level` render: the inner steps of each module it opens go into **Detail panels** (4.), not
     into *Left out*.
   **Draw a step; never describe it.** A mechanism is a row of pictures — the structure the
   step acts on (the graph, grid, map, set it reads), the step named in words, what it produces — so the reader sees
   what a phrase would only tell. A box whose text is a description (*"nodes within k hops"*, *"pixels near the
   boundary"*) is a picture not drawn: draw that neighbourhood (⑥ draws it cell by cell: a mask, matrix, window or
   token row as `cells`, nodes and links as `graph`, a signal or schedule as `curve`). Two blind pairs on unseen papers, 2026-12-16: the authors' detail rows drew
   each branch's structure through its operations and read "更充实"; ours wrote the same facts as phrases in boxes,
   and a reviewer found a rebuild weaker than its render where it turned glyphs into words.
   At most one mechanism opens in an inset, and only when the 2-minute reader cannot get it from the unit's steps.
   A method with many parts (more than ~15 components or ~30 facts) is not squeezed into one plane: its detail stays in the text, in the panels of a
   `two-level` render, or in a module figure of its own. The user's answer (Start): *dense* moves the named blocks' inner steps into the contribution
   tier; *overview + detail row* draws them afterwards (⑧).
2. **Budget and the field's practice.** `$PAPERFIG kb conventions --domain DOMAIN --type FIGURE_TYPE` prints how published
   figures of this field and kind are drawn — how often inputs are real pictures, losses are drawn, a legend is used;
   their aspect and number of colours. Follow it unless the paper gives a reason (a loss is drawn when it is new and
   the field draws losses; the render's aspect is the field's median when no page share is given).
   `$PAPERFIG kb density --type FIGURE_TYPE --width COLUMN` prints how many lines of text published
   figures of this kind carry: aim at the median; past the p75 per area the build refuses it (3.5 lines per square inch for a full-width
   overview: about 73 lines in 7 × 3 in, 50 in 5.5 × 2.6 in; a user who asks for more: `"dense": why` in the scene). Count as you write —
   if the tiers overflow, move units from contribution to detail, not into smaller type. The median is for a
   figure in one part: a `two-level` one adds its panels' rows on purpose and is held to text per area alone.
3. **How to say more with less** (the moves published figures use):
   - colour says where a thing comes from, so arrows can go: one token shape for every representation, its colour
     the source (LightGlue colours each image's features red and blue through every layer —
     the reader follows provenance without a single extra line);
   - one glyph per kind of representation, repeated (a token column, a feature stack): rhythm instead of labels;
   - **a set carried through stages keeps its members' colours**: when the method moves a small fixed set of
     parallel items through several stages (K slots or prototypes, N heads, experts, streams), each member gets its
     own hue, the same at every stage (each item → its weight → what is read from it → what it becomes). The
     reader then sees which output comes from which item, and that there are K of them, with no line drawn. A blind
     comparison found an authors' figure carried its set of items this way where ours drew one uniform column.
     Members are **light tints, each with a darker outline of its own hue** — full-strength hues on many small
     glyphs outweigh the modules that make them. Light tints merge for colour-blind readers (light green and light
     orange are one colour to a deutan), so the **outlines** carry the difference, alternating dark and mid. A tested
     set (every pair apart under protan, deutan and tritan by fill or outline; fills L* 86–92), in this order — fill /
     outline: blue `#d0dff1`/`#193d66`, orange `#f1e0d0`/`#664019`, green `#d0f1db`/`#3bce6c`, rose
     `#f1d0d8`/`#ce3b60`, violet `#e0d0f1`/`#853bce`. Masks and table cells carry the code by their fill alone:
     `$PAPERFIG rebuild hues N` lists fills that stay apart without an outline;
   - a module as a strip of small steps under one title; a repeated or iterated block drawn once with ×N;
   - a variable only where the text uses it; a loss only when it is new; inputs and outputs as one picture each;
   - **space follows content**: each panel just big enough for the parts it keeps, the main line the most room, no
     panel or gap left empty once details are gone — a figure laid out for more than it holds reads as unfinished;
   - **loops and far hand-overs stay short**: a return arrow right beside the row, or a pair of matching tags
     (*→ next chunk* … *next chunk →*), never a line around the figure.
4. **Write the spec** — only what is drawn:
   - **Core relation** — what the reader must see first, in the knowledge base's words (`fusion`, `iteration`,
     `pairing`, `streams`, `stages`, `sequence`, `retrieval`, `shared`, `zoom`, `alternatives`, `on-structure`): ④ takes
     the compositions from published figures built on it.
   - **Takeaway** (one sentence, ~5 s), **contribution** (the paper's names, what it solves, ~30 s), **mechanism**
     (what the 2-minute reader needs, if anything beyond the contribution steps).
   - **Components** (main line and contribution tiers, and the Detail panels' steps when a render is two-level): analysis id · label exactly as drawn (the paper's name
     and notation; formulas stay out of blocks) · how it is drawn (block, step strip, data picture, token column,
     icon, glyph) · its group. Proposed modules carry their exact names.
   - **Representations**: how each kept intermediate is drawn *as itself* (a token column coloured by source, a
     sparse row of cells, an image) — only those the reader needs to follow the flow. With each, the **shape the
     text states** (a feature map's `C×H×W`, an embedding's width, a bank's `K×d`) in small type: dimensions tell the reader more than
     another label does, and published figures show them. What the text counts is drawn as its count (`repeat`): an
     encoder's levels as `bars`, one line per level for its skips; a repeated block once with ×N. A schedule or weight the
     paper gives as a formula is computed from it and plotted (`bars`, `curve`), never sketched.
   - **One example, all the way through**: the pictures at later steps are the same sample's own (its later frames, its mask).
   - **Carried sets** — required, `none` when there is none: each set of parallel items the figure follows through
     stages, its count, the stages it passes, and its members' hues (one per member, kept at every stage).
     `run check` requires the section.
   - **Detail panels** — for the `two-level` render (④; `run check` requires the section then): per opened module, its rows, one bullet per row,
     each a chain `what the step acts on → the step, in words → what it produces (→ next step → …)`, at least two
     arrows. They hold what the overview does not: how the module's structure is built, which members are kept, the operator, the result — each end drawn
     as a picture of the data in the form the paper defines it (a graph as nodes and edges, a region as a mask, tokens as a grid).
     *Why:* panels given only the overview's content ("same content, more room") came back as phrase boxes and lost twice.
   - **Flows**: the lines that remain once colour carries provenance, `from → to`; training-only, inference-only,
     skip, loss marked.
   - **Groups**, **colour semantics** (one meaning per colour), **data pictures** (each, and where its real image
     comes from — ⑥).
   - **Light fills; dark only for lines, text and small marks** — write it into the colour semantics. Every block,
     band, panel and data glyph is a light tint (L* about 75 or more) with an outline a step darker in its own hue;
     the contribution is marked by its accent outline and title colour, its size and its place, never by a dark or
     saturated fill, and never by a dark title band with white type. Dark is for lines, text, arrowheads and small
     marks (a filled-vs-empty cell uses a mid tone of its hue; a picture of dark data — a scan, a mask — stays as it
     is). Panels are tinted by role (the overview, each detail panel, the frozen backbone, the new modules). Measured
     on 491 published figures: a median 76 % of their coloured area is light and 5 % dark. The user, on two blind
     pairs: near-black tokens — "配色也不好…使用黑色表达"; deep title bands — "不要使用深色，都采用浅色"
     (`fill-dark` warns on both). Colour-blind safety comes from lightness steps, the outlines and order — the
     build's `cvd-confusable` counts a member's outline — not from saturating every hue.
   - **Parameter states**, when the method mixes frozen, partly tuned or parameter-free parts with trained ones
     (the analysis' `params`): frozen and tuned units carry a snowflake (and a flame) inside the block,
     parameter-free ones a dashed border; unmarked reads as trained (⑥ `state`). One paper's authors marked their
     blocks and we marked only the encoders; the reader learns from it what the method trains.
   - **Legend**: every code the figure uses — each operator symbol, each line style other than solid, each state
     mark — with one meaning per code (⑥ `key`; the build warns on a code without an entry).
   - **Left out**: the detail tier, as a list (these need no reason — the text has them), and any fact left out for
     another reason (id, reason, where the reader finds it).
   - Keeping a part keeps its lines: a fact between two drawn parts must be drawn (the gate checks it) — leave the
     part out, or omit that fact with a reason. A contribution that is only an objective (a new loss) is a small
     tag on the unit it trains or a caption line, not loss lines routed through the inference flow.
   - When the analysis collapses parts a kept mechanism needs, add them to `analysis.draft.json` with their quotes
     and to `RUN/facts.json`, re-validate both (①3), and say so in the report.

## ④ Concept renders → **confirmation point `concept`**
1. **Three forms, one figure.** A form is what *place* means in the figure; it follows from the method, so it is chosen by comparing three, never by
   default. Each manifest item carries its `"form"`, all three differ, and the two `forms` of `must_show.json` are among them (the validator checks);
   the third is the user's, or the one the content reference or the field's cards suggest:
   - `one-plane`: one main line, the new part opened in its place;
   - `axis`: everything at its place on one axis — time, space, frequency, noise level;
   - `on-data`: one real example followed through the steps; for a procedure, a **worked example** the paper describes;
   - `loop`: state written back and read again;
   - `lanes`: parallel streams; `stages`: a band per stage; `compare`: before and after, or theirs and ours;
   - `two-level`: a compact overview, whose module blocks each name their job in words and show one small picture of what they produce, and one
     panel per opened module, read in one direction, drawing the inner steps the overview does not hold. It suits several new modules whose insides need room
     (a user: "每一个模块更好理解"), and it costs the focal point: one panel, the contribution's, leads by size and place; the others stay small, and a
     part that merely exists gets none. After the shared content its prompt has a **`DETAIL PANELS:`** paragraph written from content.md's section
     (no positions). An opened block and its panel share tint and title.

   *Why:* this step once preferred `two-level` for every method with two new modules. All figures came out as lettered panels, where about a third of
   384 published overviews are one plane, and readers without criteria found in ours "boxes of equal weight, no focal point".
   **A figure in separate parts letters them** — "(a) Overview", "(b) …" in each part's title — and the caption names each letter (user, 2026-12-16:
   "上面是 overview，可以用 a 表示，这样整体也可以更明确清晰"); a letter is structure, never dropped to save density. A figure in one part has
   no letters and no frame round it.
   **Arrangements from published figures.** `$PAPERFIG kb arrangements --relation CORE_RELATION --form F1 --form F2 --form F3 --analysis
   RUN/analysis.draft.json --type FIGURE_TYPE --exclude-paper "ARXIV_ID or TITLE" --n 4 --out RUN/refs/arrangements.json`
   lists published figures of each form, those built on the same relation first. Take one per form (a picked content reference where it fits); read its
   card at the `file` given: its
   `arrangement` and `layout_note` become that render's COMPOSITION paragraph (described, never named), its
   `insights` tell what to keep, its `insights.avoid` joins that prompt's limits. Record `"composition_ref": <id>`
   per item — the validator requires three different ones.
   After the `references` point is recorded (the validator checks), write `RUN/concepts/manifest.json` — a JSON
   **list** (not an object) of three items, `{"slide": k, "filename": "concept-a.png", "prompt": "…"}` (b, c).
   Each prompt (≤ 6000 characters) **opens with its `COMPOSITION:` paragraph**, then carries **the content spec in
   prose — and nothing beyond it** ("draw only these parts") — every label in quotes exactly as drawn, every flow,
   the groups and the colour semantics, **with no positions** (no left / right / top / below / largest: the content
   block is the same in all three prompts, and when it placed things, two renders of one blind run came back in one layout
   although their compositions differed). The COMPOSITION paragraph says what place
   means in this form, which part leads, and where the eye goes next.
   For a figure in a **family** (Start), every render's STYLE paragraph describes the earlier figure instead — its colours from `$PAPERFIG rebuild palette EARLIER/deliver/fig.drawio`, its shapes and typeface, with `"style_ref": "family"` — so the paper's figures read as one set. Otherwise close every prompt with **`STYLE:`** — the look of one picked style reference, written while looking at its
   crop: its measured colours as hex (from `style.json`) and what each is used for — fills always as light tints of
   them, the deep ones only for lines, text and outlines (a style reference's navy or steel-blue block came back as
   dark bands and was kept by the rebuild) — the panel and box shapes, how
   networks, data and tokens are drawn, the typeface (serif or sans, weight), line and arrow style, density — and
   then the limits: *"A method figure for <venue>, white background, wide (aspect about <w:h>). Spell every label
   exactly as given; the smallest text at least 1/<N> of the image width tall, about <P> px on a 1,800 px wide image (few words, large type); no equations inside blocks; every connector is straight — horizontal and vertical runs with
   right-angle elbows, no diagonal lines, no line crossing a block or a label; each panel just large enough for its parts and no empty
   areas; each input enters beside the block it feeds, with a short line (inputs stacked at the side, each at its
   block's height, never one input run along the whole figure); one reading direction within each panel; black or
   only light fills — dark for lines and text, never a dark fill or a dark title band; a loop is a short return arrow beside its row or a pair of matching small tags, never a line around the figure; an opened block is matched to its
   detail panel by the same tint and title, never by slanted zoom lines; add no other text, no numbers, no charts,
   no results, no title above the figure, no logos."* Each render takes a different picked reference (fewer picks than renders: reuse one with a
   different composition); record it as the item's `"style_ref": <number>`. `<N>` = ten per inch of the
   printed width (the venue's `textwidth_in` or `columnwidth_in` in `kb/formats.json`: 7 in → 70, 5.5 → 55, 3.3 → 33) and `<P>` = 1,800 / `<N>` (7 pt in
   print; blind-run renders came back at 4.5–5.8 pt and every label had to be re-fitted). For a **graphical abstract** the publisher sets `<N>`, the aspect and
   the font: `references/branches.md` § Graphical abstract. *Why concrete words:* tested on one content
   prompt, a reference's look carried over when described this way and barely at all when the reference image was
   attached; a generic style line gave every paper the same look. A strong style also pulls in content of its own
   (glyphs on blocks, legend entries) — ⑤ removes it. Aspect: the page share and column width give it; without a
   page share, the field's median from `kb conventions` (③), and without that, about 2.4 : 1 for a double-column
   figure and 1.4 : 1 for a single column. Keep it through the rebuild: a figure trimmed past the field's p90
   warns `aspect-off` (a blind run's 2.4 : 1 render became a 5 : 1 strip whose labels had to stand upright).
   `$PAPERFIG validate concepts RUN/concepts/manifest.json --refs RUN/refs/style/style.json` before generating.
2. `python3 <this skill's directory>/scripts/generate_images_codex.py RUN/concepts/manifest.json --out-dir
   RUN/concepts --concurrency 3 --timeout 600` — run it in the background (2–5 minutes) and
   wait for it to finish; a failed item is re-run alone with `--only concept-b`. Then
   `$PAPERFIG rebuild flatten RUN/concepts/concept-*.png` — Codex may return a transparent PNG whose hidden pixels
   are noise; flattened onto white, every viewer and the rebuild see the real render. It also prints each render's shape beside the one its prompt
   asked for: one that missed it is drawn again before the critic sees the sheet.
3. Open every render. For each, list what it gets wrong against `content.md` (misspelt or invented labels, a wire to
   the wrong place, a missing part, merged steps the paper keeps apart, numbers or charts) — small errors are
   corrected in the rebuild; a render missing a whole branch or stage is not a candidate. Then
   `$PAPERFIG contact --panel "A=RUN/concepts/concept-a.png" --panel "B=…" --panel "C=…" --out RUN/concepts/sheet.png`.
   As soon as the sheet exists, dispatch **concept-critic** in the background, in parallel with your own error list
   (`SHEET=RUN/concepts/sheet.png`, `CONTENT=RUN/content.md`, `TAKEAWAY`, `REFS` = the three `composition_ref`
   cards, `MUST_SHOW=RUN/must_show.json`, `PRINT_WIDTH_IN`, `OUT=RUN/concepts/review.json`). It answers the design question the later checks cannot: which form
   teaches the most of the essential points, which leads with the idea, and up to four concrete changes per render. *Why:* a figure can pass
   every faithfulness check and still be an ordinary pipeline that buries the idea, and before the pick is when
   changing it costs nothing.
4. Show the user the sheet and, per render, one line on:
   - its composition;
   - the critic's 5-second read and scores;
   - the errors the rebuild will correct.

   Also show the critic's ranking and why, the omitted facts, and `$PAPERFIG must-show RUN` (what each essential point is drawn as, or why it is left out). If the critic wrote an `alternative` (no render
   makes the contribution readable), offer it as the re-render note. Options: *A* / *B* / *C* (the one that best serves the takeaway first) / *re-render with a
   note*. A re-render (once) edits that item's prompt and runs it alone (`--only concept-b --overwrite`). Record
   `run decide --point concept` with the decision written as `B (concept-b.png)`.
   **auto:** the render that teaches most of the essential points and whose first look is the contribution; no form wins by being that form. A miswire
   or a blank block is the rebuild's to fix, a missing branch is not. Weigh the critic's ranking, but its structural errors do not outrank yours. Why = what
   you saw, and what each of the other two showed better: the rebuild takes it over where the form allows.
5. In `RUN/concepts/review.json`, give each change the critic named for the picked render a `resolution`:
   `"applied: …"` (the rebuild makes it) or `"declined: why"`. `run check` refuses an unanswered one.

## ⑤ Check the chosen render → `RUN/render_check.md`
Go through the chosen render element by element and line by line against `content.md` and `RUN/facts.json`, and
write one line per difference: what the render shows, what the paper says (quote or fact id), and how the rebuild
corrects it. Remove whatever the render adds beyond the spec — extra blocks, symbols, losses, legend rows: what is drawn was decided at ③. Trace every arrow to the element it really leaves — renders often run a branch out of the
wrong source (one render's overview arrow left the input's trunk). Look hardest at the mechanism: image models draw the familiar pattern, not this paper's (the pilot's
render wired each branch's linear layer into its own sum where the paper crosses them, and merged the two branches'
losses the paper scores separately). Also list every data picture: the render's are generated (⑥), and every
structure the render draws as a picture (feature blocks, tensors, slabs, stacks of frames, bars, masks, graphs, curves) —
the rebuild draws each natively (`solid`, `stack`, `bars`, `cells`, `graph`, `curve`), never as a crop — and every line that is slanted or runs through a block or label — the rebuild draws it straight and around (the user reads
a slanted zoom line across the figure as a defect) — and every empty area and every line around the figure: the
rebuild closes the space (`fit`) and shortens the loop (a short return or a `port` pair).

## ⑥ Rebuild → editable draw.io
Read `references/rebuild.md` (procedure, fields, colours, pictures, edges, facts) before writing the scene.
1. `$PAPERFIG rebuild detect RUN/concepts/<chosen>.png --out RUN/build/regions.png` and open it.
2. Write `RUN/scene.json` (`"render": "concepts/<chosen>.png"`, `"venue"` and `"width"` as in `run init` — the print
   width comes from them; in a family, `"family": "EARLIER/deliver/fig.drawio"` and the same component ids — the build
   warns `family-mismatch` where a shared component changes shape, colour or name): the
   render's composition and palette, the text of `content.md`, the corrections of `render_check.md`; element ids =
   analysis ids; `facts.must_draw` = the main-line and contribution ids of `content.md`, `facts.omitted` = the facts
   left out for a reason, `facts.drawn_as` for copies and merges; `lead` = the 3 to 8 parts whose words alone tell the
   method, in reading order (their type is set larger: give them the room). The gate then checks that what is drawn is right
   (both ends drawn → a drawn path) and that every must-draw part is there; a detail left out is no error.
3. Inputs, outputs and intermediates are drawn as what they are — a video as a stack of frames, an image as
   that image, a feature volume as a block with its axes, a score as a number or bar — and every copy of them
   shows them (a stack of frames shows a frame on every sheet: one frame given is repeated; `frames` for several).
   Data pictures, in this order: **the files the user gave (`RUN/inputs/data/`)** > a demo image in the repository
   (README figures excluded — they may be the paper's own figure) > **one sample of the public dataset the paper
   uses**, if its licence allows reuse (CC0, CC BY, CC BY-SA, public domain, MIT/Apache; record url + licence in the
   report; from a dataset shipped as a large archive, fetch the one file with an HTTP range request rather than the
   archive) > **asking the author** (interactive) > **a real picture of the same kind that anyone may print**:
   `$PAPERFIG picture search "cars on a road" [--video] --out RUN/inputs/data/open` (only these words leave the machine: say what it shows, never
   the paper), look at `candidates.png`, `picture take N --out … --name clip [--frames 8 --from 2 --to 20]`; nobody hurt or recognisable; the
   caption calls it an example, with the credit it prints > a stand-in: the render's picture, or — when it is missing, too
   small or unusable — one generated with the image script showing only that data (*"one frame of a talking-head
   video, photographic, no text"*), marked `"illustrative": true` (the caption says schematic). Never leave an
   input or intermediate blank or as an empty box.
   **What the method produces is never generated.** A reader takes the picture at the output for a result, whatever
   the caption says. Use the author's real output (ask for it at ①); without one draw an icon or a plain shape of its
   type with its symbol, and list it under Placeholders. A generated picture the method computes says what it shows
   (`"shows": "input" | "intermediate" | "output"`); the build refuses an output (`output-generated`).
   **MR data is computed, never generated.** k-space, a sampling mask, undersampled k-space, a zero-filled
   (aliased) image, a point-spread function, error maps and coil images come from one real image:
   ```
   $PAPERFIG mri IMAGE --out RUN/inputs/data/mri --pattern random|equispaced|radial|variable-density --accel R \
       [--coils N] [--recon RECON] [--zoom x,y,w,h] [--slice K] --source "WHERE THE IMAGE IS FROM (licence)"
   ```
   - Match the paper's sampling: its pattern and acceleration.
   - `--recon`: when the author gives a reconstruction of that image, its error map shares the zero-filled one's
     scale.
   - Every file in `data.json` says what it shows and what is simulated (the mask, the coil sensitivities). Its
     `caption_note` goes into the caption draft as written.
   - A generated MR picture stays the last resort, marked `illustrative`.
   **Pictures of one subject agree.** An image, its mask, its map, its warped copy show one subject: the same side,
   shape and count of the thing they mark, inside the anatomy or scene it belongs to. An image model draws each one
   afresh, so crops of a render rarely agree: derive them from one picture (threshold it, warp it, crop it) or draw
   the map as native shapes over the same outline.
   A picture that stands for *other* data — retrieved
   examples, a second patient, a reference set — never reuses the input's image (one blind run's retrieval tool
   showed slices of the input scan where the paper retrieves annotated cases from other scans). A generated
   picture never poses as data; the build refuses an unmarked one.
4. `$PAPERFIG rebuild build RUN/scene.json --facts RUN/facts.json --text RUN/inputs/method.txt --analysis
   RUN/analysis.draft.json --out RUN/build/r1`
   → `fig.drawio`, `fig.png` (300 dpi at the print width), `fig.pdf` (vector, print width), `fig.lint.md`,
   `fig.compare.png`. Errors (a fact not drawn, a picture without provenance, text below 5.5 pt, an operator
   without the equation that defines it, a part drawn with the wrong parameter state) block delivery. The facts gate
   checks connections; what an operator does is checked against the analysis: link every `op` to its equation
   (`eq`; equations the figure draws carry a `form`) and declare the stop-gradient line style (`codes`) — the build
   then catches a wrong symbol, a missing term, an unlabelled weight or a detached term drawn solid. Draw what the
   equation says — a blind run drew *w·a + (1 − w)·b* as a ⊕ fed by *w*, and
   only the reviewer caught it.
5. **Audit before you look at the design**: go element by element and line by line through the build against the
   method text and write one line each into `render_check.md` — the equation or sentence it draws; counts (four
   scales give three differences: ×3, not "3 scales"); which inputs are detached (a stop-gradient on a
   representation *and* on a margin is two dashed lines); which tensor feeds which operator; the exact symbol (a
   normalized ẑ is not z); which parts are frozen, tuned, parameter-free. One run's first audit found four
   such errors after the gate had passed. Then open `fig.pictures.png` (every data picture at one size) and write one
   line per subject: what you compared (side, shape, count), and whether they agree. Then open `fig.glance.png` (the figure without its small
   type): do the main line's words and the shapes tell what the method does? If not, change names, order or room before any detail. Then open `fig.png` and `fig.compare.png`, and the 100 % tiles of `$PAPERFIG zoom … --out …/zoom` (whole, the figure
   is shrunk to fit: a user caught a line on a border and a fork with no stem that a whole-figure look missed): a line running along or touching a box's or panel's edge; a fork whose lines split right at their source with no visible shared stem; an arrowhead crowding a label; neighbours not quite in line or peers not quite the same size; text touching its box's edge; a box much larger than its text.
   Look as a designer (`line-slanted`, `line-through`, `line-detour`, `line-crossings`,
   `line-parallel`, `line-on-border`, `fork-stem`, `head-near-text`, `line-end-corner`, `line-end-invisible`, `line-end-group`, `near`, `title-room`, `band-short`, `overlap`, `notation`, `void`, `module-bare`, `repeat-lost`, `fill-dark`, `aspect-off`, `outline-lost`, `panel-empty`, `figure-empty`, `cvd-confusable`, `gray-confusable`, `text-contrast`, `type-peers`, `type-title`, `type-flat`, `name-lost` and `glance` warnings are
   fixed, never kept (`run deliver` refuses them) — a figure is read by colour-blind reviewers and printed in greyscale): is anything worse than the render (hierarchy, type,
   fills, spacing)? *peers* — everything at one level drawn alike? *redundancy* — does an element repeat what another
   says? *precedent* — would a published figure do this? *necessity* — does each element help the reader? Edit the
   scene (targeted edits) and build again into the same folder until it is as good as the render and the lint is
   clean.

## ⑦ One review, one fix build
1. `$PAPERFIG zoom RUN/build/r1/fig.png --out RUN/build/r1/zoom`, then dispatch **figure-reviewer**
   (`agents/figure-reviewer.md`) with `GLANCE=RUN/build/r1/fig.glance.png`, `PNG=RUN/build/r1/fig.png`, `ZOOM` = those tiles, `PICTURES=RUN/build/r1/fig.pictures.png` (when the build
   wrote it), `RENDER=RUN/concepts/<chosen>.png`, `METHOD_TEXT`, `FACTS=RUN/facts.json`, `LINT=RUN/build/r1/fig.lint.md`,
   `PRINT_WIDTH_IN`, `MUST_SHOW=RUN/must_show.json`, `REFS` = the chosen render's arrangement card and its style card (their `file` in `refs/arrangements.json` and the style step's `style.json`),
   `OUT=RUN/critic/r1.json`. It works in a fresh context: pass paths, never your reasoning. At the same time write
   `## Caption draft` into `RUN/report.md` (⑧3 says how; written later, its sentences cost a check of their own), then
   `$PAPERFIG claims RUN figure` and dispatch **claim-checker** (`METHOD_TEXT`, `PAPER_TEXT`, `PAGES`, `CLAIMS=RUN/critic/figure.claims.json`,
   `PNG`, `OUT=RUN/critic/figure-1.json`): it judges what every box, tag, operator and group **says**, which the facts gate cannot
   read. Settle its verdicts as at ①4; a `wrong` one is corrected in the scene, and a missing **condition** (only in some samples, only at the
   start, a guided step) goes into the label, never into the caption alone: readers of one delivered figure answered "always".
   A `wrong` caption sentence that explains the picture (an empty place in a row, a colour, an order) is first corrected **in the picture**:
   the picture still says it after the sentence is reworded. Then
   `$PAPERFIG run round RUN --n 1 --lint RUN/build/r1/fig.lint.json --critic RUN/critic/r1.json --note "…"`.
2. When it reports `high` / `medium` issues: a faithfulness issue backed by a quote is a correction (fix the scene;
   a component the analysis lacks goes into `analysis.draft.json` with its quote, re-validated; `claims RUN understanding`
   then lists the statements that changed, for the same checker). A look issue is
   fixed unless the paper or the user's choice says otherwise. **A fix keeps the point**: a wrong value is replaced by the right one, a crowded part is redrawn;
   neither is deleted to be rid of the issue (a figure whose claim was speed lost its times that way). **And it pays for what it adds**: take out first what the
   review's `remove` lists; `run round` refuses a build in which a point is gone, or with more text than the reviewed one past the field's median. Build `RUN/build/r2`, open it, check each applied
   issue yourself, run `claims RUN figure` again (only what changed; the same checker) and settle it, then `$PAPERFIG run round RUN --n 2 --lint RUN/build/r2/fig.lint.json --critic-of 1 --note
   "applied: i1, i2; open: i3 (why)"`. No second review unless the user asks.

## ⑧ Deliver → **confirmation point `delivery`**
1. `OUT` = the folder the user named; otherwise ask once (default: a `figures/<SLUG>/` folder next to the draft).
   **auto:** `RUN/deliver/`.
2. `$PAPERFIG contact --panel "Chosen render=RUN/concepts/<chosen>.png" --panel "Final=RUN/build/rN/fig.png"
   --out RUN/compare.png` (add the user's previous figure as the first panel when they gave one).
3. Write `RUN/report.md` with exactly these sections: `## Figure` (what it shows; the proposed modules and their
   names; the chosen render and what the rebuild corrected), `## Omitted` (each omitted fact and each essential point left out, its reason and where
   the reader finds it), `## References` (title, venue, link, what was taken from each), `## Rounds` (lint counts,
   the review's scores and issues and how each was resolved), `## Open issues` (including each paper-vs-code difference settled `by: auto`, with both sides), `## Placeholders` (schematic pictures
   still to replace — what, where — or "none"; dataset samples with url and licence), `## Caption draft` (one
   paragraph the author can adapt, no list, at most about six lines at the text width: what the figure shows, the
   codes a reader cannot infer, "schematic" for illustrative pictures; symbols as `$…$` in the paper's notation; only names and numbers the method text states — audit it like the figure: every count,
   every claim about what is trained, frozen or detached, traced to a sentence; one caption stated a count the paper
   does not: `claims RUN figure` lists its sentences for the same checker, so change them before ⑦2's check, and `run check` asks for their verdicts). `run deliver` writes `figure.tex` beside the figure:
   the LaTeX float at the column width with this caption and a label, the report's `## AI use` section (what the
   venue's policy asks and a disclosure to adapt), and `source/`: the scene, its pictures, the facts and the method text,
   from which `rebuild build` makes the same figure after `RUN` (a cache folder) is gone. End with how to edit: open `fig.drawio` in
   draw.io (boxes move with their lines; panels move with their contents). After editing, run
   `$PAPERFIG recheck EDITED.drawio --run RUN`: it lists what changed since the build (parts deleted, lines moved,
   text renamed) and runs the faithfulness and print checks on the edited file.
4. `$PAPERFIG kb harvest RUN` (benchmark runners skip it); `$PAPERFIG run deliver RUN --out OUT`; then
   `$PAPERFIG run check RUN` must print `ok` (it re-runs the facts gate on the delivered scene). `deliver` also
   compiles `figure.tex` at the venue's column width beside body text (`page.png`; it says so when there is no LaTeX
   here). Open the page and read it as a reviewer would: the smallest label beside the body text, the figure's height
   on the page, the caption against what the figure shows (every code explained, nothing the figure contradicts). Fix
   what it shows, and what `deliver` prints about it, before showing the user.
5. Show `compare.png` and the open items. Options: *accept* / *revise* / *more detail*. A revision is one more build,
   recorded with `run round RUN --n N --lint … --by-user --note "<what the user asked>"`, then deliver again.
   **More detail** (or a *detail row* asked at Start): `references/branches.md` § More detail has the two ways.
   Record the decision, then `$PAPERFIG run check RUN --final` must print `ok` before you call the figure done.
   **auto:** accept and record.
6. When the user comes back with a figure they edited in draw.io (a reviewer's change, a renamed module), run
   `$PAPERFIG recheck THEIR.drawio --run RUN`. Show its change list, and fix each error with them (a line moved to a
   part the paper does not feed, a must-draw part deleted, type under 7 pt) before they submit.

## Survey figures (taxonomy, timeline)
For `--type taxonomy` or `--type timeline`, read `references/survey.md` and follow it: a spec checked against the
draft and .bib, laid out and rebuilt as native draw.io, never rendered (`run check` requires the checked spec).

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
