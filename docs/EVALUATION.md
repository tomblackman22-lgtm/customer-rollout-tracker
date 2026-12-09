# Evaluation

How the at-risk detector is measured, how it was developed, and what it scores on the
development data. All data is synthetic; see [DATA.md](DATA.md). The held-out test, on
data and stories the detector had never seen, is in [HELDOUT.md](HELDOUT.md).

## What is scored

A site **stalls** if it meets the definition in [DATA.md](DATA.md): ordering below a
quarter of its expected rate for 28 days with no recovery, or no onboarding progress for
30 days with go-live far past plan. The **stall date** is the first day of that low window,
or the day after the last milestone. The generator writes these labels to a ground-truth
file. Only the evaluation code (`src/rollout/evaluation/`) reads it; tests check that
the tracker never does.

The detector flags sites day by day. Only a site's **first flag** counts, and the unit is
the site, not the site-day:

- **Caught**: a stalling site whose first flag falls between
  60<!-- src: config.yaml#scoring.earliest_useful_days --> days before and
  28<!-- src: config.yaml#scoring.latest_useful_days --> days after its stall date. Earlier
  is too early to act on; later is too late to help. A site flagged by noise a year before
  it stalls counts as a miss.
- **Correct**: the share of flagged sites that were stalling and caught.
- **Warning**: stall date minus first flag date, for caught sites. Positive means the
  flag came before the stall date; -14 means two weeks after it.
- Sites whose outcome cannot be known by the end of the data ("undecided") are left out.

Each measure is computed per seed, then given as the mean, with the range across the five
development seeds where shown. The targets are H1: catch at least
80%<!-- src: config.yaml#hypotheses.h1.recall_min pct --> with at least
70%<!-- src: config.yaml#hypotheses.h1.precision_min pct --> of flags correct; H2: a median
warning at least 14<!-- src: config.yaml#hypotheses.h2.lead_days_min --> days earlier than
the baseline.

## No hindsight

The detector works from `site_day_features`: one row per site per day, built in SQL from
what the team could have known that day. A milestone counts from the day it was
recorded, not the day it happened; go-live is known when its record arrives; a ticket is
open until the day it closes. `tests/test_point_in_time.py` rebuilds everything as of
three sample days, with all later records cut away, and checks the features for those days
are identical. Planting a look-ahead (counting milestones from when they happened) made all
three fail.

## The baseline

The rule a team without a tracker might use: flag a live site that has placed no orders
for 14<!-- src: config.yaml#baseline.no_orders_days --> days. It cannot see onboarding at
all, and it fires only once ordering has stopped completely.

## The detector

A set of rules over the daily features. A site is flagged on a day when any rule holds.
`detector-v1` is run `r21` below; its settings are in `runs/detector_runs.yaml`.

| Rule | Flags a site when | Aimed at |
|---|---|---|
| Low rate | Orders over 28 days are below half the usual level for its size on the same dates (so a seasonal dip shared by every site does not count) **and** below 60%<!-- src: runs/detector_runs.yaml#12.set.rules.low_rate.and_trend_below pct --> of its own recent rate, for 7 days in a row. Only after 56 days live, and only for sites expecting 5+ orders a week. | Fading orders |
| Login drop | Logins in the last 14 days are below half the 28 days before, for 7 days in a row, after 56 days live. | Slow fades, quiet groups |
| Champion gone | The most active user (8+ login days in the four weeks before) has not logged in for 14 days. | A key person leaving |
| Ticket burst | 3+ high-severity tickets opened in 14 days. | Ticket storms |
| Group billing | Billing tickets at half or more of a group's live sites (and at least 3) within 14 days. | A whole group going quiet |
| Onboarding stuck | Not live, and no new milestone for 28 days. | Onboarding that has stopped |

Two conditions switch rules off. A `notice` ticket in the last 28 days (the site warned of
a planned closure) switches off the order, login and champion rules. A complete silence,
no logins and no orders from anyone for 7+ days in the last 28, switches off the login and
champion rules: total silence looked like a closure or a broken data feed, while every
planted stall faded with some activity left.

## Development runs

Every change was planned, with its expected effect written down, before it was run
(`runs/detector_runs.yaml`). Each run differs from the one before in one respect. Results
for every run are in `results/dev_runs/`. CI regenerates the data on Linux, reruns every
run, and fails if any results file changes.

