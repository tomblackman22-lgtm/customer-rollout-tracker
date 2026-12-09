# The daily action list

For each owner and each day, the tracker lists the sites that need action, ranked, with
the reason in one line and a suggested next step. It is built from the frozen detector's
flags (`detector-v1`, run `r21`) and reads no ground truth. Code:
`src/rollout/tracker/actions.py`.

```
rollout actions --seed 101 --day 2026-03-02 --owner O2
Ben (O2), 2026-03-02: 1 site(s) need action
  1. S0178 (flagged since 2025-09-23): No onboarding progress for 28+ days. 4 orders a week
     expected. Book the next onboarding step with the site and agree a date.
```

## How the list is ranked

1. **New this week first.** Sites whose current run of flags began in the last 7 days come
   before sites flagged for longer. A site flagged for months stays on the list, marked
   "flagged since", but does not push new problems down.
2. **Then the most orders at stake.** Within each part, the site with the higher expected
   weekly orders comes first.
3. **Ties** go by site code.

When several rules flag a site, the reason and next step shown are those of the most
specific rule (for example, "lead user gone" before "ordering low"). Every reason is kept
on the item. The order of rules and the next step for each are fixed in the code
(`RULE_ORDER`, `NEXT_STEPS`) and tested.

The ranking is deterministic: the same flags always give the same list.

## Tests on hand-worked cases

`tests/test_actions.py` builds one owner's day by hand (five sites, with new, recent, old
and restarted flags, a tie and a site with two rules) and checks the exact order, the
"new" markers, the reason and next step chosen, that another owner's sites stay off the
list, and the one-line text. With the "new this week first" step removed, the ordering
tests fail.

## Results

`rollout evaluate-actions` (or `make actions`) writes `results/actions_evaluation.json`,
on the held-out seeds (101 to 105) and, for comparison, the development seeds. Mean
across five seeds, range in brackets.

A flag day is counted **right** here if the site has stalled by then or stalls within the
next 60 days. This is wider than the detector's caught-in-time window: a site that
stalled months ago is no longer an early warning, but it still needs action.

| | Held-out | Development |
|---|---|---|
| Flagged sites in their owner's top ten, on each flagged day | 99.9%<!-- src: results/actions_evaluation.json#heldout.across_seeds.top_ten_share.mean pct --> (99.7%<!-- src: results/actions_evaluation.json#heldout.across_seeds.top_ten_share.min pct --> to 100%<!-- src: results/actions_evaluation.json#heldout.across_seeds.top_ten_share.max pct -->) | 97.9%<!-- src: results/actions_evaluation.json#development.across_seeds.top_ten_share.mean pct --> |
| The same, on the first day of each run of flags | 100%<!-- src: results/actions_evaluation.json#heldout.across_seeds.top_ten_share_new_flags.mean pct --> | 98.5%<!-- src: results/actions_evaluation.json#development.across_seeds.top_ten_share_new_flags.mean pct --> |
| Real problems in the top three on the day first flagged | 99.5%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_action_list.mean pct --> (97.3%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_action_list.min pct --> to 100%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_action_list.max pct -->) | 90.8%<!-- src: results/actions_evaluation.json#development.across_seeds.new_real_in_top3_action_list.mean pct --> |
| The same, ranked by size only | 83.3%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_size_only.mean pct --> | 63.6%<!-- src: results/actions_evaluation.json#development.across_seeds.new_real_in_top3_size_only.mean pct --> |
| The same, in site-code order (no ranking) | 77.1%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_site_code.mean pct --> | 58.3%<!-- src: results/actions_evaluation.json#development.across_seeds.new_real_in_top3_site_code.mean pct --> |
| Right flags in the top three, on days with more than three items | 95.3%<!-- src: results/actions_evaluation.json#heldout.across_seeds.right_share_top3_action_list.mean pct --> | 98.7%<!-- src: results/actions_evaluation.json#development.across_seeds.right_share_top3_action_list.mean pct --> |
| The same, ranked by size only | 97.7%<!-- src: results/actions_evaluation.json#heldout.across_seeds.right_share_top3_size_only.mean pct --> | 99.2%<!-- src: results/actions_evaluation.json#development.across_seeds.right_share_top3_size_only.mean pct --> |

**The top-ten figure says little on its own.** Owners' lists are short: a median of
1.8<!-- src: results/actions_evaluation.json#heldout.across_seeds.list_length_median.mean --> sites a day on held-out data, and never more than
12<!-- src: results/actions_evaluation.json#heldout.across_seeds.list_length_max.max -->. Only 6 of 4,938 owner-days with any action had more than
ten sites. So nearly every flag is in the top ten whatever the order. The brief's
measure is reported as asked, but the ranking is better judged by the rows below it.

**What "new this week first" buys, and what it costs.** It puts almost every real problem
in the owner's top three on the day it is first flagged, against 83%<!-- src: results/actions_evaluation.json#heldout.across_seeds.new_real_in_top3_size_only.mean pct -->
when ranking by size alone. The cost is that new flags include the detector's false
alarms, which tend to be short-lived, so on busy days slightly fewer of the top three are
right: 95%<!-- src: results/actions_evaluation.json#heldout.across_seeds.right_share_top3_action_list.mean pct --> against 98%<!-- src: results/actions_evaluation.json#heldout.across_seeds.right_share_top3_size_only.mean pct -->.
For an owner, seeing a new real problem on day one matters more than a two-point
difference in how many of the top three are right, so the order stays.

**Why the "right" share is high when the detector's precision was 44%<!-- src: results/heldout_evaluation.json#across_seeds.detector_precision.mean pct -->.** The detector's
precision counts sites; this counts site-days. A stalled site stays flagged for weeks or
months, while most false alarms (group billing, a takeover, a refit) last days. So most
flagged days are on real problems even though many flagged sites are not.

## Rules are not weighted

Before settling the ranking, each rule's share of right flag days was measured on the
development seeds only (`rollout evaluate-actions` also writes
`results/action_rule_precision.json`). Every rule came out between
97%<!-- src: results/action_rule_precision.json#rules.ticket_burst.precision pct --> and 100%<!-- src: results/action_rule_precision.json#rules.group_billing.precision pct -->, so
weighting by rule would not change the order. It would also have carried the group
billing rule's perfect development score into the ranking, although on held-out data
every group billing flag was a false alarm (`docs/HELDOUT.md`). So the ranking uses size
and newness only.

## Limits

- The list can only be as good as the frozen detector's flags. Sites the detector misses
  (`docs/HELDOUT.md`) never reach a list.
- The next steps are fixed text per rule. They are reasonable first moves, not advice
  tested against outcomes: the synthetic data has no record of what owners did.
- Lists are short because each owner looks after under a hundred sites and flags are rare. A
  larger book per owner would make the ranking matter more, and the top-ten measure mean
  more.
