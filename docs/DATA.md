# Data

**All data in this project is synthetic.** It is produced by a seeded generator
(`src/rollout/generator/`) and describes no real company, customer, site or person.

```
rollout generate              # the five development seeds, plus results/data_summary.json
rollout generate --seeds 7    # any other seed
```

Each seed writes eight CSV tables and a manifest to `data/raw/seed_<n>/`, and the ground
truth to `data/truth/seed_<n>/truth.json`. Data files are not committed: they are rebuilt
exactly from the seed (about a second per seed). The manifest records each file's SHA-256
hash, and a test checks that two runs of the same seed give byte-identical files,
ground truth included.

## The setting

A software product, "the platform", is rolled out to the sites of customer groups. Each
site is onboarded, goes live, and then places orders through the platform. Five owners
in the implementation team look after the sites; each large group has one owner, and the
smaller groups are shared out to balance the load.

The data covers 546 days, from Monday 6 January 2025 to 5 July 2026. Each seed has 25
customer groups: four large multi-site groups (50 to 95 sites), six mid-size groups (6 to
16 sites) and fifteen independents (1 to 3 sites). Across the five development seeds there
are 366 to 426 sites, 398.6 on average<!-- src: results/data_summary.json#across_seeds.sites.mean -->.

The rollout starts with one pilot site, then grows in waves. Sites live at the end of
each quarter, seed 1:

| Quarter end | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Live sites | 1 | 35 | 148 | 249 | 356 | 371 |

## Tables

```mermaid
erDiagram
    GROUPS ||--o{ SITES : has
    OWNERS ||--o{ SITES : looks_after
    SITES ||--o{ MILESTONES : records
    SITES ||--o{ USERS : has
    USERS ||--o{ LOGINS : makes
    SITES ||--o{ ORDERS : places
    SITES ||--o{ TICKETS : raises

    GROUPS { string group_id PK string name string segment date contract_signed }
    OWNERS { string owner_id PK string name }
    SITES { string site_id PK string group_id FK string owner_id FK string size_band int expected_weekly_orders date planned_go_live }
    USERS { string user_id PK string site_id FK date invited_on string role }
    MILESTONES { string event_id PK string site_id FK string milestone date occurred_on timestamp recorded_at }
    LOGINS { string user_id FK string site_id FK date day }
    ORDERS { string order_id string site_id FK string user_id FK timestamp placed_at int lines }
    TICKETS { string ticket_id PK string site_id FK timestamp opened_at timestamp closed_at string category string severity }
```

| Table | One row per | Notes |
|---|---|---|
| `groups.csv` | customer group | `segment` is `multi_site` or `independent`. Names are invented. |
| `owners.csv` | owner | Five invented first names. |
| `sites.csv` | site | `size_band` S, M or L. `expected_weekly_orders` is the rate agreed at contract. `planned_go_live` is contract date plus 30, 35 or 42 days by size. |
| `users.csv` | invited user | One `admin` per site; the rest `staff`. Some staff are invited weeks after the rest. |
| `milestones.csv` | milestone record | `contract_signed`, `account_setup`, `users_invited`, `training_completed`, `integration_connected`, `go_live`. `occurred_on` is when it happened; `recorded_at` is when it reached the system. |
| `logins.csv` | user and day with a login | |
| `orders.csv` | order record | `order_id` is not unique: see duplicates below. |
| `tickets.csv` | support ticket | Categories `how_to`, `bug`, `billing`, `integration`, `notice`. Severity `low`, `medium`, `high`. `closed_at` is empty while open. |

There is no "first order" or "weekly ordering" milestone: those come from the orders table.

## How activity is generated

- **Onboarding.** Each milestone follows the previous one after a few days (for example
  5 to 12 days from invites to training). A healthy site goes live in 16 to 46 days.
- **Logins.** Each user has a propensity to log in on a working day. The admin, the
  site's champion, logs in most days; staff less often; about one invited staff member in
  eight never logs in. Weekends are quiet.
- **Orders.** Each site has a true ordering rate near its contracted rate (75%<!-- src: config.yaml#generator.params.true_rate_range.0 pct --> to 120%<!-- src: config.yaml#generator.params.true_rate_range.1 pct --> of
  it). Orders start a few days after go-live and ramp up over five weeks. Saturdays are
  quieter and Sundays almost empty.
