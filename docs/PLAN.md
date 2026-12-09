# Plan

Phase 0 proposal, written before any feature code, for the owner to approve. Once
approved, the definitions here move into `docs/DATA.md`, `docs/METRICS.md` and
`docs/EVALUATION.md` as each phase builds them. All data is synthetic.

## 1. Setting

A software product, "the platform", is rolled out to the sites of customer groups. Each
site goes through onboarding, goes live, and then places orders through the platform. An
implementation team of five owners looks after the sites.

Every name is invented. Groups have codes such as `G07` with made-up names. Sites have
codes such as `S0142`. Owners have invented first names. Nothing comes from a real company.

The rollout grows the way real ones do: one pilot site first, then a few early groups, then
waves of sites until about 400 sites are under contract by month 18.

## 2. Data model

The generator writes raw tables, one CSV each, per seed. Ground truth goes to a separate
folder that only the evaluation code reads.

```mermaid
erDiagram
    GROUPS ||--o{ SITES : has
    OWNERS ||--o{ SITES : looks_after
    SITES ||--o{ MILESTONES : records
    SITES ||--o{ USERS : has
    USERS ||--o{ LOGINS : makes
    SITES ||--o{ ORDERS : places
    SITES ||--o{ TICKETS : raises

    GROUPS { string group_id string name string segment date contract_signed }
    OWNERS { string owner_id string name }
    SITES { string site_id string group_id string owner_id string size_band int expected_weekly_orders date planned_go_live }
    MILESTONES { string event_id string site_id string milestone date occurred_on timestamp recorded_at }
    USERS { string user_id string site_id date invited_on string role }
    LOGINS { string user_id string site_id date day }
    ORDERS { string order_id string site_id string user_id timestamp placed_at int lines }
    TICKETS { string ticket_id string site_id timestamp opened_at timestamp closed_at string category string severity }
```

- **Milestones**, in order: contract signed, account set up, users invited, training
  completed, integration connected, go-live. First order and weekly ordering come from the
  orders table, not from milestone records.
- **Segment**: a few large multi-site groups and many independents (single sites or small
  groups). About 25 groups.
- **Size band** sets each site's expected order rate, so a small site ordering twice a week
  can be healthy while a large one doing the same is not.
- **Mess** built in on purpose: milestones recorded late or not at all, duplicate milestone
  and order records, seasonal dips in ordering, planned closures, and sites that are slow
  but healthy.
- **Ground truth** (`data/truth/<seed>/truth.json`): for each site, the scenario it was
  given, whether it stalls, the stall date, and why. It is never read by the tracker.

Code is split so the rule "the tracker never reads ground truth" can be tested:
`rollout.generator` writes data, `rollout.tracker` reads only the raw tables, and
`rollout.evaluation` is the only module that opens the truth folder. A test checks that no
tracker module refers to the truth path, and runs the tracker with the truth folder absent.

## 3. Metric definitions

Each becomes a SQL model in Phase 2, with a hand-worked test case.

| Metric | Plain-English definition |
|---|---|
| Go-live date | The first recorded go-live milestone for the site. Duplicates are ignored. |
| Days to go-live | Days from contract signed to go-live. |
| Live site | A site with a go-live date on or before the day in question. |
| Activated | Live, and in some 7-day window at least 3 different users logged in and at least one order was placed. The activation date is the first day this is true. |
| Time to first order | Days from go-live to the site's first order. Sites with no order yet are reported as "not yet", never as zero. |
| Weekly active site | A live site that placed at least one order and had at least 2 users log in during the week (Monday to Sunday). |
| Order rate vs expected | Orders in the last 28 days divided by what the site's size band expects for 28 days. |
| Retention at week N | Of the sites live for at least N weeks, the share that were weekly active in their Nth week after go-live. Reported for weeks 4, 8 and 12. |

## 4. What "stalled" means (ground truth)

A site stalls in one of two ways. The generator decides which sites stall and when, and
writes the date at which the definition below is first met in its clean event stream
(before any mess is added).

- **Stalled after go-live.** The site's orders over a 28-day window fall below
  25%<!-- src: config.yaml#stall_definition.live.low_share pct --> of its expected rate,
  and do not recover in the 28 days after. Planned closures do not count. The stall date is
  the first day of that low window, which is the point the site effectively stopped.
- **Stalled in onboarding.** Before go-live, the site reaches no new milestone for 30 days,
  and go-live is either more than 45 days past plan or never happens. The stall date is the
  day after its last milestone.

**Scoring a flag.** A stalling site counts as caught if its first flag falls between 60 days
before and 28 days after the stall date. Earlier than that is too early to act on; later
is too late to help. Measures, each per seed and then as a mean and range across seeds:

- **Caught**: the share of stalling sites caught (H1 target at least
  80%<!-- src: config.yaml#hypotheses.h1.recall_min pct -->).
- **Correct**: the share of flagged sites that were stalling and caught in that window
  (H1 target at least 70%<!-- src: config.yaml#hypotheses.h1.precision_min pct -->).
- **Days of warning**: stall date minus first flag date, for each caught site. H2 compares
  the median for the detector and the baseline (target at least 14 days more warning).

The counting unit is the site, not the site-day, so a site flagged on ten consecutive days
counts once.

## 5. Signals the detector may use

Only what the tracker can see in the raw tables, as of the day being scored. Nothing
from the future, and nothing from ground truth.

1. Milestone slippage: days late against the planned go-live, and days since the last
   milestone.
2. Invited users who never logged in, and the share of users active in the last 14 days.
3. Login trend: active users in the last 14 days against the site's own previous 28 days.
4. Champion loss: the most active user at the site stops logging in.
5. Order rate against expected, and against the site's own recent rate.
6. Seasonal adjustment: the site's order rate compared with all live sites on the same
   dates, so a dip everyone has is not flagged.
7. Support tickets: a spike in volume, high-severity tickets, or tickets left open a long
   time, especially integration tickets.
8. Group spread: other sites in the same customer group already flagged.

Each signal is added or tuned one run at a time in Phase 3, and every run is logged.

## 6. Development scenarios

Stalls and false alarms the development data will contain. The full list, with how each is
generated, goes in `docs/DATA.md` in Phase 1. The held-out scenarios come from the owner's
stories in Phase 4 and are not designed by Claude.

- Stalls: onboarding drift (milestones slow down, then stop), integration never connected,
  champion leaves after go-live, slow fade in ordering, abrupt stop after a burst of
  support tickets, a whole group going quiet.
- False alarms: seasonal dips, planned closures, small sites that order rarely but steadily,
  gaps in the event data, duplicate records.

## 7. Blind marking method (Phase 4)

**Recommended: a one-file local page.** `tools/mark.html` opens from the file system with no
network. It shows one site timeline at a time: milestones, logins, orders and tickets up to
a cut-off date, with the site code replaced by a random label. The owner answers "at risk"
or "not at risk" and gives a confidence from 1 to 3. Marks are kept in the browser while
working and exported as one JSON file at the end, which goes into the repo unchanged. The
page holds no ground truth, so it cannot reveal the answers.

The alternative is a fixed chat template, with each timeline pasted as text and the owner
replying with a mark. It needs no new code, but timelines as text are hard to read, and
copying 30 marks out of chat invites mistakes. The page is the better test of judgement
and gives a cleaner record.

## 8. How documents stay honest

Every percentage or money figure in the README and `docs/` carries a source tag pointing
at a results or config file, and CI fails if the figure and the file disagree.
`docs/COSTS.md` is generated from the ledger of paid calls and checked the same way. This
runs from Phase 0, as this page shows.
