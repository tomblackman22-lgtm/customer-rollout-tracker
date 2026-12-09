# Customer Rollout Tracker

A tracker for a product rolled out across hundreds of customer sites: which sites are live,
which are about to stall, and what each owner should do today. It also writes the weekly
review from the data.

**Status: in development (Phase 5, daily action list).** All data in this project is synthetic.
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

## Checks

```
make check                      # lint, tests, personal-data scan, commit identity, figure tracing
powershell -File make.ps1 check # the same on Windows
```

None of the checks needs an API key or makes a network call. `make preflight` makes one
paid model call to confirm the key and model work.