Figures are means over the five development seeds. Warning is in days; negative means after
the stall date.

| Run | What changed | Caught | Correct | Median warning (days) | Flagged sites |
|---|---|---|---|---|---|
| r00 | Baseline: flag a live site with no orders for 14 days | 19%<!-- src: results/dev_runs/summary.json#runs.0.recall.mean pct --> | 17%<!-- src: results/dev_runs/summary.json#runs.0.precision.mean pct --> | -21.4<!-- src: results/dev_runs/summary.json#runs.0.median_warning_days.mean --> | 58.4<!-- src: results/dev_runs/summary.json#runs.0.flagged_sites.mean --> |
| r01 | Add a low-rate rule: orders over 28 days below 50%<!-- src: runs/detector_runs.yaml#1.set.rules.low_rate.below pct --> of the site's expected rate | 33%<!-- src: results/dev_runs/summary.json#runs.1.recall.mean pct --> | 6%<!-- src: results/dev_runs/summary.json#runs.1.precision.mean pct --> | -0.3<!-- src: results/dev_runs/summary.json#runs.1.median_warning_days.mean --> | 290.8<!-- src: results/dev_runs/summary.json#runs.1.flagged_sites.mean --> |
| r02 | Low-rate rule compares the site with all live sites on the same dates (seasonal adjustment) | 46%<!-- src: results/dev_runs/summary.json#runs.2.recall.mean pct --> | 11%<!-- src: results/dev_runs/summary.json#runs.2.precision.mean pct --> | -17.2<!-- src: results/dev_runs/summary.json#runs.2.median_warning_days.mean --> | 218.2<!-- src: results/dev_runs/summary.json#runs.2.flagged_sites.mean --> |
| r03 | Low-rate rule waits until the site has been live 56 days (ramp-up is not a stall) | 66%<!-- src: results/dev_runs/summary.json#runs.3.recall.mean pct --> | 37%<!-- src: results/dev_runs/summary.json#runs.3.precision.mean pct --> | -18.3<!-- src: results/dev_runs/summary.json#runs.3.median_warning_days.mean --> | 92.6<!-- src: results/dev_runs/summary.json#runs.3.flagged_sites.mean --> |
| r04 | Add an onboarding rule: not live, no new milestone for 21 days, and past planned go-live | 92%<!-- src: results/dev_runs/summary.json#runs.4.recall.mean pct --> | 40%<!-- src: results/dev_runs/summary.json#runs.4.precision.mean pct --> | -19.7<!-- src: results/dev_runs/summary.json#runs.4.median_warning_days.mean --> | 118.8<!-- src: results/dev_runs/summary.json#runs.4.flagged_sites.mean --> |
| r05 | Add a login-drop rule: user logins in the last 14 days below 50%<!-- src: runs/detector_runs.yaml#5.set.rules.login_drop.below pct --> of the 28 days before | 92%<!-- src: results/dev_runs/summary.json#runs.5.recall.mean pct --> | 36%<!-- src: results/dev_runs/summary.json#runs.5.precision.mean pct --> | -14.2<!-- src: results/dev_runs/summary.json#runs.5.median_warning_days.mean --> | 132.0<!-- src: results/dev_runs/summary.json#runs.5.flagged_sites.mean --> |
| r06 | Add a champion rule: the most active user (8+ login days in the 28 days before) has not logged in for 14 days | 92%<!-- src: results/dev_runs/summary.json#runs.6.recall.mean pct --> | 36%<!-- src: results/dev_runs/summary.json#runs.6.precision.mean pct --> | -9.4<!-- src: results/dev_runs/summary.json#runs.6.median_warning_days.mean --> | 133.6<!-- src: results/dev_runs/summary.json#runs.6.flagged_sites.mean --> |
| r07 | Add a ticket rule: 3 or more high-severity tickets opened in 14 days | 92%<!-- src: results/dev_runs/summary.json#runs.7.recall.mean pct --> | 36%<!-- src: results/dev_runs/summary.json#runs.7.precision.mean pct --> | -3.6<!-- src: results/dev_runs/summary.json#runs.7.median_warning_days.mean --> | 134.0<!-- src: results/dev_runs/summary.json#runs.7.flagged_sites.mean --> |
| r08 | A notice ticket in the last 28 days (a planned closure) switches off the order and login rules | 92%<!-- src: results/dev_runs/summary.json#runs.8.recall.mean pct --> | 36%<!-- src: results/dev_runs/summary.json#runs.8.precision.mean pct --> | -3.6<!-- src: results/dev_runs/summary.json#runs.8.median_warning_days.mean --> | 134.0<!-- src: results/dev_runs/summary.json#runs.8.flagged_sites.mean --> |
| r09 | A notice ticket also switches off the champion rule | 92%<!-- src: results/dev_runs/summary.json#runs.9.recall.mean pct --> | 36%<!-- src: results/dev_runs/summary.json#runs.9.precision.mean pct --> | -3.6<!-- src: results/dev_runs/summary.json#runs.9.median_warning_days.mean --> | 133.0<!-- src: results/dev_runs/summary.json#runs.9.flagged_sites.mean --> |
| r10 | A rule must hold for 7 days in a row before the site is flagged | 89%<!-- src: results/dev_runs/summary.json#runs.10.recall.mean pct --> | 49%<!-- src: results/dev_runs/summary.json#runs.10.precision.mean pct --> | -17.2<!-- src: results/dev_runs/summary.json#runs.10.median_warning_days.mean --> | 93.6<!-- src: results/dev_runs/summary.json#runs.10.flagged_sites.mean --> |
| r11 | The 7-day persistence applies only to the ordering-rate and login rules; the others flag on the first day | 92%<!-- src: results/dev_runs/summary.json#runs.11.recall.mean pct --> | 44%<!-- src: results/dev_runs/summary.json#runs.11.precision.mean pct --> | -13.3<!-- src: results/dev_runs/summary.json#runs.11.median_warning_days.mean --> | 109.0<!-- src: results/dev_runs/summary.json#runs.11.flagged_sites.mean --> |
| r12 | The low-rate rule also needs orders to have fallen below 60%<!-- src: runs/detector_runs.yaml#12.set.rules.low_rate.and_trend_below pct --> of the site's own recent rate | 93%<!-- src: results/dev_runs/summary.json#runs.12.recall.mean pct --> | 47%<!-- src: results/dev_runs/summary.json#runs.12.precision.mean pct --> | -13.4<!-- src: results/dev_runs/summary.json#runs.12.median_warning_days.mean --> | 101.2<!-- src: results/dev_runs/summary.json#runs.12.flagged_sites.mean --> |
| r13 | Remove the 'no orders for 14 days' rule from the detector | 95%<!-- src: results/dev_runs/summary.json#runs.13.recall.mean pct --> | 52%<!-- src: results/dev_runs/summary.json#runs.13.precision.mean pct --> | -12.4<!-- src: results/dev_runs/summary.json#runs.13.median_warning_days.mean --> | 95.4<!-- src: results/dev_runs/summary.json#runs.13.flagged_sites.mean --> |
| r14 | The low-rate rule applies only to sites expecting 5 or more orders a week | 95%<!-- src: results/dev_runs/summary.json#runs.14.recall.mean pct --> | 57%<!-- src: results/dev_runs/summary.json#runs.14.precision.mean pct --> | -12.9<!-- src: results/dev_runs/summary.json#runs.14.median_warning_days.mean --> | 86.6<!-- src: results/dev_runs/summary.json#runs.14.flagged_sites.mean --> |
| r15 | The onboarding rule waits 28 days without a new milestone instead of 21 | 95%<!-- src: results/dev_runs/summary.json#runs.15.recall.mean pct --> | 64%<!-- src: results/dev_runs/summary.json#runs.15.precision.mean pct --> | -14.2<!-- src: results/dev_runs/summary.json#runs.15.median_warning_days.mean --> | 77.2<!-- src: results/dev_runs/summary.json#runs.15.flagged_sites.mean --> |
| r16 | The onboarding rule no longer waits for the planned go-live date to pass | 100%<!-- src: results/dev_runs/summary.json#runs.16.recall.mean pct --> | 67%<!-- src: results/dev_runs/summary.json#runs.16.precision.mean pct --> | -14.6<!-- src: results/dev_runs/summary.json#runs.16.median_warning_days.mean --> | 77.2<!-- src: results/dev_runs/summary.json#runs.16.flagged_sites.mean --> |
| r17 | A complete silence (no logins and no orders) of 7+ days in the last 28 switches off the login and champion rules | 98%<!-- src: results/dev_runs/summary.json#runs.17.recall.mean pct --> | 78%<!-- src: results/dev_runs/summary.json#runs.17.precision.mean pct --> | -14.4<!-- src: results/dev_runs/summary.json#runs.17.median_warning_days.mean --> | 65.2<!-- src: results/dev_runs/summary.json#runs.17.flagged_sites.mean --> |
| r18 | Add a billing rule: a billing ticket opened in the last 14 days | 79%<!-- src: results/dev_runs/summary.json#runs.18.recall.mean pct --> | 14%<!-- src: results/dev_runs/summary.json#runs.18.precision.mean pct --> | -3.1<!-- src: results/dev_runs/summary.json#runs.18.median_warning_days.mean --> | 304.2<!-- src: results/dev_runs/summary.json#runs.18.flagged_sites.mean --> |
| r19 | Remove the billing rule again (r18 flagged most healthy sites) | 98%<!-- src: results/dev_runs/summary.json#runs.19.recall.mean pct --> | 78%<!-- src: results/dev_runs/summary.json#runs.19.precision.mean pct --> | -14.4<!-- src: results/dev_runs/summary.json#runs.19.median_warning_days.mean --> | 65.2<!-- src: results/dev_runs/summary.json#runs.19.flagged_sites.mean --> |
| r20 | Add a group billing rule: billing tickets at 3 or more sites of the same group within 14 days | 64%<!-- src: results/dev_runs/summary.json#runs.20.recall.mean pct --> | 9%<!-- src: results/dev_runs/summary.json#runs.20.precision.mean pct --> | -12.1<!-- src: results/dev_runs/summary.json#runs.20.median_warning_days.mean --> | 349.8<!-- src: results/dev_runs/summary.json#runs.20.flagged_sites.mean --> |
| r21 | The group billing rule also needs billing tickets at half or more of the group's live sites | 100%<!-- src: results/dev_runs/summary.json#runs.21.recall.mean pct --> | 79%<!-- src: results/dev_runs/summary.json#runs.21.precision.mean pct --> | -0.6<!-- src: results/dev_runs/summary.json#runs.21.median_warning_days.mean --> | 65.8<!-- src: results/dev_runs/summary.json#runs.21.flagged_sites.mean --> |

