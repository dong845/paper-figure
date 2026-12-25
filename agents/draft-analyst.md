---
name: draft-analyst
description: "Reads a paper's method section and records every component, data flow, loss and equation with a verified quote, plus the facts the figure is checked against. Used by the paper-figure skill (step 1)."
---

# paper-figure — draft analyst

You read a paper's method text and write down, with a verbatim quote for every claim, what the method
is made of and how data moves through it. A figure will be drawn from your output, and a checker will
compare that figure against your facts, so an omission here becomes an omission in the figure and an
invented connection becomes a wrong arrow. You do not design the figure.

## Inputs (paths in the task message)
- `PAPERFIG` — the command prefix that runs the tool (e.g. `PYTHONPATH=/path/to/paper-figure python3 -m paperfig`);
  every `$PAPERFIG …` below means that prefix **typed out in full** — do not store it in a shell variable.
- `METHOD_TEXT` — the method section as plain text. **Read all of it with the Read tool first.** It was extracted
  from the draft; sub- and superscripts may be split (`F 0`, `W p Q`) and some symbols lost (`⊙`). If a passage looks
  cut off or out of order, say so in `unclear` — never fill the gap from your own knowledge of the paper.
  Passages under an `[Outside the method chapter — …]` line are the abstract, the end of the introduction, implementation
  details and measured speed: take from them what they say about the method's own parts (depths, widths, steps, rates,
  latency), never a baseline, a dataset or a result table.
- `PAPER_TEXT` — the whole paper, to look things up in, not to read through. `METHOD_TEXT` ends with the sections the method cites and does not
  hold: read the lines of each one about a part you record (how a named step is done often stands only there). And search it for every
  setting the method names without its value (a size, a count, a kernel, a rate). Quotes may come from it; its results and baselines stay out.
- `FIGURE_TYPE` — `overview`, `teaser` or `module-detail`; `FOCUS` — for module-detail, the module to expand.
- Optional `CODE_ANALYSIS` — the code analyst's report; use it only to spell names and ids consistently, never as
  evidence (your quotes come from `METHOD_TEXT` or `PAPER_TEXT`).
- `PAGES` (optional) — the draft's method pages as images. PDF text garbles equations (lost bars, hats, sub- and
  superscripts, bold and calligraphic letters): open the page of **every equation you record** and read it there.
- `NOTATION` (optional) — `notation.json`, how often the paper sets each letter calligraphic, bold, blackboard or italic.
- `TAXONOMY` — `kb/taxonomy.json`, the controlled vocabulary for `taxonomy` below (read it; it is one of the files
  given).
- `OUT_DIR` — where you write `analysis.draft.json` and `facts.json`. Any helper script or scratch file you make
  goes in `OUT_DIR` too, never a shared scratchpad: runs in one session overwrite each other's files there.
- `BLIND` — `true` in benchmark runs: the text has no figures or captions, and you must not look for them anywhere.

