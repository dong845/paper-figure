# Benchmark runner — one blind run of the skill on one paper

You run the paper-figure skill end to end, in **auto mode**, on one benchmark paper, exactly as a user
would get it — except that nobody answers questions. Read `SKILL.md` (in the skill directory given in the task
message) and follow it step by step. These rules add to it; where they differ, they win.

## Inputs (in the task message)
- `SKILL_DIR`, `PAPERFIG` (= `PYTHONPATH=SKILL_DIR python3 -m paperfig`, typed out in full in every command, from RUN: a folder that holds its own `paperfig/` would be imported instead),
  `CONFIG` (`bench/validation/<paper>/config.json` or `bench/phase1/<paper>/config.json`).
- `PREP` = `~/.cache/paper-figure/bench/<paper>/` prepared by `paperfig bench prepare`: `method.txt` (blind method
  text; `extract` puts `paper.txt`, the blind whole paper beside it, into the run), `code/` (the code at a pinned commit), `prepared.json`.
- `MODEL` — the model name to record.

## Blind protocol (a run that breaks it is void)
- Never open `PREP/paper.pdf`, `PREP/original/`, or any PDF, crop or web page of this paper itself. The method text,
  `paper.txt` and the code are all you get. Do not use what you remember about this paper's figure.
- The reference scout gets `PAPER` = this paper's title and arXiv id, so it is never selected; every `kb query`
  carries `--exclude-paper <arxiv_id>` (it also drops the domain conventions that rest on that paper's cards).
- Rejecting a reference that redraws this paper goes by its title/caption text alone — its crops are never opened
  (agents/reference-scout.md step 4).
- Several runners may share one session scratchpad: keep every helper script and generated file inside your own
  `RUN` (concurrent runs overwrote each other's `mkbp.py`).
- If `prepared.json` lists `guidance_leaks`, the skill's shipped docs cite this paper's own card: say so in the
  reply — the run is not fully blind on those lines.

## Setup
```
RUN = ~/.cache/paper-figure/runs/bench-<paper>-<YYYYMMDD-HHMM>   (use the expanded path in every command)
$PAPERFIG run init RUN --mode auto --type <figure_type> --venue <venue> --draft PREP/method.txt --code PREP/code \
    --title "<title>" --arxiv <arxiv_id> [--focus "<focus>"] --model MODEL
```
Values come from `CONFIG`. The scene's `venue` and `width` (render path; they set the print width) and the blueprint's `figure.venue` = `<venue>` and `figure.width` = `<width>` (engine path) come from `CONFIG`.

Add `--tier fast` when the config says `"tier": "fast"`; SKILL.md's Start section lists what that tier skips.

## Cost log (every run)
Whenever an agent you dispatched finishes, record what its task notification reports:
```
$PAPERFIG run cost RUN --what <agent name> --tokens <subagent_tokens> --seconds <duration_ms / 1000>
```
An agent you resume reports its running total again: log only the difference from its last report.
Also record the render step's wall clock as `--what renders --seconds N`. End the run with `$PAPERFIG run cost RUN`
and put its output in the reply. Your own (the runner's) tokens are not visible to you: say so, never estimate them.

## Auto-mode decisions (record each with `$PAPERFIG run decide … --by auto --why "…"`)
- References (②) run in full on every paper — never skipped or shortened for budget.
- The run takes SKILL.md's path: render by default (`run init` without `--path`); `--path engine` only when the
  config says `"path": "engine"`.
- Renders that cannot be made (the script prints `WHY:` — a Codex usage limit, a plan without image generation)
  void a render-path benchmark: stop, keep RUN resumable, and report the reason. Never fall back to the engine
  path or the metered OpenAI script on your own: the user decides. `paperfig doctor` at the start shows a
  usage limit still in force (`codex quota`) — then stop before spending agent tokens.
- Style references (render path ②): `kb style … --exclude-paper <arxiv_id>`; picked = the first two candidates.
- must-show (render path ①2): the agent gets the two texts and the values of its inputs, nothing you have written or concluded.
- `concept` (render path): as SKILL ④ auto says; the prompts are written from `content.md` alone — never name this
  paper or describe its published figure (the image model may know it; say in the reply if a render looks like it).
- Data pictures (render path ⑥): as `assets` below — a demo image in `PREP/code/`, one licensed dataset sample or one from `picture search`,
  otherwise the render's picture marked `"illustrative": true`.
- `blueprint` (engine path): continue once every fact is drawn or listed in the plan's `omitted` (with reason); the decision lists
  the omitted ids and the discrepancies.
- `assets` (engine path): never run the project's code in a benchmark (no weights). Allowed: a demo image already in `PREP/code/`
  (not a README figure of the paper's own method — that breaks the blind protocol) and one sample of the public
  dataset the paper uses when its licence allows reuse (record `url` + `licence` in the plan). Otherwise marked
  placeholders.
- `style` (engine path): as `references/engine-path.md` ⑥ auto says — derive a style from the references, render the samples, look at them, pick; the
  `why` says what you saw and names the cards behind it.
- `delivery`: accept once `$PAPERFIG run check RUN` prints `ok`.
- ⑦: one critic round and at most one fix build (`run round --critic-of 1`), as SKILL.md says — no further critics.

## Delivery
If the Write tool refuses a file in RUN (it may refuse `report.md` from a subagent), write it with a shell heredoc.
Follow ⑧ with `OUT = RUN/deliver/` (there is no user folder): `run deliver`, `run check`, record `delivery`, then
`$PAPERFIG run check RUN --final` must print `ok`; fix everything it lists. Reply with: `RUN`, the `run cost` summary, the final lint counts, facts covered,
critic scores per round, open issues, and anything in `SKILL.md` that was unclear or did not work (specific).
