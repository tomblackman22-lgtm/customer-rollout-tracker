# How Claude reads the held-out stories

Claude's reading of each story in [STORIES.md](STORIES.md), written before any held-out
data exists, for the owner to correct. The stories give rough words; **every number below
is Claude's choice** of how to make them concrete. Whether a planted site counts as
stalled is still decided by the written definition (see `docs/DATA.md`), not by the story.

The detector is not changed. `detector-v1` and the baseline are each run once on the
result.

## The held-out data

- Five new seeds: **101, 102, 103, 104, 105**. They have never been generated.
- Same world as the development data: groups, sizes, seasons, owners, and the same mess
  (late, missing and duplicate records).
- Only the owner's eight stories are planted. None of the development scenarios (closures
  with notice tickets, data gaps, quiet groups with billing tickets and so on) appear.
  Every other site is healthy.
- "Common" means 10 sites per seed, "occasional" 6, "rare" 3.

## Each story

| Story | Type | Sites per seed | Which sites | What Claude will generate |
|---|---|---|---|---|
| 1. The champion leaves | Stall | 10 | Small sites (single or in a group), live 2+ months | The first user places nearly all orders and does most logging in; others log in rarely. On a day 2 to 8 months after go-live that user stops completely. In about a third of these sites another user takes over the ordering straight away and nothing else changes (so these are not stalls by the definition). In the rest, orders fall within 1 to 2 weeks to an occasional order (about 5% to 10% of normal); in a quarter of those a new lead is retrained 6 to 10 weeks later and ordering returns to about 70% of normal. The quarter is a placeholder, not a calibrated figure. |
| 2. The integration never connected | Stall | 10 | New single sites | Contract, account set-up and invites happen quickly. Training is never recorded; the integration is never connected. An integration ticket is opened soon after invites and left open (chasing, no resolution). Invited users log in now and then at first, then fade. About half of these sites finally go live 2.5 to 4 months late, ordering at about 60% to 90% of normal; the rest never go live. |
| 3. Head office signed, the site didn't | Stall | 6 | Established sites in medium or large groups, going live on the group's schedule | Goes live on the planned date. Orders in week 1 are near normal, then fall over 2 to 4 weeks to a trickle (about 10% to 20% of normal) and stay there. Logins stay at a normal level throughout (staff look things up). |
| 4. A bad first fortnight | Stall | 6 | New sites of any size | Goes live on time with normal ordering. In the first 2 weeks, 3 to 6 tickets: mostly bugs, about half of them high severity, raised by 1 to 3 users. Then no more tickets. Ordering and logins decline steadily to near zero (about 5% of normal) by about a month after go-live, and stay there. |
| 5. Change of ownership | Stall | 3 | Single sites or small groups, live 6+ months | Orders and logins stop completely overnight on one day, with no ticket, and never come back within the data. |
| 6. Closed for a refit | False alarm | 6 | Any live site | No notice ticket. Mostly a reduced-capacity dip: orders and logins fall to about 20% to 50% of normal for 2 to 3 weeks. In about a quarter of cases a full closure instead, with everything stopping for about a week. Ordering returns to normal within days afterwards. |
| 7. One login, whole team | False alarm | 10 | Small sites | Users are invited, but only one account ever logs in; it logs in nearly every working day and places all orders. The milestones run on a normal schedule. Ordering after go-live is normal for the size. |
| 8. The noisy starter | False alarm | 6 | Large new sites (L size) | In the first 3 weeks after go-live, 10 to 20 tickets from many users: how-to questions and small issues, mostly low and medium severity with the odd high. Ordering in the first 2 weeks is patchy (about 40% to 60% of normal), then climbs to 100% to 120% of normal and stays healthy. |

## Revisions after the owner's review

The owner reviewed the first reading against what he has seen of real rollouts and gave
general context: how often stuck onboardings eventually go live, what short dips usually
look like, and that a lead user leaving does not always hurt ordering. Claude revised three
readings from that context. No real names, records or figures were used: the numbers above
remain Claude's, rounded and invented.

- **Story 1:** added the case where someone else takes over the ordering straight away
  (about a third of sites). The retrained-lead share stays a placeholder.
- **Story 2:** late go-lives raised from 40% to about half, and "lukewarm" softened from
  40%-60% to 60%-90% of normal.
- **Story 6:** changed from mostly full closures of 1 to 5 weeks to mostly partial dips of
  2 to 3 weeks, with occasional week-long full closures.