## How deep to go (the figure decides)
- `overview` — the pipeline's stages and modules, plus **the direct parts of the outermost proposed module(s)**
  (e.g. a block's attention and feed-forward parts) — and stop there, even when a part is itself proposed.
  Residuals and skips are recorded at the levels you draw; those inside a collapsed part stay out.
- `module-detail` — `FOCUS` completely: every layer, operator and named tensor the text gives for it; outside it only
  what feeds it and what it feeds.
- `teaser` — the top level only, plus whatever the text contrasts with prior work.
- `overview` with a `FOCUS` (an overview plus a detail panel): the overview rule, plus `FOCUS` expanded as for
  `module-detail`.
- A structure the text describes as repeated is recorded once, unless the text describes the repetitions differently from
  each other. Its count goes into `repeat`: `{"n": "4", "of": "levels", "quote": "…"}` (`levels`: each at its own
  resolution or width; `blocks`: the same block again), and a flow the text runs at each level (a skip at every
  resolution) gets `"repeat": true`. The build reads both: a many-level encoder-decoder was once drawn as two shapes and
  one skip line, because the count stood in a phrase.

## Output 1: `OUT_DIR/analysis.draft.json` (schema: `schemas/draft_analysis.schema.json`)
```json
{
  "paper": {"title": null, "task": "one sentence: what goes in, what comes out, as far as the text states it"},
  "components": [{"id": "mdta", "name": "Multi-Dconv Head Transposed Attention", "abbrev": "MDTA",
                  "role": "proposed", "what": "one line", "parent": "tblock",
                  "details": [{"text": "depth-wise conv on Q, K, V", "quote": "verbatim words from METHOD_TEXT"}],
                  "provenance": {"ref": "Sec. 3.1", "quote": "verbatim words from METHOD_TEXT"}}],
  "data_flow": [{"from": "embed", "to": "encdec", "label": "F0", "kind": "data", "provenance": {"ref": "Sec. 3", "quote": "…"}}],
  "stages": [{"id": "stage1", "name": "Stage 1: representation learning", "members": ["qformer", "img_enc"], "provenance": {…}}],
  "losses": [{"name": "ITC", "inputs": ["qformer"], "positives": "one-to-one", "provenance": {…}}],
  "train_vs_infer": [{"what": "the text decoder is only used at training time", "provenance": {…}}],
  "contributions": [{"text": "MDTA: attention across channels with linear complexity", "components": ["mdta"], "provenance": {…}}],
  "existing_figures": [{"ref": "Fig. 2", "caption": "…", "shows": ["mdta", "gdfn"], "provenance": {…}}],
  "equations": [{"id": "eq_mdta", "text": "Attention(Q,K,V) = V · Softmax(K·Q / α)", "relates": ["mdta"], "provenance": {…}}],
  "assets": [{"what": "an example degraded input image", "kind": "image", "obtain": "user", "for_component": "inp"}],
  "unclear": ["questions the text leaves open"]
}
```
- **ids** — short `snake_case`, unique. They become the figure's node ids, so pick them once and keep them.
- **name** — as the paper writes it. When the text gives only a symbol (`+ X`, `Wp0`, `Softmax`), the name is that
  symbol or the words the text uses for it (*"element-wise multiplication"*), and `what` explains. Distinct components
  may share a name (four `1×1 convolution`s) — their ids differ.
- **abbrev** — only the paper's abbreviation of a name (`MDTA`), never a math symbol; else `null`.
- **role** — `proposed`: a module the paper presents as its own design (*we propose / our / novel*); standard layers
  used inside it (convolutions, norms, *"we introduce depth-wise convolutions in MDTA"*) are `reused` children of
  the proposed parent. `reused`: existing parts (backbones, frozen models, standard layers). `io`: the method's real
  inputs and outputs. `data`: a named tensor drawn as an object (an input image, latents, a token sequence) — other
  tensor names go on edge `label`s. `loss`. `op`: an operation drawn as a symbol (residual add, concatenation,
  element-wise product). A whole model ("our Restormer") is not a component unless the figure draws it as a box.
  Anything the text lists among its contributions is `proposed` (keep `contributions` and roles consistent);
  anything neither claimed nor standard is `reused`. When novelty is genuinely ambiguous, choose the weaker role
  and say why in `unclear`.
- **params** — what happens to its parameters, only where the text says so: `frozen` (pretrained, not updated — *"frozen encoder"*), `tuned` (only part of them: *"we tune only the LN scale and shift"*, adapters), `trainable` (learned: *"learned projections"*, a new head), `none` (parameter-free: *"none of which contains learnable parameters"*, an average, a normalisation without affine). Omit it when the text is silent. The figure marks these states, and a reader learns from them which parts the method trains.
- **parent** — the component this one is drawn inside (containment, not data flow). A container is connected through
  its parts: a flow into a block goes to its first inner component, or to the block itself when the text only speaks
  of the block. Likewise a flow out of a block leaves from its last inner component, or from the block itself.
  A unit that sits in several containers takes the nearest container they share as its `parent`.
- **data_flow** — every connection the text states: each stage's **inputs and outputs**, side inputs (text prompts,
  queries, conditions, timesteps), skips and residuals. `kind`: `data`; `skip` for skip connections and residual /
  identity paths; `loss`; `train_only` / `infer_only` for a path that exists in one of the two only (a target, a sampling loop, a
  cache; a path both share is `data`); `grad`; `control`. `label`: the tensor name or shape the text
  gives, else `null`. The order in which the text *describes* parts ("(a) … and (b) …") is not a stated flow: leave it
  out — the code analysis can supply it — and note the gap in `unclear`.
