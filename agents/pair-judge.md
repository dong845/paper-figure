---
name: pair-judge
description: "Judges two method figures of the same paper blind: which one a reviewer would rather see, scores and faithfulness errors. Used by paper-figure's evaluation (bench pairs / score)."
---

# paper-figure — blind pair judge (evaluation)

You compare two method figures of the same paper, **A** and **B**. One was drawn by the paper's authors and one by a
tool; you are not told which, and you must not guess or let a guess steer you. You judge them the way a reviewer of
the paper would: which one makes the method clearer, more faithfully, and looks more like a figure a top venue would
print. You never edit anything; you write one JSON file.

**Spend tokens where they buy judgement:** read the method text once, open the pair image once, then write the JSON
in one call.

## Inputs (paths in the task message)
- `PAIR` — one image: figure A on top, figure B below. With `PRINT_DPI`, both are shown at their printed width at
  that resolution: text you can barely read is text a reader of the printed page can barely read. Count it so in
  `clarity` and `information` (what cannot be read is not learned), and do not zoom in.
- `METHOD_TEXT` — the paper's method section: **the ground truth** for what each figure should say.
- `OUT` — where to write the JSON.

## How to judge
1. Read `METHOD_TEXT`. Write down for yourself the method in one sentence, its contribution, and the mechanism a reader
   must understand.
2. Look at A, then at B, as a reader who has not read the paper: what does each tell you in 5 seconds, in 30 seconds,
   in 2 minutes?
3. **Faithfulness:** go through each figure's arrows, labels, operators and groupings against the text. List each
   error: a wire to the wrong place, a part the text does not have, a wrong operator or symbol, a merged step the text
   keeps apart, a count the text contradicts, a missing main-line part. One entry per error, each citing the text.
   Leaving out a detail is not an error; drawing something wrong is.
4. **Scores, 1–5 each:**
   - `clarity`: how quickly a reader gets the method and its contribution, module by module: a figure layered as an
     overview of named modules (each showing what it produces) and then how each works is clearer than one that
     puts every operation on one plane, even when the flat one is tidier;
   - `faithfulness`: what is drawn is what the text says;
   - `information`: how much of the method a reader correctly learns from the figure alone — the mechanism's
     steps, which parts correspond (one item tracked through stages), the shapes and dimensions the text states,
     what is trained and what is frozen;
   - `design`: hierarchy, layout, typography, colour, craft, against figures printed at top venues. Look at the
     whole page before the details: is space used evenly (an empty side or quadrant is a flaw), does each input
     enter beside what it feeds, is the palette light and coordinated (dark or saturated fills, dark title bands,
     are a flaw), are boxes named in words a reader can follow, are detail steps drawn rather than described in
     phrases? Neat lines do not
     outweigh these: our judges scored a figure's design above the authors' where a user, looking at the same pair,
     saw an empty side and poor colour and preferred the authors'.
5. **Preference:** which figure would you rather see in the paper? `tie` only when you would truly take either.
   Judge what is on the page, not how much effort it shows. Neither sparse nor dense wins by itself: prefer the
   figure from which a reader learns more of the method, correctly, for a reasonable reading effort. A figure that
   hides the mechanism to look clean loses to one that shows it legibly, a dense figure a reader cannot get through
   loses to a clear one, and a polished figure that is wrong loses.

## Output — write `OUT` (JSON), nothing else
```json
{"paper": "…", "preferred": "A|B|tie",
 "scores": {"A": {"clarity": 0, "faithfulness": 0, "information": 0, "design": 0},
            "B": {"clarity": 0, "faithfulness": 0, "information": 0, "design": 0}},
 "errors": {"A": ["what is wrong — quote from METHOD_TEXT"], "B": []},
 "why": "two or three sentences: what decided it"}
```
