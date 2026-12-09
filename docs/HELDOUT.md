# The held-out test

The frozen detector (`detector-v1`, run `r21`) and the baseline (`r00`) were each run
once on five held-out seeds (101 to 105), generated only after the detector was tagged.
One command produces every figure here: `rollout evaluate-heldout` (or `make heldout`),
which writes `results/heldout_evaluation.json`.

## Who did what

- **The owner** wrote the eight failure stories, in general terms from his own experience
  (`heldout/STORIES.md`). He reviewed Claude's reading of them against what he has seen
  of real rollouts and gave general context that changed three readings. No real names,
  records or figures came into the repo.
- **Claude** chose every number that turns a story into data, wrote them down before any
  held-out data existed (`heldout/READING.md`), built the scenarios
  (`src/rollout/generator/heldout.py`) and ran the test.
- **Blind marking:** the owner marked the 5-timeline trial himself. The 30-timeline main
  pack was marked by an AI assistant from screenshots, with the owner reviewing each call
  and changing those he disagreed with (`heldout/MARKING.md`, "Who marked").

The tracker code and run settings are checked against the `detector-v1` tag before the
test runs, and the result records it (`detector_code_matches_tag`).

## Results

Mean across the five seeds, with the range in brackets. Development figures are on the
seeds the detector was tuned on, for comparison.

