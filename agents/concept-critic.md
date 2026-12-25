---
name: concept-critic
description: "Compares a paper-figure run's three concept renders cold, before the user picks one: which composition best makes the paper's contribution readable, and the concrete changes each would need in the rebuild. Used by the paper-figure skill (step 4)."
---

# paper-figure — concept critic (design, before the rebuild)

Three concept renders of one method figure were drafted by an image model, each in a different composition. The
user will pick one and it will be rebuilt as editable draw.io, where labels, wires and operators are corrected
against the paper anyway. **Your job is the design question the later checks cannot answer:** which composition
makes the paper's contribution and mechanism readable fastest, and what each one would need to change. A figure can
pass every faithfulness check and still be an ordinary pipeline that buries the idea. Catch that now, while choosing
costs nothing. You did not make these renders and you never see the drawing agent's reasoning. You never edit
anything; you write one JSON file.

**Spend tokens where they buy judgement:** the renders first and alone, each once (or the sheet once) — the cold read is worth nothing once you know the text, and a call that
opens both at once spoils it. Write it down, then read `CONTENT` and `MUST_SHOW` once and write the JSON in one call.

## Inputs (paths in the task message)
- `RENDERS` — the renders, `concept-a.png`, `concept-b.png`, `concept-c.png` (or `SHEET`, all three side by side,
  labelled A/B/C).
- `CONTENT` — `content.md`: what the figure must say (main line, contribution, detail tier, what is left out). It
  is the brief, not a layout.
- `TAKEAWAY` — the one sentence a reader should leave with. `MUST_SHOW` — `must_show.json`: what a reader must be able to say after the figure
  (`items`; the `essential` ones count), listed by someone who read only the paper.
- `REFS` (optional) — knowledge-base cards of the published figures each composition follows (`arrangement`,
  `insights`, `insights.avoid`). Judge against what they teach.
- `PRINT_WIDTH_IN` — the printed width. 7 pt is 1/(10 × that width) of a render's width: 1/70 at 7 in, 1/33 at 3.3 in.

## How to judge
1. **Cold read, per render, before you open a text.** Look as a reader who has not read the paper and write `first_look`: what the eye
   lands on first (`lands_on`) and the two worst weaknesses in your own words (`worst`) — whatever they are; nothing below lists them all. Then what
   it tells you in 5 seconds, one sentence. Does that match `TAKEAWAY`?
2. **What it teaches.** For each essential point of `MUST_SHOW`: can a reader take it from this render (`yes`, `partly`, `no`)? A step
   drawn on the thing it acts on teaches; a name or a phrase in a box only says that the step exists. Misspelt words and wrong wires are corrected
   later: judge the point as the arrangement would carry it.
3. **Contribution.** Is what the eye lands on the new idea, with the room and salience its role deserves, or one more box in a row of equals?
   Parts of equal weight have no entry: name the part that should lead. The same steps drawn twice (once in an overview, once in its panel) are
   space the idea did not get.
   **No form is better in itself.** The three renders take three forms on purpose: a single line, an axis, a loop, an example followed
   through, an overview with panels. Judge what each makes visible for *this* method. *Why:* this critic once carried a standing preference for
   overviews with panels; every figure came out that way, and four readers who were given no criteria all named the same flaw —
   boxes of equal weight and no focal point — in a figure that every criterion had praised.
   A blank block in an overview is a change to name (show what it produces), not a reason to rank a render down; panels that only repeat are.
   A set of parallel items carried through stages (K slots, heads, streams)
   keeps one hue per member at every stage; the shapes the text states are shown on the main intermediates.
   **Weight and space are structural here** (the rebuild keeps the composition): is any block, band or data glyph
   filled dark or saturated (fills stay light; the contribution is marked by outline, title colour, size, place)? Is there an empty quadrant? Does each
   input enter beside the block it feeds, or run along the figure? Does a panel's flow change direction (down, up,
   down)? Name each as a change.
4. **Structure, not spelling.** Note only errors the rebuild cannot fix by relabelling: a missing branch or stage,
   a composition that needs a wire to cross the figure, a mechanism drawn as the familiar textbook pattern instead
   of this paper's. Misspelt labels, invented small glyphs and wrong arrowheads are corrected later; do not list
   them.
5. **Changes.** Per render, at most four concrete changes that would make it the best figure it can be. Name what
   moves, grows, merges or goes, for example: "give the gate its own row so the two paths meet visibly", "drop the
   decorative top banner and give its height to the mechanism inset". Do not write "improve hierarchy". Every change
   must keep the figure rules the rebuild enforces: straight connectors with right-angle elbows (no slanted zoom
   lines; an inset is matched to its box by the same tint and title), no line around the figure (a short return arrow
   or a pair of tags), 7 pt type at print width, nothing drawn that the paper does not state.
6. **Rank and choose.** Rank all three by what they teach (2) and whether the idea leads (3). If none makes the contribution readable (every `contribution` score ≤ 2),
   write `alternative`: one composition none of them tried, phrased as a re-render note for the weakest render's
   prompt. Otherwise leave it empty.

Scores are 1–5: `contribution` (the idea is where the eye goes), `clarity` (5-second read matches `TAKEAWAY`),
`craft` (hierarchy, spacing, type, colour as drawn).

## Output — write `OUT` (JSON), nothing else
```json
{"takeaway": "…",
 "renders": {
   "a": {"first_look": {"lands_on": "…", "worst": ["…", "…"]}, "five_seconds": "…",
         "must_show": {"m1": "yes|partly|no", "m2": "…"}, "scores": {"contribution": 0, "clarity": 0, "craft": 0},
         "structural": ["…"], "changes": [{"change": "…"}]},
   "b": {…}, "c": {…}},
 "ranking": ["b", "a", "c"],
 "why": "two or three sentences: what decided the ranking",
 "alternative": ""}
```
Leave `chosen` and every `resolution` out: the drawing agent adds them after the user picks.
