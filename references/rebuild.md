# Rebuilding a concept render as editable draw.io (`paperfig rebuild`)

Read this before writing `RUN/scene.json` (SKILL.md ⑥). The render carries the composition and the look; the scene
carries the truth. Every coordinate is in **render pixels**; the builder snaps, samples colours, crops pictures and
writes native draw.io (header-band panels as containers with their children inside, boxes, op circles, text,
connectors attached to their ends — a box dragged in draw.io keeps its lines). `$PAPERFIG guide scene` prints
every field; a worked scene: `examples/ifp-inr.scene.json` in the skill's directory (I-FP-INR, two lanes,
two insets). `"venue"` + `"width"` (double / single, as in `run init`) set the print width; `print_width_in`
overrides them.

## Procedure
1. `$PAPERFIG rebuild detect RUN/concepts/<chosen>.png --out RUN/build/regions.png` — open the PNG: every box the
   render draws with a stroke or a fill change is numbered, pixel-exact (`regions.json` beside it). Panels pierced by
   other boxes, textured pictures and free text are not found — estimate those boxes by eye; panel, lane, box and
   chip estimates snap to the drawn edges within 12 px (`"snap": false` for a box you moved on purpose).
2. Write the scene top-down: panels → lanes and cards → boxes → pictures → text → edges → `facts`. A part without words that takes or gives
   something (a glyph, a card, a matrix) says what it is meant as: `"called": "the attention mask"` — not drawn; without it `claims` names the part by
   the nearest text, and the checker judges a statement nobody made.
3. `$PAPERFIG rebuild build RUN/scene.json --facts RUN/facts.json --text RUN/inputs/method.txt --analysis RUN/analysis.draft.json --out RUN/build/rN`.
   Exit 1 = an error in `fig.lint.md` (fix it); the JSON printed names the smallest text.
