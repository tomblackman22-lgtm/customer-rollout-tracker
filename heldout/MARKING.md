# Blind marking

Held-out site timelines are marked "at risk" or "not at risk", without seeing the ground
truth, to compare a human-led judgement with the detector's and the baseline's. Who
marked each pack is under "Who marked" below. This is the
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
matters so its position gives nothing away. Healthy sites get a cut-off anywhere after
their first month.

- *Trial (version 1):* within 3 weeks either side of the stall date for stalls, and around
  the event for false-alarm stories.
- *Main pack (version 2, changed after the trial):* always after the moment that matters:
  7 to 28 days after the stall date for stalls, and during or just after the event for
  false-alarm stories.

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
- For the marker, the detector and the baseline: share of at-risk sites marked at risk,
  share of "at risk" marks that were right, and agreement with each other. Confidence is
  reported alongside, not used to weight the score.
- The trial is reported separately and does not count towards the 30.

## Changed after the trial

The trial (5 timelines, `marks_trial.json`, scored in `results/marking_trial.json`) showed
that a version-1 cut-off could fall before anything had happened. One site was scored at
risk although at its cut-off it was trading normally: its owner change came about two
weeks later, and the stall definition dates the stall from the start of the 28-day window
in which ordering collapses. No marker could judge that site, so it measured luck. The
owner approved moving the main pack's cut-offs to after the moment that matters (version
2). The scoring rules did not change.

The main pack was rebuilt with a fresh random sample that leaves out the trial sites and
the first main sample (`first_main_sample.json`), which nobody had marked. The trial pack
and its key are unchanged. The mix within each group is whatever the draw gave; no story
was picked or excluded by hand.

## Who marked

- **Trial (5 timelines): the owner**, by himself. Scored in `results/marking_trial.json`
  under `owner`.
- **Main pack (30 timelines): an AI assistant, reviewed by the owner.** The owner gave
  the assistant screenshots of each timeline, and it made the call and wrote the note. The
  owner read each one and changed the answer where he disagreed; he agreed with most.
  Which marks he changed was not recorded. The marks file says `"marker": "owner"` because
  the page sets that field; it is kept unchanged, and the score is filed under `assistant`
  (`MARKED_BY` in `src/rollout/evaluation/marking.py`). The owner said so before any main
  result was shown to him.

So the main result compares an assistant working from screenshots, with a human check,
against the detector. It is not a measure of the owner's own judgement, and it does not
show the assistant is better than the owner: he did not mark the 30 on his own.

The assistant saw what the page showed, as far as the screenshots captured it. Two notes
(MWD, WFP) say the group panel was cut off and not used. It did not see the key or the
data folder.

**One mark disagrees with its note.** AVK is exported as Not at risk with confidence 3,
but the note argues for chasing it. It is scored as exported, as the method requires. AVK
truly stalls, so this is one of the two at-risk sites missed.

## Main-pack result

`rollout score-marks main` writes `results/marking_main.json`. Of the 30 timelines, 12 are
truly at risk at their cut-off.

| | At-risk sites caught | Marked at risk | Right when it said at risk | Right overall |
|---|---|---|---|---|
| Assistant (owner-reviewed) | 10 of 12 | 15 | 67%<!-- src: results/marking_main.json#assistant.precision pct --> | 77%<!-- src: results/marking_main.json#assistant.accuracy pct --> |
| Detector (`detector-v1`) | 4 of 12 | 5 | 80%<!-- src: results/marking_main.json#detector.precision pct --> | 70%<!-- src: results/marking_main.json#detector.accuracy pct --> |
| Baseline | 0 of 12 | 0 | none marked | 60%<!-- src: results/marking_main.json#baseline.accuracy pct --> |

Share of at-risk sites caught: assistant 83%<!-- src: results/marking_main.json#assistant.recall pct -->, detector
33%<!-- src: results/marking_main.json#detector.recall pct -->, baseline 0%<!-- src: results/marking_main.json#baseline.recall pct -->. The assistant and the
detector agree on 16 of the 30.

- **Where the assistant beat the detector: Story 3 (site resists).** It caught 6 of the
  7 such sites; the detector caught none, because its ordering rule waits 56 days
  (`docs/HELDOUT.md`). The assistant read "the team logs in but does not order, while its
  group orders normally" straight from the charts.
- **Both caught** 3VV (integration never connected), 7FP (bad first fortnight) and U93
  (champion leaves). The assistant alone caught PE9, an integration stall before go-live.
  The detector alone caught AVK, the site whose mark disagrees with its note.
- **Story 1's takeover (E4C):** the assistant read the handover to a new user correctly;
  the detector flagged it, a false alarm.
- **All five of the assistant's false alarms were confidence 1**: two healthy sites, one
  refit and two slow shared-login starters. Every confidence-3 mark was right except AVK.
- **Missed:** AVK (above) and PAF, a Story 3 site that was still ramping at its cut-off.

This is one sample of 30, marked once. With 12 at-risk sites, one mark moves recall by
8 points, so read the gap between assistant and detector as large, not exact.
