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

<!-- Tom's stories go below this line, as he wrote them. One edit: in Story 7, the closing
     phrase was reworded to "which in part it is", because an ordinary English word in it
     matched a blocked string in the personal-data scan. -->

Story 1: The champion leaves
Type: stall
Stage: after go-live
What happens, in order:

1. One keen person at the site drives the rollout, attends training and places nearly all the orders.
2. That person leaves or moves to another role, and nobody tells the implementation team.
3. The remaining staff, who were invited but never really trained, go back to the old way of ordering.
4. Ordering drops to an occasional order, placed when someone remembers.
What the team would notice first: One user's logins stop completely while the other users, who were never very active, stay quiet.
How long it takes to play out: The drop is sudden, within a week or two, and it takes a few more weeks before anyone is sure it isn't a holiday.
How it ends: The site stays nominally live but dormant, unless someone retrains a new lead, which sometimes works.
Which sites it tends to hit (size, single site or part of a group, new or long-running): Small single sites and small sites in groups, at any age but most painfully a few months after go-live.
How common it is (rare / occasional / common): Common
Anything that makes it look like something else: It looks exactly like annual leave or sickness for the first couple of weeks.

Story 2: The integration that never gets connected
Type: stall
Stage: during onboarding
What happens, in order:

1. The contract is signed, the account is set up and users are invited promptly.
2. The integration needs action from a third party or the site's own IT contact, who doesn't respond.
3. Training is postponed "until the integration is in", then postponed again.
4. The site's attention moves elsewhere and the original enthusiasm fades.
What the team would notice first: The early milestones are ticked off quickly, then one milestone sits open with a string of polite chasing emails.
How long it takes to play out: A couple of months or more.
How it ends: Either a very late go-live with a lukewarm site, or it quietly never goes live.
Which sites it tends to hit (size, single site or part of a group, new or long-running): New single sites with no in-house IT, or sites on an unusual or older system.
How common it is (rare / occasional / common): Common
Anything that makes it look like something else: The site replies warmly to every chase, so it looks like a slow but healthy onboarding.

Story 3: Head office signed, the site didn't
Type: stall
Stage: after go-live
What happens, in order:

1. A group signs centrally and rolls the platform out to all its sites on a schedule.
2. One site's manager attends training reluctantly and has long-standing relationships they order through directly.
3. The site goes live on the planned date and places a handful of orders in the first week, mostly while being watched.
4. Orders fall to a trickle, placed only for things they can't get any other way.
What the team would notice first: This site's ordering is far below sister sites of a similar size that went live at the same time.
How long it takes to play out: A few weeks after go-live to settle at the low level.
How it ends: It stays low until head office enforces usage or the manager changes, and it rarely fixes itself.
Which sites it tends to hit (size, single site or part of a group, new or long-running): Established sites in medium or large groups, often ones acquired by the group rather than opened by it.
How common it is (rare / occasional / common): Occasional
Anything that makes it look like something else: Staff keep logging in to look things up, so login activity looks healthy while orders don't.

Story 4: A bad first fortnight
Type: stall
Stage: after go-live
What happens, in order:

1. The site goes live on time and starts ordering with real intent.
2. Several early orders go wrong: late, incorrect or cancelled.
3. Staff raise a few tickets, some of them sharply worded, then stop raising them.
4. Ordering declines steadily as staff move back to the phone for anything urgent, then for everything.
What the team would notice first: A burst of tickets shortly after go-live, followed by silence.
How long it takes to play out: About a month from go-live to near-zero ordering.
How it ends: The site stays dormant, and winning it back takes a visit and visible proof that the problem is fixed.
Which sites it tends to hit (size, single site or part of a group, new or long-running): Busy new sites of any size, especially ones under time pressure.
How common it is (rare / occasional / common): Occasional
Anything that makes it look like something else: The tickets stopping looks like the problems being resolved.

Story 5: Change of ownership
Type: stall
Stage: after go-live
What happens, in order:

1. A long-running site with steady ordering is sold to, or merged into, another group.
2. The new owner brings its own processes and supplier arrangements.
3. Ordering stops almost overnight, with no complaint and no ticket.
4. Known contacts stop replying, or their emails bounce.
What the team would notice first: A sharp drop to nothing from a site that had been reliably steady.
How long it takes to play out: Days for the drop, and weeks before the team learns the reason.
How it ends: The site is lost, or it returns much later under a new contract as part of the new group.
Which sites it tends to hit (size, single site or part of a group, new or long-running): Long-running single sites and small groups.
How common it is (rare / occasional / common): Rare
Anything that makes it look like something else: It looks like a technical outage or a closure, because there is no gradual decline.

Story 6: Closed for a refit
Type: false alarm
Stage: after go-live
What happens, in order:

1. A healthy site closes, or runs at reduced capacity, for a refurbishment, equipment change or seasonal shutdown.
2. Logins and orders fall to almost nothing.
3. Nobody thinks to tell the implementation team.
4. The site reopens and ordering returns to its previous level within days.
What the team would notice first: Every user at the site goes quiet at the same moment.
How long it takes to play out: From a week or two up to a month or so.
How it ends: The site recovers fully with no intervention.
Which sites it tends to hit (size, single site or part of a group, new or long-running): Any site, though it is most visible at single sites because group sites often redirect work to a sister site.
How common it is (rare / occasional / common): Occasional
Anything that makes it look like something else: It is indistinguishable from Story 5 until someone gets a reply.

Story 7: One login, whole team
Type: false alarm
Stage: either
What happens, in order:

1. Users are invited, but most never accept the invitation.
2. The site puts one account on a shared computer and everyone uses it.
3. Training attendance looks thin because the staff watched together on one screen.
4. Ordering after go-live is perfectly normal for the site's size.
What the team would notice first: Most of the invited users have never logged in, which reads as poor adoption.
How long it takes to play out: It is visible from onboarding onwards and never really changes.
How it ends: The site is fine; the team eventually learns how it works and stops worrying.
Which sites it tends to hit (size, single site or part of a group, new or long-running): Small sites with a shared front-office computer.
How common it is (rare / occasional / common): Common
Anything that makes it look like something else: Before go-live it looks like disengagement, and afterwards it looks like the single-champion risk in Story 1, which in part it is.

Story 8: The noisy starter
Type: false alarm
Stage: after go-live
What happens, in order:

1. A large site goes live and many staff start using the platform at once.
2. Tickets pour in: how-to questions, permission requests and small complaints.
3. Ordering is patchy for the first couple of weeks while people find their feet.
4. Tickets tail off and ordering climbs to a strong, steady level.
What the team would notice first: A ticket volume well above other sites at the same stage.
How long it takes to play out: A few weeks.
How it ends: It becomes one of the better sites, because the tickets were a sign of people really trying to use it.
Which sites it tends to hit (size, single site or part of a group, new or long-running): Large new sites with many users, often a group's flagship.
How common it is (rare / occasional / common): Occasional
Anything that makes it look like something else: The early weeks look like Story 4; the difference is that the tickets are questions from many people, not complaints from a few.
