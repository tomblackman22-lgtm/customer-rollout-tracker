# Metrics

How the tracker turns the raw tables into rollout metrics. All data is synthetic; see
[DATA.md](DATA.md). The SQL is in `src/rollout/tracker/sql/` and runs in file-name order.
Build every development seed with `rollout models` (or `make models`).

## How the models are built

Three layers, each a plain `.sql` file:

1. **Staging** (`01_staging.sql`): tidy copies of the raw tables. Duplicate order and
   milestone records are removed here, once, so later models can trust the counts.
2. **Site status and the daily table** (`02_site_status.sql`, `03_site_days.sql`): one row
   per site, then one row per site per day from the site's contract date to the as-of date.
3. **Metrics** (`04_site_weeks.sql`, `05_site_metrics.sql`, `06_retention.sql`).

**As-of date.** Every model is built as of one day, by default the last day of the data
(5 July 2026). Only records that existed by then are used: a milestone counts from the
day it was *recorded*, not the day it happened, because that is when the team would have
known. Orders, logins and tickets have no separate recording time, so they count from the
day they happened. Phase 3 rebuilds the same SQL as of earlier days, so the detector never
sees the future.

**Only activity after go-live counts** towards activation, weekly activity and retention.
A user who logged in during training has not shown the site is using the platform.

## Definitions

Each metric has a hand-worked test in `tests/test_models.py`: four invented sites, as of
Sunday 2 March 2025, with every expected value worked out by hand from the rows. A test
(`tests/test_metric_docs.py`) checks that every row of this table names a real model
column and a real test.

| Metric | Plain-English definition | Model | Column | Test |
|---|---|---|---|---|
| Go-live date | The site's recorded go-live milestone. A duplicate record is ignored. If no go-live was recorded but the site has orders, the first order date stands in, marked "inferred". | `site_status` | `go_live` | `test_go_live_date_ignores_duplicates_and_unrecorded_milestones` |
| Days to go-live | Days from contract signed to a recorded go-live. Contract signed is the site's own milestone, or its group's contract date if the site has none. Not given for an inferred go-live. | `site_metrics` | `days_to_go_live` | `test_days_to_go_live` |
| Live site | A site whose go-live date is on or before the day in question. | `site_days` | `is_live` | `test_live_site` |
| Activated | Live, and in some 7-day window at least 3 different users logged in and at least one order was placed, counting only activity on or after go-live. The activation date is the last day of the first such window. | `site_metrics` | `activation_date` | `test_activation_needs_three_users_after_go_live` |
| Time to first order | Days from a recorded go-live to the site's first order on or after it. A site with no order yet is "not yet", never zero. | `site_metrics` | `days_to_first_order` | `test_time_to_first_order` |
| Weekly active site | For a calendar week (Monday to Sunday) that has ended, in which the site was live by the Sunday: at least 1 order and at least 2 different users logged in. | `site_weeks` | `weekly_active` | `test_weekly_active_site` |
| Order rate vs expected | Orders in the 28 days to the day in question, divided by 4 times the site's expected weekly orders. Given only once the site has been live for 28 days. | `site_days` | `order_rate_vs_expected` | `test_order_rate_vs_expected` |
| Retention at week N | Of the sites whose Nth week after go-live (days 7(N-1) to 7N-1 after go-live) has ended, the share that were weekly active in that week. For weeks 4, 8 and 12. | `retention` | `retention_share` | `test_retention` |

`site_metrics.first_order_status` says why time to first order is blank: "not live",
"go-live not recorded" or "not yet".

## Results on the development data

As of 5 July 2026, across the five development seeds (mean, with the range in brackets).
Source: `results/metrics_summary.json`.

- **Sites live:** 382.2<!-- src: results/metrics_summary.json#across_seeds.live_sites.mean --> of
  398.6<!-- src: results/metrics_summary.json#across_seeds.sites.mean --> on average. About
  16.4<!-- src: results/metrics_summary.json#across_seeds.not_live_sites.mean --> per seed are
  not live; these are the onboarding stalls planted in the data.
- **Go-live inferred** from the first order because the milestone was never recorded:
  7.2<!-- src: results/metrics_summary.json#across_seeds.go_live_inferred.mean --> sites per seed
  (3<!-- src: results/metrics_summary.json#across_seeds.go_live_inferred.min --> to
  12<!-- src: results/metrics_summary.json#across_seeds.go_live_inferred.max -->).
- **Median days to go-live:** 31.6<!-- src: results/metrics_summary.json#across_seeds.median_days_to_go_live.mean -->.
- **Median time to first order:** 5<!-- src: results/metrics_summary.json#across_seeds.median_days_to_first_order.mean -->
  days, and the same median from go-live to activation.
- **Activated:** 98.9%<!-- src: results/metrics_summary.json#across_seeds.activated_share_of_live.mean pct -->
  of live sites.
- **Weekly active in the last full week:**
  94.3%<!-- src: results/metrics_summary.json#across_seeds.weekly_active_share_last_week.mean pct -->
  of live sites.
- **Retention:** week 4
  98.4%<!-- src: results/metrics_summary.json#across_seeds.retention.week_4.mean pct -->,
  week 8 98.2%<!-- src: results/metrics_summary.json#across_seeds.retention.week_8.mean pct -->,
  week 12 97.6%<!-- src: results/metrics_summary.json#across_seeds.retention.week_12.mean pct -->.
- **Median order rate vs expected** by size band: large
  0.941<!-- src: results/metrics_summary.json#across_seeds.median_order_rate_vs_expected_by_band.L.mean -->,
  mid 0.936<!-- src: results/metrics_summary.json#across_seeds.median_order_rate_vs_expected_by_band.M.mean -->,
  small 0.669<!-- src: results/metrics_summary.json#across_seeds.median_order_rate_vs_expected_by_band.S.mean -->.
- **Below a quarter of expected** on the last day:
  35.6<!-- src: results/metrics_summary.json#across_seeds.sites_below_quarter_of_expected.mean -->
  sites per seed.
- **Duplicates removed:**
  794.2<!-- src: results/metrics_summary.json#across_seeds.duplicate_orders_removed.mean --> order
  records and 72.2<!-- src: results/metrics_summary.json#across_seeds.duplicate_milestones_removed.mean -->
  milestone records per seed.

## What these numbers say

- **Activation, weekly activity and retention are nearly flat.** Almost every live site
  clears them, because one order and two users a week is a low bar and most stalls in the
  data come months after go-live, well past week 12. They describe adoption, but they will
  not pick out stalling sites. The detector in Phase 3 has to lean on order rate against
  expected, logins and milestones instead.
- **Small sites sit lower against expected.** Their median is pulled down by the planted
  "small and steady" sites, which order rarely but regularly by design. A fixed threshold on
  order rate would flag these healthy sites, so Phase 3 should compare a site with its own
  history as well as with its size band.
- **Order rate vs expected is the one metric that moves with stalls.** The count of sites
  below a quarter of expected on the last day is close to the number of live stalls in
  [DATA.md](DATA.md). That is after the event, though; the test in Phase 3 is how early a
  site can be flagged.