What the log shows:

- **Seasonal adjustment and a settling period did the most for false alarms early on**
  (r01 to r03): raw rates flagged most sites at Christmas and during each site's ramp-up.
- **Leading signals bought the warning** (r05 to r07): logins, the most active user and
  ticket bursts move before orders do.
- **Blanket persistence cost too much warning** (r10): requiring every rule to hold for a
  week cut false alarms but delayed the leading signals; r11 kept it only for the noisy
  rules.
- **Two ideas failed and were reverted or reshaped**: a single billing ticket (r18) and a
  fixed count of billing tickets per group (r20) flagged hundreds of healthy sites, because
  billing tickets are common. Requiring half the group (r21) kept the signal.
- **Onboarding cannot be warned early** with these signals. A stuck onboarding looks
  exactly like a slow one until it has waited longer than slow sites ever do. Slow but
  healthy sites never went 28 days without a milestone; every stuck site went 40 or more.
  So the rule waits 28 days, and onboarding stalls are flagged about 27 days after their
  stall date, just inside the 28-day limit.

## Result on the development data

Baseline (`r00`) against `detector-v1` (`r21`). Source: `results/dev_evaluation.json`.

| Measure | Baseline | Detector |
|---|---|---|
| Caught | 19%<!-- src: results/dev_evaluation.json#across_seeds.baseline_recall.mean pct --> (10%<!-- src: results/dev_evaluation.json#across_seeds.baseline_recall.min pct --> to 27%<!-- src: results/dev_evaluation.json#across_seeds.baseline_recall.max pct -->) | 100%<!-- src: results/dev_evaluation.json#across_seeds.detector_recall.mean pct --> on every seed |
| Correct | 17%<!-- src: results/dev_evaluation.json#across_seeds.baseline_precision.mean pct --> (9%<!-- src: results/dev_evaluation.json#across_seeds.baseline_precision.min pct --> to 25%<!-- src: results/dev_evaluation.json#across_seeds.baseline_precision.max pct -->) | 79%<!-- src: results/dev_evaluation.json#across_seeds.detector_precision.mean pct --> (73%<!-- src: results/dev_evaluation.json#across_seeds.detector_precision.min pct --> to 84%<!-- src: results/dev_evaluation.json#across_seeds.detector_precision.max pct -->) |
| Median warning, days | -21.4<!-- src: results/dev_evaluation.json#across_seeds.baseline_median_warning_days.mean --> | -0.6<!-- src: results/dev_evaluation.json#across_seeds.detector_median_warning_days.mean --> (-7<!-- src: results/dev_evaluation.json#across_seeds.detector_median_warning_days.min --> to 4<!-- src: results/dev_evaluation.json#across_seeds.detector_median_warning_days.max -->) |

