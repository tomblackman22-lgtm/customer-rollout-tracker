# Customer Rollout Tracker

A tracker for a software product being rolled out to hundreds of customer sites. It shows
which sites are live, flags the ones about to stall, tells each owner what to do today and
writes the weekly review from the data.

**The problem.** When a product goes out to hundreds of sites, the ones that fail rarely
fail loudly. A site goes live, its main user leaves, orders drift down, and by the time a
simple "no orders for 14 days" rule fires, the site has been lost for weeks. This project
asks three things:

- Can a tracker see those stalls earlier?
- Can it put the right ones in front of the right person?
- Can it write the weekly review without making numbers up?

**All data is synthetic.** No real company, site, person or figure is in this repo (see
[About the data](#about-the-data)).

## Results

Three hypotheses were set before any code was written. The detector was tuned on
development data, then frozen and tagged (`detector-v1`). Only then was the **held-out
data** made: new scenarios built from failure stories the detector was never tuned on. The
frozen detector was run on it once. Each **seed** is one full run of the data generator,
with its own sites and events. Figures are the mean across five held-out seeds, with the
range in brackets.

| Hypothesis | Target | Result | Verdict |
|---|---|---|---|
| **H1.** The detector catches stalling sites in time, with few false alarms | Catch at least 80%<!-- src: config.yaml#hypotheses.h1.recall_min pct -->, with at least 70%<!-- src: config.yaml#hypotheses.h1.precision_min pct --> of flags correct | Catches 61%<!-- src: results/heldout_evaluation.json#across_seeds.detector_recall.mean pct --> (52%<!-- src: results/heldout_evaluation.json#across_seeds.detector_recall.min pct --> to 70%<!-- src: results/heldout_evaluation.json#across_seeds.detector_recall.max pct -->); 44%<!-- src: results/heldout_evaluation.json#across_seeds.detector_precision.mean pct --> (37%<!-- src: results/heldout_evaluation.json#across_seeds.detector_precision.min pct --> to 62%<!-- src: results/heldout_evaluation.json#across_seeds.detector_precision.max pct -->) of flags correct | **Not met** |
| **H2.** It warns earlier than the "no orders for 14 days" rule | A median of at least 14<!-- src: config.yaml#hypotheses.h2.lead_days_min --> more days of warning | On sites both catch, it warns 8.0<!-- src: results/heldout_evaluation.json#across_seeds.median_extra_warning_same_sites.mean --> days earlier (2.0<!-- src: results/heldout_evaluation.json#across_seeds.median_extra_warning_same_sites.min --> to 14.0<!-- src: results/heldout_evaluation.json#across_seeds.median_extra_warning_same_sites.max -->), short of the target | **Not met** |
| **H3.** The weekly review has no unsupported number | 0<!-- src: config.yaml#hypotheses.h3.unsupported_numbers_max --> unsupported numbers | 0<!-- src: results/review_full.json#unsupported_per_run.max --> in 36 model summaries (12 weeks, three runs), and a published review cannot carry one | **Held** |

What that means:

- **The detector beats the simple rule, but not by enough.** The simple rule catches
  23%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_recall.mean pct --> with
  27%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_precision.mean pct --> of
  flags correct. On the development data the detector had caught
  100%<!-- src: results/dev_evaluation.json#across_seeds.detector_recall.mean pct --> with
  79%<!-- src: results/dev_evaluation.json#across_seeds.detector_precision.mean pct --> correct.
  The drop on held-out data is the overfitting the test was designed to measure.
- **Earlier on the same sites, later overall.** Taken over every site it catches, the
  detector warns later than the simple rule. It catches many sites the rule never does,
  and catches them late, which pulls its median down.
- **A person reading the charts did better.** 30 held-out site timelines were cut off at
  a set date and marked blind. On the same 30, the owner-reviewed marks caught 83%<!-- src: results/marking_main.json#assistant.recall pct -->
  of the at-risk sites and the detector 33%<!-- src: results/marking_main.json#detector.recall pct -->.
- **The action list puts real problems first.** On the day a real problem is first flagged,
  it is in its owner's top three 99.5%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_action_list.mean pct -->
  of the time, against 83.3%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_size_only.mean pct -->
  when ranked by site size alone.
- **The model's summary costs about £0.0153<!-- src: results/review_full.json#cost_per_review_gbp.mean -->
  a week.** It picks out what changed better than the fixed template does.

Full detail: [held-out test](docs/HELDOUT.md), [action list](docs/ACTIONS.md),
[weekly review](docs/REVIEW.md).

## Dashboard

[![The dashboard's overview page](docs/img/dashboard-overview.png)](https://tomblackman22-lgtm.github.io/customer-rollout-tracker/)

**[Open the dashboard](https://tomblackman22-lgtm.github.io/customer-rollout-tracker/)**
(live once the repo is public; until then, open [docs/index.html](docs/index.html) from a
clone). It has six static pages: the rollout overview, every site, the at-risk list, one
owner's action list, the sample weekly review and the results. When the pages are built,
every number on them is checked against the results file it came from.

## How it works

```mermaid
flowchart LR
    G[Generator: synthetic data] --> R[(Raw tables)]
    G -.-> T[(Ground truth)]
    R --> M[SQL models in DuckDB]
    M --> D[Detector: detector-v1]
    D --> A[Daily action list]
    M --> W[Weekly review]
    D --> W
    S[Model summary, number-checked] --> W
    T -.-> E[Evaluation only]
    D --> E
    A --> E
    W --> E
    E --> Res[(Results files)]
    Res --> Out[Dashboard and docs]
```

1. A seeded generator writes 18 months of rollout data with stalls and look-alikes planted, and keeps the truth in a separate file.
2. SQL models in DuckDB turn the raw tables into daily and weekly figures for each site.
3. A rule-based detector flags at-risk sites day by day, and the action list ranks them for each owner.
4. The weekly review is built from the same figures. A model writes the summary, and a summary with any number the figures do not hold is replaced by a template.
5. Only the evaluation reads the truth file. It writes the results files that every figure in the README, the docs and the dashboard is checked against.

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What it gets wrong

From the held-out test ([docs/HELDOUT.md](docs/HELDOUT.md) has the counts for each story):

- **Sites that stall straight after go-live are caught too late.** The ordering rule waits
  until a site has been live for 56 days. A site that never gets going, or has a bad first
  fortnight, is flagged after the point where a flag would help.
- **Small sites that stop dead are not flagged at all.** They fall below the ordering
  rule's size cut-off. A complete silence also switches off the login rules, which were
  tuned that way to spare planned closures.
- **The rules cannot see a site where head office signed but the site never bought in.**
  Its logins look healthy and its orders were low from the start, so there is no fall to
  measure. A person reading the chart spots it at once.
- **False alarms come from rules shaped to the planted scenarios.**
  - The group billing rule fires on ordinary billing tickets in large groups.
  - The lead-user rule cannot tell a key person leaving from someone else taking over.
  - Refits with some staff still working look like fading logins.

## About the data

Every group, site, owner and number is made by a seeded generator
([docs/DATA.md](docs/DATA.md)). Synthetic data was used for two reasons. Real rollout data
belongs to real customers and cannot be published. And a generator knows the truth, which
sites stall and on what day, so the detector can be scored against it.

What that means for the results:

- **They show the method works on these patterns, not that it works on a real rollout.**
  Real stalls will be messier and more varied.
- **The development scores are an upper bound.** The detector was tuned on data from the
  same generator it was developed against. That is why it was frozen and then tested on
  held-out scenarios built from failure stories the owner wrote separately.
- **The held-out stories came from experience, in general terms.** They contain no real
  names, records or figures ([heldout/STORIES.md](heldout/STORIES.md)).

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and `make`. On Windows, use
`powershell -File make.ps1 <target>` instead of `make <target>`.

```
git clone https://github.com/tomblackman22-lgtm/customer-rollout-tracker && cd customer-rollout-tracker
make check       # lint, tests, scans and the figure check
make reproduce   # rebuild the data, models, results and dashboard; fails if anything differs
```

None of this needs an API key, and nothing goes over the network after the install. The
stored model replies in `runs/` are re-checked for free. An API key in
`ROLLOUT_ANTHROPIC_KEY` is needed only to write new model summaries
(`rollout review --model`) or to run `make preflight`.

## How this was built

**Claude Code** (Anthropic's coding agent) wrote all of the code, the SQL, the tests, the
docs and the dashboard. It also drafted the plan and ran every test. It chose every number
that turns a held-out story into data, and wrote them down before any held-out data
existed.

**The owner** (the person behind this repo):

- wrote the brief, with the three hypotheses, the rules and the nine phases;
- approved the plan, which fixes the metric and stall definitions, and the blind-marking
  method before any results existed;
- wrote the eight held-out failure stories from experience after the detector was frozen,
  and gave context that changed three of Claude's readings of them;
- marked the 5-timeline blind trial. The main 30 timelines were marked by an AI assistant
  from screenshots, with the owner reviewing each call and changing those they disagreed
  with ([heldout/MARKING.md](heldout/MARKING.md));
- approved each phase before it was merged.

Decisions, and the reasoning behind them, are logged in
[docs/DECISIONS.md](docs/DECISIONS.md). Every model call is costed in
[docs/COSTS.md](docs/COSTS.md).

## Limits, and what I would do next

Limits:

- Synthetic data only, from one generator, and some rules mirror the scenarios it plants.
- Five held-out seeds and eight stories: enough to show the gaps, not to rank fixes.
- The summary check knows whether a number is in the figures, not whether it is attached
  to the right one. All 46 model summaries (36 in the full run, 10
  in the trial before it) were also read by hand, and none had a wrong
  number.
- Most of the blind marks were made by an AI assistant under review, not by a rollout
  manager working alone.

Next:

1. Build a second detector version for early stalls and small silent sites, and judge it
   on fresh held-out seeds, keeping the `detector-v1` result as it is.
2. List "no data from this site" as its own item to check, instead of switching rules off.
3. Have the model cite the field behind each number, so the check is exact.
4. Run it on real, anonymised rollout data before trusting any threshold.

Other ideas are in [docs/IDEAS.md](docs/IDEAS.md). How a team would use the tracker day to
day is in [docs/PLAYBOOK.md](docs/PLAYBOOK.md).

## Checks

```
make check                      # lint, tests, personal-data scan, commit identity, figure check
powershell -File make.ps1 check # the same on Windows
```

CI runs these on every push, plus the secret scan and `make reproduce`. Every percentage
and money figure in this README and in `docs/` carries a hidden tag naming its source, and
the figure check fails the build if one does not match.

## Licence

MIT; see [LICENSE](LICENSE).
