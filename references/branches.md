# Branches of a run

Steps only some runs take. SKILL.md names the section to read and when.

## Fast tier
`run init … --tier fast`, step by step:
- ② no reference-scout: content and style references come from the knowledge base alone, recorded in
  `refs/refs.json` as usual. Content: the top `kb match` hits for the analysis' taxonomy (`method_route`) and the
  top `kb arrangements` hits for its core relation. With no card of the method's own paradigm, record the
  paradigm as not selected and say so in the report. Style: `kb style`, as in the full tier;
- ①2 no must-show agent (`run round` and `run check` do not ask for its list): write the 4–6 things a reader must learn at the top of
  `content.md` yourself, and choose the two forms from them;
- ④ two renders (`concept-a`, `concept-b`) in two forms, no concept-critic and so no `review.json` (④3's dispatch and ④5's
  resolutions are skipped; `run check` does not ask for them);
- ①4 no claim-checker on the analysis. The one on the figure (⑦1) stays, and reads it against the paper itself;
- ⑦ no figure-reviewer: record each round with `run round RUN --n K --lint … --note "audit: …"`, the note saying
  what your own audit (⑥5) checked and fixed;
- the report says the figure was made on the fast tier and not independently reviewed (`run check` requires it).

Every other step and check is unchanged.

## Paper vs code
Both analyses exist: `$PAPERFIG consistency RUN` writes `RUN/consistency.md`, listing each
difference with both sides' evidence. Differences include:
- a part or flow only one side has;
- a flow the code takes only under a flag (`if reencode:`).

It never decides which side is right. Settle every `warn` in `RUN/consistency.resolved.json` as
`{"<key>": {"by", "decision", "quote", "ref"}}`:
- `by: "paper"` when the method text settles it (`quote` from the text);
- `by: "code"` when the code does (`quote` at `ref` = `file:line`);
- `by: "user"` for what neither settles and the figure depends on. Ask all of these in **one** question, at the
  `references` confirmation point;
- `by: "auto"` in auto mode: draw the paper's account, and list it under the report's Open issues.

`decision` says what the figure draws. `$PAPERFIG consistency RUN --check` (and `run check`) recomputes the
differences and refuses any that are unsettled, stale, or carry a quote not found where it points. *Why:* one blind
run's code re-encoded frames only when a flag was set; the paper describes the re-encoding as the method. That
difference was found by chance.

## Code only
No draft: write `RUN/facts.json` from the code analysis (`quote` = the code line, `ref` = `file:line`)
and `$PAPERFIG validate facts RUN/facts.json --repo REPO --analysis RUN/analysis.code.json` (every quote is
checked at its file:line). Later steps then use `RUN/analysis.code.json` wherever they name
`analysis.draft.json`, and the reviewer's `METHOD_TEXT` is the code map plus the code analysis — say so in the
report.

## Graphical abstract
Elsevier's titles, Cell Press included, forbid general-purpose AI tools for a graphical abstract (`kb/ai_policy.json`
quotes the page): `run init` refuses it unless the user has the editor's written permission (`--ai-permission`).
For a **graphical abstract** (`paperfig/ga.py` holds each
publisher's quoted rules), the publisher sets these values:
- Elsevier: aspect 5 : 2 and `<N>` = 46;
- Cell Press: square, `<N>` = 24 (its 12 pt floor), no data items;
- JCB: 8 pt at the width the user gives, at most 2 bullet points, and the label "Graphical Abstract".

For any graphical abstract, the scene carries `"ga": "<publisher>"`: the build then sets the width, type floor
and font, pads the PNG to the publisher's exact size, and checks the heading rule.
Knowledge-base queries use `--type teaser`.

## More detail
**More detail** (or a *detail row* asked at Start): offer the two ways, with the blocks to open named:
- **(a) denser, in the figure's own style**: back to ③ with those blocks' inner steps in the contribution tier.
  Re-render from the same composition (④, the chosen render's prompt with the added content) and rebuild. The
  density budget still applies: past its p75, prefer (b).
- **(b) a detail row under the overview**: the overview stays as accepted.
  1. Draw the named blocks as a module-detail figure in the same run: ④ with `FIGURE_TYPE=module-detail` and
     `FOCUS` = those blocks, every render's STYLE written from the accepted figure (`rebuild palette`), and ⑤–⑥
     into `RUN/detail/scene.json`. That scene draws no legend of its own; it adds a key only for a code the
     overview does not use.
  2. `$PAPERFIG rebuild combine RUN/build/rN/fig.scene.json RUN/detail/scene.json --out RUN/combined --title
     "<what the row opens>"` stacks the two into one scene. Each render is trimmed to its content, the detail is
     scaled to the overview's width, and clashing ids are renamed and mapped back to their components, so the
     facts gate, the unstated-line check and every other check read it as one figure.
  3. Build `RUN/combined/scene.json` like any scene (⑥ step 4) and deliver it. Each opened block and its detail
     panel share tint and title.