4. Open `fig.png` **and** `fig.compare.png` (render / rebuild / difference). The difference panel shows geometry drift
   as doubled outlines; anything that looks worse than the render is a bug in the scene, not a style choice.
   Change the scene with targeted edits, never a full rewrite. Three or four builds is normal; past that, question the
   concept (is the render's arrangement wrong for this method?) instead of nudging boxes.

## Elements
- **ids are the analysis' component ids** wherever an element draws a component (`mlp_p`, `cg_dc`, `skip_concat_f`).
  The facts gate reads the scene as a graph — every fact `from -> to` must be a path of drawn lines between them.
  The reverse holds too (`edge-unstated`, an error here; the engine path's blueprint check only warns): every line drawn between two analysed parts, directly or
  through operators, junctions and port pairs, must be a flow the analyses or facts state. The stated path may skip
  parts the figure leaves out, but never a part it draws. A line that is right but unstated (a loop arrow "× N")
  takes `grounds` {ref, quote} from the method text, or the flow goes into the analysis with its quote.
  Labels and decorations take any other id.
- **`panel`**: `box`, `band` (header height measured on the render), `text` (title), `indent`, `dashed` (a dashed
  frame; boxes take it too), `positions: "data"` (where its parts sit encodes a value, as a timeline's year does,
  so its gaps are not empty space). The body tint is
  sampled from the panel's margin, the band from the band. **`lane`**: a tinted band inside a panel (margin-sampled).
  **`box` / `chip`**: `region` or `box`, `text`, `role` (title / label / small), `size`, `bold`, `align`, `valign`,
  `indent` (room for an icon), `radius`, `vertical: true` (the label runs upward — for tall narrow bars, where a
  horizontal label would print below the floor). A box with children is a container (its tint from its margin).
  `shape: "ellipse"` draws a circle or ellipse (a step number, a badge: draw.io caps a box's corner radius, so
  `radius` never makes one). `shape: "trapezoid"` with `taper` keeps the render's encoder and decoder shapes; lines attach on the facing side.
  `in`: the left edge is full height, the right edge shorter (an encoder in a left-to-right flow); `out`: the
  reverse (a decoder); `down`: the top edge is full width, the bottom narrower (an encoder in a top-down flow);
  `up`: the bottom edge full width, the top narrower. `stroke_width` (px, default 1.4) on a box, chip, panel or
  op — give the render's weight where its outlines are strong (a toolkit frame, the policy block).
  A panel's header colour is sampled from its band; `band_fill` sets it (a light tint: a dark band warns
  `fill-dark`). `subtitle` (`<br>` breaks a long one) puts a second, lighter line
  under the title in the band (`subtitle_size`, default the small size); the build warns `band-short` when the band
  cannot hold both — raise `band`, never write `<br><small>` into the title. **Moved an element** (a panel, box or
  block placed elsewhere than the render drew it)? Give `sample_at`: its box in the render — colours are sampled
  where it is drawn there, not at its new place (a moved panel sampled white background and lost its band). **`"fit": true`** on a panel, lane or
  container makes its box its parts' extent plus `pad` (default 16 px) and the header band — the render sized its
  panels before the level dropped details, so they hold empty space; colours are still sampled where the panel sits
  in the render. After fitting, move neighbours to close the gap the panel leaves (`figure-empty` names it).
  **`port`**: one end of a connection drawn as a small light tag instead of a line across the figure; `joins` names
  its twin (*→ next chunk* on the output, *next chunk →* at the start). The facts gate follows the pair as one
  connection; a port without its twin fails (`port-unpaired`). Both tags carry **the same name**
  (`port-mismatch`: a blind run tagged one end "→ UDCP" and the other "I_in →", and the user asked what the tag
  was), and the legend explains the tag (`legend-missing`). `$PAPERFIG rebuild tag RUN/scene.json LINE --name "Video"` makes the pair out of
  a line (its id in the lint report) in the nearest free places, or says what stands in them and by how many px.
  **`op`**: a circle with `symbol` (`+`, `C`, `×`) and **`eq`** — the id of the analysis equation it draws. An
  operation named in words (SKILL ③) that draws an equation stays an `op` with a word `text` beside it: a `box`
  titled "Weighted sum" skips the form check below. When
  that equation has a `form` (`--analysis`), the build checks the operator against it: the symbol fits the
  operation (`op-form`), every term has a line into it, each weighted term's line carries its weight (an edge
  `label` written as a factor, `× ω`, by the operator end, or a `text` beside the line or on the bundle — `w` is
  not `1 − w`; a bare `ω` on a line reads as the data it carries — or the term passes a `×` op of its own that the
  labelled weight enters), and a detached term is drawn in the
  scene's stop-gradient style — declare it once: `"codes": {"stop_gradient": "dash"}` — and only detached
  terms are. Without an analysis equation, `grounds: {ref, quote}` quotes the equation (the build fails without
  one or the other). Draw what the equation says: which inputs it adds,
  concatenates or multiplies, and what weights them (*w·a + (1 − w)·b* is a mix whose two inputs carry *w* and
  *1 − w* on their lines, not a ⊕ with *w* as a third input). A minus between two pictures of a difference is an
  `op` too (symbol `−`, grounded in its equation). **`state`** on a box or chip: `frozen` /
  `tuned` / `trainable` / `none` — its parameters, from the analysis' `params`. Unmarked reads as trained (the
  field's convention), so `frozen` draws a snowflake, `tuned` a snowflake and a flame (frozen weights, some tuned),
  natively inside the block (above the label when the box is tall enough, else left of it; the label keeps
  clear), and `none` a dashed border — a parameter-free part left unmarked would read as trained. With
  `--analysis`, a frozen, tuned or parameter-free part left unmarked warns once the drawn parts mix trained and
  untrained ones; a mark the analysis contradicts is an error.
