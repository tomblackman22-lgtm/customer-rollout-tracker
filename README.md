# Customer Rollout Tracker

A tracker for a product rolled out across hundreds of customer sites: which sites are live,
which are about to stall, and what each owner should do today. It also writes the weekly
review from the data.

**Status: in development (Phase 0, setup and plan).** All data in this project is synthetic.
The plan is in [docs/PLAN.md](docs/PLAN.md) and decisions are logged in
[docs/DECISIONS.md](docs/DECISIONS.md).

## Checks

```
make check                      # lint, tests, personal-data scan, commit identity, figure tracing
powershell -File make.ps1 check # the same on Windows
```

None of the checks needs an API key or makes a network call. `make preflight` makes one
paid model call to confirm the key and model work.
