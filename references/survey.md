# Survey figures: taxonomy and timeline

A survey's taxonomy tree or timeline is dense structured text: dozens of method names, years and categories. Image
models misspell exactly that, so these figures are never rendered. You write the structure as a spec. Every name,
year, category and link in it is checked against the draft and its `.bib`, and the layout is computed and rebuilt
as native draw.io. All of the rebuild's checks apply (type at 7 pt, contrast, peers, lines through text).

## Steps
1. `run init RUN --type taxonomy|timeline …` (the run takes the survey path; its one confirmation point is
   `delivery`).
2. Inputs:
   - `$PAPERFIG extract DRAFT --out RUN/inputs/draft.txt`. Use the **whole** text, without `--method-only`: a survey's
     categories are its section structure.
   - Copy the draft's bibliography to `RUN/inputs/refs.bib`. With a .bib, every citation key and year is checked;
     without one, years are unchecked and the report must say so.
3. Write `RUN/survey.json` from the draft, never from memory:
   - **taxonomy**: one root (the survey's subject), categories as the draft names them (its section and
     subsection headings, or the sentence that defines the grouping, as `quote`), and methods as leaves with `cite` =
     their key in the draft's `\cite{…}`. A category whose children are all methods is drawn as one list box.
   - **timeline**: one node per method with `year` (and `month` when the draft or .bib gives one), `category` = the
     lane, `cite` = its key.
   - **links** (lineage, "builds on"): only those the draft states, each with that sentence as `quote`.
   - Use the paper's own spelling of every name. A method the draft discusses but does not cite gets no `cite`; the
     check then needs its name written in the draft.
4. `$PAPERFIG survey check RUN/survey.json --text RUN/inputs/draft.txt --bib RUN/inputs/refs.bib` must print `ok`.
   Fix each error from the draft (never by loosening a quote):
   - a key the .bib lacks;
   - a year the .bib contradicts;
   - a category or link with no evidence.

   A warning for a name the draft never writes is often an abbreviation: use the draft's spelling.
5. `$PAPERFIG survey build RUN/survey.json --out RUN/build/r1 --text RUN/inputs/draft.txt --bib RUN/inputs/refs.bib
   --print-width W` (W = the venue's text width for a page-wide figure, its column width otherwise). A taxonomy too
   deep for the width fails with what to change: shorter category names, one level fewer, or two figures.
6. Open `fig.png`. Look for a list box that runs too long for one branch (split that category if the draft does), a
   lane holding one method (merge it if the draft does), and year labels that crowd.
7. `run round RUN --n 1 --lint RUN/build/r1/fig.lint.json --note "audit: …"`. No independent critic runs: the
   evidence gate and the build's checks are the review. The note says what you checked in the picture.
8. Deliver as ⑧. The report's `## Caption draft` names what the figure groups and by what, and says whether years
   were checked against the .bib. Survey runs need no references, render check or concept review.

## Why a spec and not a render
Renders misspell and invent labels; SKILL ⑤ exists to find those errors before the rebuild. A taxonomy has more
labels than a method figure has parts, and every label is a claim about the literature. Laying it out from checked data removes that failure, and the result
can still be edited in draw.io.