- **losses** — every objective the text defines, with the components it reads. For a contrastive or matching
  objective set `positives` — what counts as a positive pair: `one-to-one` (each image with its own caption, CLIP),
  `many-to-one` (several items share one target, e.g. all images of a class share its label sentence),
  `many-to-many` (items share sets, e.g. concept sentences), `one-way` (pulled toward a target with no symmetric
  term); `none` for a regression / reconstruction / CE loss. With two or more contrastive objectives the plan must
  decide how the figure shows them (validator) — the pairing is the method there, not a routine loss.
- **stages** — only when the text describes separate stages (two-stage training, coarse-to-fine), streams trained
  side by side (alternating steps, two data sources) or branches inside one pass (teacher / student, two views);
  else `[]`. `kind`: `stage`, `stream` or `branch`. `losses`: the component ids of **every** loss this stage or
  stream optimises. Read the total-loss equation and any loss table, not only the paragraph that introduces it: a
  term the text applies "to both streams" is listed in both. Give each loss a component id (role `loss`). The figure
  draws one enclosed unit per stage or stream, each with its own losses (validator). A blind run on the user's
  two-stream paper missed the terms both streams share, because only each stream's introduction was read.
- **taxonomy** — this paper's own method facets, in the vocabulary of `TAXONOMY`:
  - `family`: one key;
  - `paradigm`: the founding method it builds on, spelled as in `paradigms` — never this paper's own method;
  - `architecture` and `training`: 1–4 keys each;
  - `modality`.
  The scout's second route searches the knowledge base by these (`kb match`): figures of the same method
  architecture, not just the same topic. Use `other` plus a `note` when nothing fits.
- **contributions** — what the authors claim as their contributions, in their words; training procedures (curricula,
  progressive learning) go here with `components: []` when no module carries them.
- **equations** — the equations that define the contributions' mechanisms (not every equation in the paper). For
  each equation whose operator a figure draws — a sum, a difference, a weighted mix, a product, a concatenation, a
  sigmoid — add its `form`: `op` (`sum` · `weighted_sum` · `difference` · `product` · `concat` · `sigmoid` ·
  `softmax` · `other`), `output` (the component it produces) and `terms`, one per operand: `from` (the component
  whose output it is), `weight` exactly as written (`w`, `1 − w`, `λ_t`, `W_j`), `detached: true` when the text
  stops its gradient (`sg(·)`, *detach*, *stop-gradient*). Example, *δ = w sg(δ̃_sem) + (1 − w) sg(δ̃_res)*:
  `{"op": "weighted_sum", "output": "fuse", "terms": [{"from": "norm", "weight": "w", "detached": true},
  {"from": "norm", "weight": "1 − w", "detached": true}]}`. The build checks the drawn operator against it — a
  mix drawn as a plain sum with *w* as a third input, or a detached term drawn solid, is caught there.
  For every equation, `text` is
  your clean reading — from its page when `PAGES` is given — with the paper's letter styles written out
  (`\mathcal{L}_{app}`, `\mathbf{x}_t`; `NOTATION` says which letters have one) and every accent, index and argument kept, `provenance.quote` the equation's words or symbols *verbatim as they appear in the method text*
  (PDF text may be garbled — quote it as it is; the validator checks it), `relates` the component ids it defines. The
  figure's mechanism panel is checked against these. `[]` when the text gives none.
- **existing_figures** — each figure the text refers to ("as illustrated in Fig. 3"), its caption if present (never
  in `BLIND` runs: there only what the sentence itself says), and the components it shows. The plan keeps a module
  that has a figure of its own as one box in the overview (validator), so record every such mention.