- **Extra warning (H2):** 20.8<!-- src: results/dev_evaluation.json#across_seeds.extra_warning_days.mean -->
  days on average, 14<!-- src: results/dev_evaluation.json#across_seeds.extra_warning_days.min -->
  to 26<!-- src: results/dev_evaluation.json#across_seeds.extra_warning_days.max --> by seed.
  The baseline only ever catches live stalls, so the two medians cover different sites. On
  the stalls both catch, the detector's flag came a median of
  29<!-- src: results/dev_evaluation.json#across_seeds.median_extra_warning_same_sites.mean -->
  days earlier.
- **Warning by stall type** (`r21`, median days): champion leaves
  5<!-- src: results/dev_runs/r21.json#across_seeds.median_warning_by_scenario.champion_leaves -->,
  ticket storm 6<!-- src: results/dev_runs/r21.json#across_seeds.median_warning_by_scenario.ticket_storm -->,
  quiet group 28<!-- src: results/dev_runs/r21.json#across_seeds.median_warning_by_scenario.group_quiet -->,
  slow fade -13<!-- src: results/dev_runs/r21.json#across_seeds.median_warning_by_scenario.slow_fade -->,
  onboarding -27<!-- src: results/dev_runs/r21.json#across_seeds.median_warning_by_scenario.onboarding_drift -->.