| | Held-out | Development |
|---|---|---|
| Detector recall | 61%<!-- src: results/heldout_evaluation.json#across_seeds.detector_recall.mean pct --> (52%<!-- src: results/heldout_evaluation.json#across_seeds.detector_recall.min pct --> to 70%<!-- src: results/heldout_evaluation.json#across_seeds.detector_recall.max pct -->) | 100%<!-- src: results/dev_evaluation.json#across_seeds.detector_recall.mean pct --> |
| Detector precision | 44%<!-- src: results/heldout_evaluation.json#across_seeds.detector_precision.mean pct --> (37%<!-- src: results/heldout_evaluation.json#across_seeds.detector_precision.min pct --> to 62%<!-- src: results/heldout_evaluation.json#across_seeds.detector_precision.max pct -->) | 79%<!-- src: results/dev_evaluation.json#across_seeds.detector_precision.mean pct --> |
| Baseline recall | 23%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_recall.mean pct --> (14%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_recall.min pct --> to 34%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_recall.max pct -->) | 19%<!-- src: results/dev_evaluation.json#across_seeds.baseline_recall.mean pct --> |
| Baseline precision | 27%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_precision.mean pct --> (14%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_precision.min pct --> to 46%<!-- src: results/heldout_evaluation.json#across_seeds.baseline_precision.max pct -->) | 17%<!-- src: results/dev_evaluation.json#across_seeds.baseline_precision.mean pct --> |
| Extra warning over the baseline, days | -6.7<!-- src: results/heldout_evaluation.json#across_seeds.extra_warning_days.mean --> (-9.5<!-- src: results/heldout_evaluation.json#across_seeds.extra_warning_days.min --> to -1.0<!-- src: results/heldout_evaluation.json#across_seeds.extra_warning_days.max -->) | 20.8<!-- src: results/dev_evaluation.json#across_seeds.extra_warning_days.mean --> |

**H1 is not met.** The target was recall of at least 80%<!-- src: config.yaml#hypotheses.h1.recall_min pct -->
and precision of at least 70%<!-- src: config.yaml#hypotheses.h1.precision_min pct -->. Both fall short.

**H2 is not met.** The target was a median of at least 14<!-- src: config.yaml#hypotheses.h2.lead_days_min -->
more days of warning than the baseline. On median warning across all caught sites the
detector is later, because it catches many sites the baseline never catches, and catches
them late. On the sites both catch, the detector is earlier by a median of
8.0<!-- src: results/heldout_evaluation.json#across_seeds.median_extra_warning_same_sites.mean --> days (range
2.0<!-- src: results/heldout_evaluation.json#across_seeds.median_extra_warning_same_sites.min --> to 14.0<!-- src: results/heldout_evaluation.json#across_seeds.median_extra_warning_same_sites.max -->),
still short of the target.

The detector still beats the baseline clearly on recall and modestly on precision. The
drop from the development figures is the overfitting risk named in Phase 3, now measured.

## By story (detector, all five seeds)

| Story | Sites | Stalled | Caught | Flagged |
|---|---|---|---|---|
| 1. Champion leaves | 32 | 31 | 30 | 31 |
| 1. Champion leaves, someone takes over (not a stall) | 18 | 0 | 0 | 18 |
| 2. Integration never connected | 50 | 50 | 50 | 50 |
| 3. Head office signed, site didn't | 30 | 30 | 0 | 25 |
| 4. Bad first fortnight | 30 | 30 | 10 | 30 |
| 5. Change of ownership | 15 | 15 | 5 | 7 |
| 6. Closed for a refit (not a stall) | 30 | 0 | 0 | 10 |
| 7. One login, whole team (not a stall) | 50 | 0 | 0 | 5 |
| 8. Noisy starter (not a stall) | 30 | 0 | 0 | 3 |

Source: `by_story.detector` in `results/heldout_evaluation.json`. Healthy sites took a further 38 false alarms
(`detector_detail.false_alarms_by_scenario`).

## Stalled sites the detector missed, and why

Source: `why_missed` and `detector_missed` in `results/heldout_evaluation.json`.

- **Stories 3 and 4 stall within days of go-live; the ordering rule waits 56 days.**
  By the stall definition these sites stall almost as soon as they go live (median
  7.5 days after go-live for Story 3, the day of go-live for Story 4). The frozen ordering
  rule only looks at sites live for 56 days or more, so it flags them well after the
  28-day useful window. All 20 missed Story 4 sites and 25 of the 30 Story 3 sites were
  flagged too late. On development data, stalls this early came from onboarding
  scenarios that other rules caught, so the gap never showed.
- **Small sites that stop dead have no rule left.** 8 of the 10 missed Story 5 sites
  (and the one missed Story 1 site) were never flagged at all. All of them expect fewer
  than 5 orders a week, below the ordering rule's size cut-off. The "no orders" rule was
  switched off in development, and a complete silence switches off the login and lead-user
  rules, which were tuned that way to spare planned closures.
- **Story 3's healthy logins hide it, and its own trend never drops.** 5 Story 3 sites
  were never flagged. Logins stay normal, so only ordering rules can see it. The ordering
  rule also needs the site to be below its own recent rate, but a Story 3 site is low from
  its first weeks, so by the time it has 56 days of history there is no fall to measure.

## False alarms, and why

Source: `detector_false_alarms` in `results/heldout_evaluation.json`.

- **The group billing rule fires on healthy groups.** 17 healthy sites (and 4 story sites)
  were flagged because ordinary billing tickets reached 3 or more sites of a large group
  within 14 days. In development the rule matched a planted billing dispute; the held-out
  data has none, so every one of these flags is false. This is the clearest case of a rule
  shaped to a planted scenario.
- **The lead-user rule cannot tell Story 1's takeover from the stall.** All 18 takeover
  sites were flagged when the lead user left, which the owner's Story 7 predicted.
- **Refits look like stalls to the login rules.** 10 of 30 refit sites were flagged,
  all of them reduced-capacity dips, where some users keep logging in, so the
  silence rule that spares full closures does not apply.

## Blind marking

Thirty held-out timelines were cut off at a set date and marked without the truth
(`heldout/MARKING.md`). Of the 12 truly at risk, the owner-reviewed assistant caught 10
(recall 83%<!-- src: results/marking_main.json#assistant.recall pct -->, precision 67%<!-- src: results/marking_main.json#assistant.precision pct -->), the detector 4
(recall 33%<!-- src: results/marking_main.json#detector.recall pct -->, precision 80%<!-- src: results/marking_main.json#detector.precision pct -->) and the baseline
none. Most of the gap is Story 3: a person reading the charts sees a team that logs in but
does not order, which the frozen rules cannot. Source: `results/marking_main.json`.

## What this does not change

The detector stays frozen. Any fix for the gaps above is a new version, built and reported
separately, and judged on fresh held-out seeds, not these.