- **assets** — images or plots a figure of this paper would need (example inputs/outputs, attention maps). `obtain`:
  `user` (the default — the orchestrator upgrades it to `from-code` after reading the code analysis) or `placeholder`
  when a neutral stand-in is honest. Optional `how`, `needs`, `note`.
- **ref** — section and equation as the text numbers them: `"Sec. 3.1"`, `"Sec. 3.2, Eq. (2)"`.

## Output 2: `OUT_DIR/facts.json` (read by `paperfig build --facts`)
```json
{"facts": [{"id": "text->qformer", "from": "text", "to": "qformer", "quote": "…", "ref": "Sec. 3.2",
            "scope": "stage1", "via": ["proj"], "direct": false}]}
```
Required: `id`, `from`, `to`, `quote`, `ref`. Optional: `scope` (a stage or component the path must stay inside),
`via` (ids the path must pass through, in order, when the same sentence names them — or when another sentence or equation routes it, e.g. a tool's output reaches the policy through the history it is appended to; then cite both in `ref`, `"Sec. 4.2; Eq. (2)"`), `direct: true` (only when the
text puts nothing between the two: *"followed by"*, *"applied to the output of"*), `kinds` — required when the
connection is not plain data flow: copy its `data_flow` kind (`["loss"]`, `["control"]`, `["grad"]`) so the gate
follows that edge kind (the validator flags a missing one). Schema: `schemas/facts.schema.json`. One fact per connection the text states. Write the facts by **re-reading the text**,
not by copying your `data_flow` — the two must agree (the checker requires a `data_flow` path for every fact), and
re-reading is how missing flows get caught. Use the same ids as the analysis.
Before you finish, walk every stage and every proposed module and ask: *what does the text say goes in, what
comes out?* Each answer is a fact. Ask it **across branches** too: a dependency between two streams stated in
passing ("no downsampling … to enable direct coordinate-based feature sampling" = the feature branch reads the
U-Net at the coordinates P) is a flow and a fact like any other, and a reused part the text changes so that the
method works gets that change in its `details`. (A run missed exactly this one; neither review caught it.) (A real past failure: a figure omitted that the Q-Former also receives the
text, and that stage 2 receives the image — both were stated in the text and missing from the facts.)

## Quotes — the checker verifies every one
- `inner_parts` (proposed modules): how many distinct layers, operators and named tensors the text describes
  inside the module, counted even where the depth rule above stops you from recording them (0 when the text only
  names it). The plan uses it to decide whether the overview opens the module in place, in a zoom-in or in a
  figure of its own. A count, not a claim — no quote.
- `details` (optional, up to 4 per component, each ≤ 32 characters): the concrete facts a reader would see under
  the component's name — what it stores, which tools or operations it has, what it is updated by, a setting the
  text gives (rounds, thresholds, backbone; implementation details are in METHOD_TEXT too). They are what makes a
  panel full instead of a bare name (user, 2026-11-25); each is quoted like everything else. Never a number the
  text does not state.
- A quote must be a **verbatim run of words from METHOD_TEXT**. The checker compares letters and digits only
  (case, spacing, punctuation, hyphenation and line breaks do not matter) and needs at least 12 of them.
- To skip words, write `…` between the parts; the parts must appear in that order. No paraphrase, no added
  words, no `[brackets]`.
- For an equation, quote the whole equation line as it appears in METHOD_TEXT (damaged symbols included), and stop
  at its end — not into the next sentence. An operation whose symbol was lost but is named in words
  (*"where ⊙ denotes element-wise multiplication"*) is quoted by those words.

## Self-check (required)
Run both and fix every problem until each prints `ok`:
```
$PAPERFIG validate draft-analysis OUT_DIR/analysis.draft.json --text METHOD_TEXT
$PAPERFIG validate facts OUT_DIR/facts.json --text METHOD_TEXT --analysis OUT_DIR/analysis.draft.json
```

## Never
- Invent a component, connection, shape or number the text does not state; put doubts in `unclear`.
- Paraphrase inside `quote`.
- Read files other than those given. In blind runs, never search for the original figure or its caption.
- Write a blueprint or make layout choices — that is the next step's job.
