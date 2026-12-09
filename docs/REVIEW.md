# Weekly review

The weekly review is the page a rollout team reads on Monday. It has the headline figures,
a row per owner, the flagged sites and a 12-week chart, all from the SQL models, with a
short written summary at the top. A sample is in [`reviews/sample`](../reviews/sample/README.md).

This page tests hypothesis H3: *a weekly review can be generated with every figure
produced from the data and no unsupported number in the written summary.*

## How it works

1. **Figures.** For the week Monday to Sunday, the models are rebuilt as they stood on
   the Sunday (nothing recorded later is seen). The frozen detector and the action list
   run on the same build. `src/rollout/review/figures.py` returns every figure the page
   shows, with changes and percentages already worked out.
2. **Tables and chart.** `render.py` turns those figures into Markdown tables and an SVG
   chart. The chart's two lines differ by dash and label, not colour, and its numbers are
   repeated in a table under it.
3. **Summary.** The model (`claude-opus-5-5`, low effort) is given the same figures as
   JSON and asked for four to six sentences. It is told to use numbers exactly as given
   and to do no arithmetic.
4. **Number check.** `check.py` finds every number in the summary: digits, percentages,
   dates, site and owner codes, and number words. It accepts one only if the figures hold
   that value. If any number is unsupported, or the reply was cut off, the summary is
   rejected and a fixed template summary is shown instead. So a published review never
   carries an unsupported number.

The template summary is the comparison: fixed sentences filled from the figures, no model.

## The runs

Planned in the brief (section H) and run in this order:

| Run | Data | Model calls |
|---|---|---|
| Trial | Seed 1, 10 weeks from March 2025 to July 2026 | 10 |
| Full | Seed 2, 12 weeks over the same span, three runs | 36 |

The weeks are spread over the rollout, so they include the first weeks with one live site,
the summer, the weeks around Christmas and the settled end. The full run uses a different
seed from the trial, so it is not tuned to weeks already read.

**The trial found one checker fault.** One summary was rejected for "16 to 22 March": the
checker read "22 March" as a date but "16" as a bare number. That is the checker's error,
not the model's, so the checker was fixed first (measurement rule 2) and the ten stored
replies were re-checked without new calls. The results file keeps both counts. Details in
`docs/DECISIONS.md`.

## Results

From `results/review_full.json` (seed 2, 12 weeks, three runs), with the trial alongside.

| Measure | Full run | Trial |
|---|---|---|
| Figures generated automatically per review, mean | 141.5 | 137.7 |
| Figures per review, range | 53 to 216 | 53 to 199 |
| Table figures not found in the computed figures | 0 | 0 |
| Template summary: unsupported numbers | 0 | 0 |
| Model summary: unsupported numbers per run, range | 0 to 0 | 0 (1 before the checker fix) |
| Model summaries rejected per run, range | 0 to 0 of 12 | 0 of 10 |
| Numbers the model wrote per run | 238 to 250 | 149 |
| Cost per review, mean | £0.0153<!-- src: results/review_full.json#cost_per_review_gbp.mean --> | £0.0147<!-- src: results/review_trial.json#cost_per_review_gbp.mean --> |
| Cost per review, range | £0.007<!-- src: results/review_full.json#cost_per_review_gbp.min --> to £0.025<!-- src: results/review_full.json#cost_per_review_gbp.max --> | |

**Read by hand.** The checker asks whether a number is in the data, not whether it is
attached to the right figure (see Limits). So all 46 model summaries were also read
against the figures: every count, change, owner breakdown, site code and date. No wrong
number was found. The word claims were checked too ("all for low ordering", "most are
stalled onboarding", who holds the new flags), and all were right.

## Verdict on H3

**H3 held.** Every figure in the review comes from the SQL models, 141.5 per review on
average, and in 36 model summaries over three runs there was no unsupported number. With
the check and the template fallback, a published review cannot carry one.

The model on its own also met the bar on this data: zero unsupported numbers in every run,
after the one checker fault found in the trial was fixed. That is a result on 46 summaries
of synthetic weeks, written with every figure handed over. It says the method works on
these patterns, not that a model never makes a number up.

## What the model adds over the template

The template says the same four things every week. The model picks what matters: it names
the owner whose flags rose, says which new flags are for low ordering and which for stalled
onboarding, notes when every onboarding site is past its planned date, and drops what is
not news (no flags, no go-lives). It does this from the same figures, at about one and a
half pence a review.

## Limits

- **The checker cannot tell which figure a number belongs to.** "3 sites are flagged"
  passes when 2 are flagged and 3 is some other figure. A test pins this down. A stricter
  check would need the model to cite the field behind each number; that is in
  `docs/IDEAS.md`.
- **Word claims are not checked by code.** "All for low ordering" is checked only by the
  hand read above.
- **46 summaries is a small sample**, on synthetic data where weeks look alike. A real
  week with an odd event may tempt the model to explain it with a number it does not have;
  the check would then reject the summary and the template would be shown.
- **The model is given every derived figure.** If a team wanted a figure the review does
  not compute, the model is told to describe it without a number rather than work it out.
