# Blind marking

The owner marks held-out site timelines "at risk" or "not at risk", without seeing the
ground truth, to compare his judgement with the detector's and the baseline's. This is the
method approved in Phase 0 (`docs/PLAN.md`, section 7). Everything below was fixed before
any marks existed.

## The packs

`rollout marking-pack` builds two pages from the held-out seeds:

- `trial.html`: 5 timelines, to try the page and the method first.
- `main.html`: 30 timelines, the real sample.

Each page is `tools/mark.html` with its timelines embedded. It opens from the file system
with no network. It holds no ground truth, no scenario names and no site codes: each site
has a random three-letter label. `key.json` maps the labels back to sites for scoring, so
**the owner should not open `key.json` or the `data/` folder before marking.**

**Sample.** Sites the stall definition decides (not undecided), excluding the pilot site,
drawn at random with a fixed seed in three groups: sites that stall, sites from the
owner's false-alarm stories (including the Story 1 takeover), and healthy sites. Trial:
2, 2, 1. Main: 12, 12, 6. The two packs share no sites. The owner is not told the mix.

**Cut-off date.** Each timeline stops at a cut-off date, placed near the moment that
matters so its position gives nothing away: within 3 weeks either side of the stall date
for stalls, around the event for false-alarm stories, and anywhere after the first month
for healthy sites.

**What the page shows** is what the tracker could see by the cut-off: milestones as
recorded by then, orders per week against the expected rate, how the whole market ordered
each week, days each user logged in each week, tickets with their state at the cut-off,
and the site's group (sister sites' ordering and billing tickets). The detector's own
signals all come from these.

## How marks will be scored

- **Truly at risk** at its cut-off: the site stalls, with a stall date from 28 days before
  the cut-off to 60 days after it. This is the same window flags are scored against
  (`config.yaml` `scoring`).
- **The detector (or baseline) says at risk** if it flagged the site on any of the 7 days
  up to and including the cut-off.
- For the owner, the detector and the baseline: share of at-risk sites marked at risk,
  share of "at risk" marks that were right, and agreement with each other. Confidence is
  reported alongside, not used to weight the score.
- The trial is reported separately and does not count towards the 30.

## What the owner did

To be filled in after marking: when he marked, how long it took, and any problems.
