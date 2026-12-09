# Held-out stories

Written by the owner (Tom) after `detector-v1` was tagged. Claude turns each story into a
held-out scenario in the generator, without changing the detector, and the frozen
detector is run once on the result.

## How to write them

- Write six to eight stories: **at least three stalls and at least two false alarms**.
- Write from experience, in general terms. No company, customer, product or person
  names, and no real figures. "A few weeks", "most of the users", "a large site" are
  ideal.
- Describe what happens at the site, not how you think the detector would see it. Try
  not to write stories to beat or suit the detector's rules: the point is to test
  whether they hold up on patterns they were not built for.
- Rough is fine. If a field does not apply, write "n/a". Claude will ask if something is
  unclear, and will show you its reading of each story before generating any data.

A **stall** is a site that stops making real use of the platform: ordering falls to a
small fraction of normal and does not come back, or onboarding stops and go-live never
happens (or happens very late). A **false alarm** is a site that looks worrying for a
while but is fine.

## Story template

Copy this block once per story.

```
### Story N: <short title>

Type: stall / false alarm
Stage: during onboarding / after go-live / either
What happens, in order:
  1.
  2.
  3.
What the team would notice first:
How long it takes to play out:
How it ends:
Which sites it tends to hit (size, single site or part of a group, new or long-running):
How common it is (rare / occasional / common):
Anything that makes it look like something else:
```

## Stories

<!-- Tom's stories go below this line. -->