- **Seasons.** Every site orders less in the second half of December (to 45%<!-- src: config.yaml#generator.params.season.christmas pct --> of normal),
  in August (75%<!-- src: config.yaml#generator.params.season.august pct -->) and in two weeks of April (85%<!-- src: config.yaml#generator.params.season.april pct -->). These dips affect all sites at once.
- **Tickets.** A steady trickle of how-to, bug, billing and integration tickets, more for
  larger sites, with resolution times that grow with severity.

## Scenarios

Most sites are healthy. Each seed plants the scenarios below. Counts are per seed; the
group scenario covers every site of one mid-size group that is live in time.

### Stalls

| Scenario | Sites | What happens | What the tracker can see first |
|---|---|---|---|
| `onboarding_drift` | 9 | Gaps between milestones grow by 60%<!-- src: config.yaml#generator.params.drift_gap_growth pct --> at each step, then progress stops after set-up, invites or training. | Milestones later than plan; few logins. |
| `integration_never` | 7 | Training finishes; the integration is never connected; go-live never happens. | Repeated integration tickets, some never closed; logins fading after training. |
| `champion_leaves` | 9 | The admin stops logging in. A week later ordering starts to fall, reaching 8%<!-- src: config.yaml#generator.params.champion_order_floor pct --> of normal after four weeks. | The most active user disappears; other users drift away later. |
| `slow_fade` | 9 | Logins fall over seven weeks to 15%<!-- src: config.yaml#generator.params.fade_login_floor pct --> of normal; ordering follows two weeks behind, to 10%<!-- src: config.yaml#generator.params.fade_order_floor pct -->. | Falling logins before falling orders. |
| `ticket_storm` | 6 | Four to eight high-severity bug tickets in two weeks, many left open; logins fall; ordering stops abruptly after about 18 days. | The ticket burst. |
| `group_quiet` | one group | A billing ticket at every site of the group, then logins and orders fade together. | Billing tickets; several sites of one group declining at once. |

### False alarms

These look like stalls on some signals but are not stalls by the definition below.

| Scenario | Sites | What happens |
|---|---|---|
| `planned_closure` | 12 | The site closes for 14 to 24 days: no logins, no orders. Half the time a `notice` ticket is raised a few days before. |
| `data_gap` | 10 | Orders and logins stop arriving in the data for 9 to 14 days while the site keeps trading. Half the time an integration ticket is raised during the gap. |
| `temporary_dip` | 12 | Orders fall to 30%<!-- src: config.yaml#generator.params.dip_order_level pct --> for two to three weeks, then recover. |
| `small_steady` | 15 | A small site contracted at 2 orders a week that orders about once a week, every week. |
| `slow_onboarding` | 20 | Every onboarding step takes 1.6 to 2.2 times as long as usual, but never more than 24 days, and the site goes live late but healthy. |

The held-out scenarios are not in this list. They were built from the owner's own stories,
written after the detector was frozen; see [HELDOUT.md](HELDOUT.md).

## Mess

| Problem | Rate | Effect on a naive reading |
|---|---|---|
| Milestone recorded late | 10%<!-- src: config.yaml#generator.params.mess.milestone_late_share pct --> of records arrive 4 to 12 days after they happened (another 20%<!-- src: config.yaml#generator.params.mess.milestone_lag_share pct --> 1 to 3 days) | A site looks stuck when it is not. |
| Milestone missing | 4%<!-- src: config.yaml#generator.params.mess.milestone_missing pct --> of records lost (2%<!-- src: config.yaml#generator.params.mess.go_live_missing pct --> for go-live) | A live, ordering site can have no go-live record. |
| Milestone duplicated | 3%<!-- src: config.yaml#generator.params.mess.milestone_duplicate pct --> of records arrive twice | Counting records double counts milestones. |
| Order duplicated | 0.5%<!-- src: config.yaml#generator.params.mess.order_duplicate pct --> of orders sent twice with the same `order_id` | Order counts run high. |
| Data gap | the `data_gap` scenario | Orders look like they stopped. |

Contract dates are never missing.

## Ground truth

`truth.json` lists every site with: the scenario it was given and why, the scenario's
parameters, and the label from the definition below (`stalls`: true, false or null for
undecided; `stall_kind`; `stall_date`). Only the evaluation reads it. Two tests in
`tests/test_truth_isolation.py` enforce this: no tracker module imports the generator,
the ground-truth module or the evaluation, or contains the word "truth" outside its
docstrings; and the tracker loads its data with the truth folder deleted.

### The definition of "stalled"

Labels come from this definition applied to the site's clean event stream (before the
mess is added), not from the scenario. So a site that stalls by chance is labelled stalled.

- **Stalled after go-live.** Over a 28-day window the site places fewer than
  25%<!-- src: config.yaml#stall_definition.live.low_share pct --> of its contracted
  orders, and it does not recover in the 28 days after. Windows that include a planned
  closure are skipped. The stall date is the first day of the low window. If fewer than 14
  days are left after the window to check for recovery, the site is undecided.
- **Stalled in onboarding.** Before go-live, no milestone is reached for 30 days, and
  go-live is more than 45 days past plan or never happens. The stall date is the day after
  the last milestone. A site still waiting at the end of the data, for half the gap or
  more, is undecided.

Hand-worked cases for both rules are in `tests/test_label.py`.

### Results on the development seeds

From `results/data_summary.json`:

- Stalled sites per seed: 48 to 56, mean 51.8<!-- src: results/data_summary.json#across_seeds.stalled.mean -->.
  Of these, 16 per seed stall in onboarding and 32 to 40 after go-live.
- Every planned stall met the definition:
  100%<!-- src: results/data_summary.json#across_seeds.stall_scenarios_meeting_definition_share pct -->
  across the five seeds.
- No site stalled without a planned scenario on these seeds. On seed 11, which a test
  uses, one `temporary_dip` site did meet the definition: it went live in November, was
  still ramping up when the Christmas dip arrived, and then had its planned dip. Its label
  stays "stalled", because the definition decides, not the scenario.
- One site on seed 3 is undecided: it went live too close to the end of the data.

**What this means for the evaluation.** The planted stalls are clear-cut: each ends well
below a quarter of the contracted rate. The test of the detector is therefore how early it
sees them and how many false alarms it raises, not whether it can tell a deep stall from a
mild slowdown. Borderline cases are a gap in this data, and the owner's held-out stories in
Phase 4 are the place to add them.
