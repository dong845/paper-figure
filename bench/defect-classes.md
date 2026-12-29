# Defect classes seen when a delivered figure is compared with the authors'

One line per class, not per case; a class is added when a batch shows something none of these covers. "Checked by" is what stops it now — a program where
there is one. Classes 1–12 as of 2026-12-25, before the first batch with the skill frozen; later ones say when they came.

| # | class | checked by |
|---|---|---|
| 1 | a wire to or from the wrong part, a merged or invented step | facts gate, claim-checker |
| 2 | a wrong symbol, operator, count or shape | facts gate, claim-checker, `lint` |
| 3 | a value from another setting, or a right value deleted to be rid of an issue | claim-checker; `must-show` on every build |
| 4 | the contribution named but not opened, or opened as words in a box | `module-bare`, critic, reviewer |
| 5 | a carried set drawn as one uniform thing, its members not told apart | `run check` (carried sets), reviewer |
| 6 | no focal point: parts of equal weight, the overview repeated in the panels | form chosen from three; `first_look` of critic and reviewer |
| 7 | what the method is for is missing: the condition, the number, the output | `must-show` |
| 8 | stand-in pictures where the authors have real samples | asked at `references` (`ask`); since 2026-12-29 `picture search` finds a real one of the same kind that may be printed, before an image model is asked; otherwise authors-only |
| 9 | text too small or too much, crowding, an empty area | `lint`; since the first batch a fix build may not say more than the build it fixes (`run round`) |
| 10 | a colour or mark with two meanings, or without an entry in the key | `lint`, reviewer |
| 11 | dark or heavy fills | `fill-dark` |
| 12 | a drawn example that contradicts itself or the text (indices, sizes, the same item twice), or computed at a value the method does not use | claim-checker, reviewer; since the first batch the scene states the values (`picture-settings`) and the claim checker judges them |
| 13 | the order in which the parts run is not told: which step comes first in a round, what is trained in which stage | `must-show` asks for it, and every point it lists is answered for (batch 1: two papers) |
| 14 | the setting that is drawn reads as the rule of the method (one window and spacing drawn at every scale, where the text sets them per scale) | nothing yet (batch 1: one paper) |
| 15 | the form says what no label says: a layer that widens drawn narrowing, a step the system runs drawn inside the model | since the redraws of batch 1 (two papers) the statements name the shape and what stands inside a part, and the claim checker judges them |
| 16 | a line that is hard to trace: it runs across the figure and over the others (one line made all four crossings of a figure; the other delivered ones have none) | `line-crossings` names the line since 2026-12-29 (one paper; every blind reader named it); `rebuild tag` replaces it and `run deliver` refuses a figure that keeps it since 2026-12-29 |

## Batches (skill frozen, papers unseen)
| batch | skill | papers | errors in ours | points missing in ours | classes not on the list | fixed for |
|---|---|---|---|---|---|---|
| 1, 2026-12-25 | `c2f4f00` | 4 | 1 (12; no checker saw it) | 2 | 2 (13, 14) | 13 and 9 (two and four papers); 12 (one paper, but an error, of a class listed as checked); tool faults met in two runs or more, or that end a run |
| 2, 2026-12-29 | `e481c01` | 1 | 0 | 1 (7) | 1 (16) | 16 (one paper, but every reader named it, and the check that saw it gave no way out); tool faults that end a run or show a wrong picture |
| 3, 2026-12-29 | `48dd9db` | 1 | 0 | 1 (7) | 0 | tool faults that cost turns (`bench/validation/uovsam`): colours apart for colour-blind readers searched by hand, a prompt check that refused the skill's own sentence, picture search turned away, a model asked for that the account lacks; a line of benchmark scores in the figure, which all four readers found out of place (one reader of an earlier figure too) |

The error of batch 1 was found after the evaluation, by reading the experiment settings: `bench prepare` hands the runs and the checkers the method section only, and the
value that settled it stands in the experiments. Before a batch is counted, compare every drawn setting with the **whole** paper (`paper.pdf` in the bench cache).
