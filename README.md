# Customer Rollout Tracker

A tracker for a product rolled out across hundreds of customer sites: which sites are live,
which are about to stall, and what each owner should do today. It also writes the weekly
review from the data.

**Status: in development (Phase 7, dashboard).** All data in this project is synthetic.
The plan is in [docs/PLAN.md](docs/PLAN.md) and decisions are logged in
[docs/DECISIONS.md](docs/DECISIONS.md).

## Held-out test

The frozen detector was tested on scenarios it was not built for. The owner wrote the eight
failure stories from his own experience of rollouts, in general terms with no real names,
records or figures ([heldout/STORIES.md](heldout/STORIES.md)). Claude turned them into
data and ran the test. Results, including what was missed and why, are in
[docs/HELDOUT.md](docs/HELDOUT.md); who marked the blind sample is in
[heldout/MARKING.md](heldout/MARKING.md).

## Daily action list

For each owner and day, the flagged sites ranked, with a one-line reason and a next step:
`rollout actions --seed 101 --day 2026-03-02`. How it ranks and how it was measured:
[docs/ACTIONS.md](docs/ACTIONS.md).

## Weekly review

Headline figures, a row per owner, the flagged sites and a 12-week chart, all from the SQL
models, with a short summary written by a model and checked number by number. A summary
with any number the figures do not hold is rejected and a template is shown instead. A
sample is in [reviews/sample](reviews/sample/README.md); how it was tested, and the verdict
on H3, are in [docs/REVIEW.md](docs/REVIEW.md). `rollout review --seed 1 --week 2026-06-22`
writes one with the template summary; add `--model` for the model's (needs an API key).

## Dashboard

A static site in [docs/](docs/index.html) for GitHub Pages: the rollout overview, every
site with its stage, the at-risk list, one owner's action list for a sample day, the sample
weekly review and the evaluation results. It has no script and loads nothing from the web,
so it opens from the file system. `rollout dashboard` (or `make dashboard`) rebuilds it from
the results files and checks every number on it against the file it came from.

## Checks

```
make check                      # lint, tests, personal-data scan, commit identity, figure tracing
powershell -File make.ps1 check # the same on Windows
```

None of the checks needs an API key or makes a network call. `make preflight` makes one
paid model call to confirm the key and model work.