- **The legend explains every code the figure uses** (user, 2026-12-12: "the ⊖ and Σ belong in the legend, not
  only the snowflake"): each operator symbol, each line style other than solid (dashed = stop-gradient, …), each
  state mark. An entry is an element of kind **`key`** — `state` (its icon, or a dashed box for `none`),
  `symbol` (an op circle), `line` (a short line in that style) or `port: true` (a hand-over tag: "continues at the
  tag of the same name") — beside a `text` with the word; the build
  warns `legend-missing` for each code without one. One meaning per code: a style that means two things (dashed
  for an input and for a skip) cannot be explained by one entry — give one of them another style. Space the
  entries by their measured words (`paperfig.measure.measure`), not by guess.
- **Structures are drawn, never cut from the render** (user, 2026-12-12: pasted feature blocks did
  not line up, and every component must be editable, down to each small cell). **`solid`**: a block, tensor,
  feature volume, slab or bar, drawn as a group of cells — one per front, top and side grid cell, each
  selectable and recolourable — `depth` (px the top and side recede; 0 = a flat bar), `grid` [columns, rows,
  layers], `grid_alpha` (low = a smoothed volume), `marks` (fraction of front cells shaded: a sparse response, or the share of noise in a tile; `mark_fill` = their colour),
  `fill` / `stroke`. **`stack`**: `n` sheets shifted by `offset` px (a clip of frames, a stack of maps), one cell
  each, `fill` / `stroke` one colour or a list with one per sheet, front first (features joined from several
  sources); `toward: "left"` puts the front sheet on the right so lines leave it freely. A stack of frames (`depicts:
  "data"`) shows a frame on every sheet: `frames` gives one file per sheet (the first is the front), or the
  picture placed `in` the stack on its front sheet repeats on every sheet behind it (one frame given → that frame
  on each sheet; blank back sheets read as missing data and fail `stack-blank`). **`bars`**: one bar per entry of `values` (0–1, its share of the height; null = no bar there): an encoder's levels
  (`align: "middle"`, the default) or the steps of a schedule (`"bottom"`, the values computed from the paper's formula).
  A line with `"each": true` from one `bars` to another beside it draws one line per level, nested over the top (leave
  about 3 pt of height per level there): a U-shaped network's skips. **`cells`**: a mask, matrix, window, weight table or row of tokens as one
  element, never as a box per cell — `rows`, a string per row with one character per cell (a space leaves the cell out), `colors` {character:
  `"#fill"` or `"#fill/#outline"`}, `means` {character: its word} (what the claim check reads: a causal mask with the wrong triangle is a wrong
  statement); or `values`, numbers 0–1 per row tinted from white to `fill`; `gap` px between the cells (0 = a grid), `mark` [[row, column, rows,
  columns], …] outlines a block of them. **`graph`**: `nodes` {name: [x, y] in 0–1 of the box, or {`at`, `text`, `fill`, `r`}}, `edges` `"a-b"`, `"a>b"` or
  {`pair`, `weight` (its width), `line`, `color`}; a convolution's reach or a small network is a graph too. **`curve`**: `values` 0–1, one list
  or one per curve (`stroke` and `line` one or one each), `axes: true`, `tracks: true` for a strip per channel. **`dots`**: an ellipsis (more of the same frames or blocks). Draw a
  sequence as a sequence: frames over time as separate blocks with `dots` between them, not one long block. A row
  of slabs or bars is a group: a `box` with `fill`/`stroke` `none` and the solids inside it, so lines attach to
  the group. A picture that depicts a `glyph` must be a vector file (`.svg`); one cut from the render fails
  (`glyph-raster`), and a file is only for what no kind draws (`glyph-picture`): nobody can edit or check what is in it. An icon cut from the render warns (`icon-raster`).
  **`text`**: free text; its box shrinks to the measured text, so
  lines attach at the words; `valign` (`top` / `middle` / `bottom`) places it in the given box — `top` for card titles
  of one and two lines that must start on one line; `vertical: true` for a label in a narrow gap.
- **Sizes, to plan with** (so no build is spent on finding them, and no source is read): a box's label keeps 6 px to its sides and 3 px to top and bottom,
  a tag's 6 and 2; a label that does not fit is set smaller (listed in `notes`; past 15 % a warning). `lead` words are 1.3 × `label`. A
  trapezoid's slanted sides come in by 0.22 of its shorter side; `taper`: in / out (narrow end right / left), down / up (narrow end at the bottom / top).
  `bars`: n bars, each w / (1.5 n − 0.5) wide, half a bar apart, bar k starting at 1.5 k of that width. `cells`: the box
  divided evenly, less the gaps. `curve`: value v at step i of n stands at x = w · i / (n − 1), y = h · (1 − v), so a threshold line or a mark is placed by the same rule.
  A text's width: `python3 -c "from paperfig.measure import measure; print(measure('Label', 24, True, 'Helvetica'))"` (size in render px, bold; `PYTHONPATH` as ever).
- **Colours** come from the render. Override `fill` / `stroke` only when the paper needs a different meaning than
  the render gave (lines and blocks coloured by the branch they come from, a loss in the loss colour).
- **Markup** in `text`: `<b> <i> <sub> <sup> <br> <small>` and `$…$` TeX (MathJax): `$F(S \odot \cdot)$`. Short
  notation reads best as HTML (`<i>x</i><sup>(<i>k</i>)</sup>`, measured exactly); TeX is measured approximately —
  keep it to one short expression and look at it on the PNG (the build warns when two elements overlap).
  Text that would not fit is shrunk: up to 15 % quietly (an info line), more warns `text-shrunk` — widen the box. A
  box given as an estimate snaps to the render's edges; when that moves it more than 4 px the lint says so
  (`snapped`) — a box that shrank under its label is often a snap: set `"snap": false`.
  **Letters keep the paper's styles**: `$\mathcal{L}$` for a calligraphic letter, `<b>x</b>` for a bold vector, `ℝ`
  for a blackboard set. The build reads `inputs/notation.json` and warns `notation` where a label sets one in plain
  italics; `notation-two` (info) names a letter the paper uses both ways — check which one the label means.
  `<small>` takes the element's `color` (white on a saturated block), else a muted grey.
- **Type scale** (`type`: `title`, `label`, `small` in render px, `family`, `title_family`): read it off the render —
  the panel-title and box-label heights there — then keep it: a rebuild with lighter or smaller type than the render
  reads weaker (the first pilot's reviewer scored it down for exactly that). Print size = px × print width / render
  width; below 5.5 pt is an error, below 7 pt a warning. Fix small text by widening its box, breaking a line,
  `vertical`, or a wider `print_width_in` — never by shrinking everything.

## A paper's second figure (`family`)
`"family": "EARLIER/deliver/fig.drawio"` — the paper's earlier figure made with this skill. Use its component ids
for the same components; the build compares each shared one (shape, fill within ΔE 8, its name) and the typeface,
and warns `family-mismatch`. `$PAPERFIG rebuild palette EARLIER/deliver/fig.drawio` lists its colours per element for
the concept prompts' STYLE paragraph.

## Print: type, lines, colour (checked on every build)
- Type and line weights are set **by construction** at the print width: label and small text at least 7 pt (the
  build raises the scene's `type` and reports `type-raised`), connectors at least 0.6 pt, outlines 0.5 pt, cell grid
  lines 0.25 pt. A box too small for 7 pt text then shows as `text-shrunk` — widen the box, never shrink the type.
  A width the scene sets below 0.25 pt warns `thin-line`.
- `cvd-confusable`: two colours that code a difference (line colours, legend colours, block fills) merge under
  protanopia, deuteranopia or tritanopia — take them from `$PAPERFIG rebuild hues N --keep "#rrggbb,…"`, or let a second cue (pattern, label, shape)
  carry the difference. `gray-confusable`: two line colours merge in greyscale print — give one a pattern.
- `text-contrast`: text below 4.5 : 1 against what it sits on warns, below 3 : 1 fails — darken the text or lighten
  the fill (the render's pale-grey-on-tint is the usual cause).
- **Alignment, by construction**: within one container, leaf parts in one row whose centres are within 6 px share
  one centre line (columns likewise), and boxes of one kind in a row whose heights differ by under 8 % share the
  largest. Boxes measured on the render came back 1–5 px apart (24 such pairs in one figure). A move that would make
  two parts overlap is undone; `"align": false` keeps a part where the scene put it.
- `outline-lost`: a box with no visible edge: its colours were sampled where it now sits, not where the render
  drew it (a scene moved it). Give `stroke` / `fill`, or `sample_at`. `aligned` (info) lists what alignment moved.
- `line-on-border`: a run within 4 px of a box's or panel's edge reads as its border. `fork-stem`: lines from one
  source that split before a 6 pt stem read as separate lines growing out of it. `head-near-text`: an arrowhead
  within 4 pt of a label it does not point at (its own label, beside its last segment, is fine). `aspect-off`: the
  figure's shape outside the field's p10–p90. `line-end-corner`: an arrow that runs along its target's edge into it,
  or lands within 12 % of a side's end — it should enter square-on, near the side's middle. `near`: a part less
  than 2 pt from a panel or group it is not in (they touch in print and read as one). `line-end-invisible`: a
  line meeting a group with no fill and no outline more than 4 pt from anything visible in it (it seems to stop in
  empty space). `line-end-group`: such a group holds parts set apart by a gap and its lines touch only some of them; the others
  look unconnected, though the facts gate counts them. `void`: the largest empty square is larger than on 90 % of published method figures (the message
  says where); move the parts beside it into it, or fit the figure to its content. `fill-dark`: a near-black part,
  or a dark fill (L* < 55) on a block, band, panel or title band — light tints with a darker outline instead (SKILL
  ③); dots and cells under 10 pt may be mid tones. `op-symbol` (info): a step the analysis names, titled by
  a symbol alone; name it in words and put the symbol on its output, unless the paper's own figures name it so.
- `density` (error): more text per square inch than three in four published figures of this kind and width. The message
  says how many lines fit and which parts hold most: move details to the caption; `"dense": why` in the scene (a user who asked for
  it) turns it into a warning. `module-bare`: a part that is new in the paper takes over 4 % of the figure with words alone;
  the message names its recorded parts. `repeat-lost`: levels, blocks or per-level skips the text counts, drawn as one
  without saying how many.
- `type-peers`: parts of one kind and role in one container print at sizes more than 0.6 pt apart. The fit shrank a
  long label alone; shorten it or widen its box so peers share one size. `type-title`: a panel's title prints no
  larger than text inside it, so lead with the title (about 1.2× the labels).
- `"lead": [ids]` names the figure's main line: 3 to 8 parts with words, in reading order. Their type is set 1.3 times the labels' (as in
  published figures with this much text) and `fig.glance.png` shows the figure without the rest of its words. `glance` (info) prints
  the words in order; as a warning, a part outside the main line prints larger than one in it (usually the main line's box is too small: widen
  it). `type-flat`: 31 lines of text or more at one size and no `lead`.

## Pictures — say what each one is (`depicts`)
- `icon` / `glyph` (a snowflake, a U-Net's bars, a speech bubble): cropped from the render.
- `data` (an input image, an MR frame, k-space, a photo of the robot's view, a result): the render's is **generated**.
  Give the real file (`src`: `RUN/inputs/data/…`, a repo demo, a licensed dataset sample — SKILL.md ⑥ source
  order) or set `"illustrative": true` (then the caption says "schematic"; the build warns). Without either the
  build fails. A file your own script computed (a synthetic signal, a toy map) is `"illustrative": "computed"`: also
  schematic, but the AI-use statement does not call it AI-generated. The scene then says `"computed_with"`: the method's values it was
  made at — each hyperparameter the paper's own (search `inputs/paper.txt`: experiments, appendix), else the code's default — with what follows from them (`picture-settings`; the claim checker judges it).
  **What the paper's value does too little to be seen at the printed size is magnified, never made stronger**: show a close-up of the picture at that value.
  The caption names them where they are not the ones of the figure's numbers.
  A generated picture that a line enters says what it `shows` (`input` / `intermediate` / `output`; `picture-role`); one
  that stands for the method's output is an error (`output-generated`): the author's real output, or an icon or plain
  shape of its type. At a venue that takes no AI-generated pictures every one is an error (`ai-picture`).
- Two or more data pictures: the build writes `fig.pictures.png`, all of them at one size. Pictures of one subject
  must agree there (side, shape, count of what they mark); the review records the comparison.
- `illustration` (a scene or actor the paper describes as visual): `grounds: {ref, quote}` with a quote the method
  text contains (checked with `--text`).
- `crop` = where the picture is in the render, as `[x, y, w, h]` like a box (not two corners), `box` = where it goes (they differ when you move or resize it; keep
  the aspect; a picture you move without a `crop` is cut again at its new place, and a box moved without `fill` /
  `stroke` samples its colours there — give them when you move an element). `clear_bg` (default true) makes the background that touches the crop's border transparent — set it
  false for pictures that fill their frame (photos, k-space, MR frames). `stroke` on a picture draws its outline. Crop tight: a crop that catches an arrow tip
  or a letter of the render's own label carries it into the figure.

## Edges
- `from` / `to`: element ids. Two boxes that share a horizontal (vertical) span get a straight line in the middle of
  the shared span; pin it with `y` (`x`) so consecutive arrows line up.
- `via`: the elbow points, in order; each segment within 10 px of an axis is made axis-aligned. A segment that
  stays slanted warns `line-slanted`, a line through any element other than its two ends (and their containers)
  warns `line-through` — add an elbow or move it; do not keep either. More than three crossings between lines, or three by one line, warn
  `line-crossings`: move blocks so lines run side by side; a line that crosses the others alone ends in a pair of `port` tags. A line that travels more than half the figure's width
  around, or back against the reading direction across 40 % of it, warns `line-detour` (a loop: a short return
  arrow or a `port` pair); two lines side by side within 30 px for more than 150 px warn `line-parallel` (merge
  them or route one elsewhere — a fork from one source or a join into one target is fine). A line across a panel's
  title counts as `line-through`.
- Space: `panel-empty` — the largest empty rectangle inside a panel is more than a quarter of it; `figure-empty` —
  one between the figure's parts is more than an eighth of the figure. `fit` and moving parts together fix both. No slanted zoom guides: an opened block is
  tied to its panel by the same tint and title (as the I-FP-INR insets are). A line that starts at a junction on another
  line: `from: [x, y]` plus `of: [logical from id, to id]` so the facts gate knows where it comes from. A line that
  starts at a bare point on no drawn line and away from its `of` source is a stub and fails (`line-stub`): an input
  with no drawn source is an element of its own (a text or picture with the input's id), not a line pretending to
  come from elsewhere.
- `line`: solid / dash / dashdot / dot; `color`, `width`, `arrow` (end / both / none), `label` + `label_at`, the
  label's type with `"role": "small"` or `"size"` (px), `label_fill` to mask a line behind it.
  Crossings get a line jump (`"jump": false` on an edge, or `"jumps": false` for the scene, for decorative lines
  such as zoom guides). When the mechanism *is* the lines (two branches exchanging information), colour each line
  by the branch it comes from.

## Facts — `"facts"` in the scene
- `must_draw`: the main-line and contribution component ids of `content.md`. With it, the gate checks that what
  is drawn is right — a fact whose ends are both drawn (or both must-draw) must be a path of drawn lines — and that
  every must-draw part is drawn; a fact with an undrawn end is a detail left out (counted, not an error). Without
  `must_draw` every fact must be drawn or omitted, as before.
- `drawn_as`: a component drawn by another element or by several copies — `{"ids": ["x_rec_f"], "into": ["xf",
  "fz_f"]}` (the same output in the optimisation and the inference panel), `{"ids": ["add_p"], "into": ["add_p",
  "inter1", "d2_sp"]}` (the inset's ⊕, the overview block that stands for it, its output entering the next inset).
  A copy is a real stand-in: the path the gate finds must be one a reader would follow.
- **An opened block** (a "Phase k" in the overview, opened in a panel below): the overview block and the panel's
  parts are copies of the same components — `{"ids": ["r_module"], "into": ["r_mod_open", "phk"]}` — so a fact
  through the module is found along the panel's lines, and the overview's flow still reaches the output.
- **A drawn intermediate** (a token row between two operators, an output picture) sits on the path of a fact the
  paper states directly (`direct: true`): make it a copy of the component that produces it —
  `{"ids": ["kmeans"], "into": ["kmeans", "z_k"]}` — so the direct fact still reads as one step. One element may be
  a copy of two components (a head that also merges).
- **An agent loop** (action → tool → observation appended to the history → policy): a fact *tool → policy* is drawn through the history; the gate reads it as reversed (the action arrow points the other way) until the fact says
  so — add `"via": ["history"]` to it in `facts.json`, its `ref` citing the equation that appends the observation.
  Never omit a fact the figure draws.
- **A loop** (this chunk's output becomes the next chunk's memory): the gate reads `G(k) → G(k−1)` around the loop
  as reversed unless the element that starts the next pass is a copy of the memory component as well.
- **Containers:** a line into an element inside a panel also reaches the panel. A panel that carries a component's
  id can make a fact read reversed; give the panel its own id and make the element inside the copy of the component.
- `omitted`: `{fact id: {"reason", "where"}}` — where = caption / text / other-figure. Every omission is shown to the
  user at the concept point; omitting the main line is an error.
- **A loss's inputs** (facts of kind `loss`): each input the equation reads is drawn with its own line to the loss.
  `fact-indirect`: the line passes another part the facts name, so the reader sees the wrong input;
  `loss-input-missing`: the loss is drawn and an input is not — draw it (a small tile beside the loss is enough) or
  omit the fact with a reason. A loss that compares a warped image with a target shows the target.
- The gate quotes the paper on every miss (`fact-missing … Eq. (9): “φ′f = φf + linear(φp)”`): fix the wiring, never
  the fact.

## When to depart from the render
The render is a draft by a model that does not know the method. Keep its composition, palette and hierarchy — but
not its flaws: apply the concept critic's changes (an empty quadrant it named stays empty only if you ignore it; the
build's `void` check catches it), and never keep a near-black or full-strength fill on data, tokens or a query (SKILL
③ weight follows importance); change
whatever the paper contradicts (the pilot split one forward-model/loss pair into one per branch, Alg. 1 l. 8–9, and
re-crossed an inset the render had wired straight), and whatever reads worse than it should (a label below the
floor, a line through text). Make room by moving boxes on the render's grid, not by shrinking type.
