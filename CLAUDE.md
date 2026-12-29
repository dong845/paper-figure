# paper-figure — repo notes for Claude

General rules (think first, keep it simple, surgical diffs, verify on the real artifact) are in
`~/.claude/CLAUDE.md`; this file holds only what is specific to this repo. Dated measurements
(route totals, zip sizes): project memory `measured-history`.

## Tests
- `python3 -m pytest -q` — full suite (several minutes; draw.io exports). Run it before every push.
- Engine/lint changes also run the corpus check below.

## Acceptance (fixed inputs and baseline for any "optimize / 检查潜在问题" round)
- Fixed inputs: `bench/corpus/<paper>/` — the last delivered blueprint of 11 papers across domains (controlnet,
  decision-transformer, gat, latent-diffusion, pointnet, rag, reflexion, transunet, wav2vec2, restormer, blip2) with
  their facts, plan, analyses and recorded style. Images are grey stand-ins at the delivered pixel sizes.
- Run: `PYTHONPATH=<tree> python3 bench/corpus_check.py --out OUT` for the baseline tree (a `git worktree` at the
  last pushed commit) and for the change; then `python3 bench/corpus_check.py --diff BASE/summary.json NEW/summary.json`.
- Verdict: not worse = no line starting `WORSE` (new lint errors, crash, PDF ≠ 1 page, a blank margin past 48 px,
  smaller smallest text) and every `CHANGED facts` line explained. Changed figures go into a before/after contact
  sheet (`paperfig contact`) for the user. A change that is worse is reverted.
- Known, correct findings in the corpus (not regressions): decision-transformer `facts-all-omitted` (that run's
  plan omitted every fact), `aspect-tall` on the older runs.
- Line-layout changes (router, gaps, ports) also run `PYTHONPATH=<tree> python3 bench/route_metrics.py OUT` on the
  baseline and the change: no total may rise (short / hug / cross / crowd from the routes; head_run / parallel /
  through_label = the lint's line-reading findings).
- Render-path fixed inputs: `bench/scenes/<paper>/` (the README figures' scenes with all they draw from);
  `tests/test_scenes.py` rebuilds them with every check, without export. Add a scene whenever a figure enters the README
  (`source/` in the folder `run deliver` writes), and replace the picture when its scene changes. The banner, the
  animation and the other README pictures come from `docs/readme/src/build.py`, in English and Chinese: run it when a scene or the workflow changes.
  Before a README picture is replaced, `agents/claim-checker.md` judges the scene's statements (`paperfig.claims.of_scene`)
  against the paper: on 2026-12-22 it found errors in two of the three, and a gap in the third, that a hand audit had passed.
- Blind runs (agent tokens) are separate: `bench/phase1/RUNNER.md`, configs in `bench/phase1/` and `bench/validation/`.
- **Render path (the default) — blind pair evaluation.** Fixed inputs: the papers in `bench/eval.json`, each drawn blind
  (`bench/phase1/RUNNER.md`) from `bench/validation/<paper>/config.json`. Then
  `paperfig bench pairs --runs ~/.cache/paper-figure/runs --out EVAL --seed <date>`; per paper, fresh agents each, sent to the
  copies of their prompts that `pairs` wrote (the manifest's `prompts`; a file read inside the repo brings this CLAUDE.md into the reader's context):
  `agents/pair-judge.md` four times — SHEET + TITLE only, no criteria — twice on the manifest's `pair` → `judgments/<paper>.pair-1|2.json`, twice on its
  `swapped` → `judgments/<paper>.swapped-1|2.json` (3 of 4 is a preference, 2 of 4 a tie); and `agents/pair-checker.md` once (PAIR + METHOD_TEXT + PAPER_TEXT + CODE →
  `judgments/<paper>.facts.json`): each difference is an error, missing, a choice, or authors-only. Only errors and missing points are defects.
  *Why:* until 2026-12-25 one judge read our own criteria first; it praised the equal lettered panels that readers without criteria called the worst flaw.
  The reading test, per paper: `agents/quiz-writer.md` (METHOD_TEXT → `quiz/<paper>.json`; reuse an earlier one, so
  versions answer the same questions), then fresh `agents/quiz-reader.md` on the questions without their answers: first one with no
  figure (`quiz/<paper>.none.json`; what it gets right goes back to the writer as `GUESSED`, at most twice), then one on the
  manifest's `single` A and one on `single` B (`quiz/<paper>.A|B.json`). Then
  `paperfig bench score EVAL --baseline <last results.json>`.
  Verdict: not worse = no `WORSE` line (no paper from win to tie/loss or tie to loss, no paper with more faithfulness
  errors or more misled answers in ours). Results are kept in `bench/eval-results/<date>-<sha>.json`. Shipped guidance never names these
  papers nor carries their `signatures` (counts, sizes, model names; `tests/test_skill_md.py`): write a lesson
  learnt from one of them without its details.
- **A defect found in a comparison is sorted before it is fixed.** `bench/defect-classes.md` lists the classes seen so far. Draw several unseen papers with the
  skill frozen, sort every error and missing point, and change the skill only for a class seen in two papers or more; otherwise fix the figure. A round
  counts its classes that are not in the list: the skill is settling when that count falls, not when one pair is won.
- **The user's blind rating decides design** (`bench/human-ratings/`); the AI judge is supporting evidence. On the
  five human-rated pairs (`bench/eval-results/2026-12-17-judge-calibration.json`) the single-pass judge, which read
  the method text first, matched 2 and erred 3 times, always towards ours; the reader pass (no text) matched 3 and
  erred twice, towards the authors (EADO two steps, CT-Navigator one). Neither replaces the user. All seven ratings
  are one rater's, and three were not fully blind: treat a win rate from them as a direction, not a result. Before a
  claim about quality leaves this repo, two or three more researchers rate the same blind sheets (`rater` in the file).
  Record both
  judges' verdicts before the user rates a new pair, so each rating also calibrates the judge out of sample.

## Release
- "push" / "发布" here = full suite green → push (only when said in the current request).
- Upload zip for skill hosts (3 MB cap, packed and unpacked; root/dir/file depth): `python3 tools/release_zip.py OUT.zip`
  packs HEAD (`--worktree` packs uncommitted tracked edits) with cards/*.json as one bz2 file, kb/cards.json.bz2, and
  without kb/index.json; it checks every card loads identically and refuses a package past the limits. The loader
  reads loose cards/ over the pack.