- **False alarms** over the five seeds: healthy sites
  23<!-- src: results/dev_runs/r21.json#across_seeds.false_alarms_by_scenario.healthy -->,
  planned closures 19<!-- src: results/dev_runs/r21.json#across_seeds.false_alarms_by_scenario.planned_closure -->
  (those without a notice ticket), temporary dips
  13<!-- src: results/dev_runs/r21.json#across_seeds.false_alarms_by_scenario.temporary_dip -->,
  slow onboarding 11<!-- src: results/dev_runs/r21.json#across_seeds.false_alarms_by_scenario.slow_onboarding -->,
  data gaps 3<!-- src: results/dev_runs/r21.json#across_seeds.false_alarms_by_scenario.data_gap -->,
  small steady sites 1<!-- src: results/dev_runs/r21.json#across_seeds.false_alarms_by_scenario.small_steady -->.

## How much to trust this

These are development results: the detector was tuned on these five seeds over 22 runs, so
they are an upper bound, not the test.

- **Several rules mirror the planted scenarios.** The notice-ticket, silence and
  group-billing rules each answer a pattern the generator was built with. If real stalls,
  or the owner's held-out stories, look different (a stall that goes silent overnight, a
  group that fades without billing tickets), these rules will miss them or fire wrongly.
- **The planted stalls are clear-cut.** Every stall ends well below a quarter of
  the expected rate. Borderline stalls were left for the held-out stories on purpose.
- **H2 depends on the mix of stall types.** Onboarding stalls are flagged late by
  construction, so a test set with more of them will show less extra warning.
- **The first-flag rule is strict.** One noisy flag months early turns a later stall into
  a miss, which is why persistence and settling periods matter so much here.

The held-out test ran `detector-v1` once, unchanged, on new seeds with the owner's own
stall and false-alarm stories, which were written after the detector was frozen. That is
the result the README reports; see [HELDOUT.md](HELDOUT.md).

## Reproduce

```
make data       # or: powershell -File make.ps1 data
make models
make evaluate   # every logged run, plus results/dev_evaluation.json
```
